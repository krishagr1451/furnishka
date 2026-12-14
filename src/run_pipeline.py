import argparse
import csv
from datetime import date
import logging
from pathlib import Path
import sqlite3

from .routing import MQL_THRESHOLD, SQL_THRESHOLD
from .pipeline import (
    TEAMS,
    clean_activities,
    clean_leads,
    clean_opportunities,
    clean_orders,
    clean_tickets,
    read_csv,
)
from .routing import calculate_score, route_lead
from .load import create_schema, load_all


def export_queues(connection, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for team in TEAMS:
        rows = connection.execute("""
            SELECT l.lead_id, l.first_name, l.last_name, l.email, l.company,
                   l.company_size, r.lifecycle_stage, r.priority, s.score, r.reason
            FROM lead_routing r
            JOIN leads l ON l.lead_id = r.lead_id
            LEFT JOIN lead_scores s ON s.lead_id = r.lead_id
            WHERE r.team = ?
            ORDER BY CASE r.priority WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END,
                     l.lead_id
        """, (team,)).fetchall()
        safe_name = team.lower().replace(" ", "_").replace("(", "").replace(")", "")
        with (output_dir / f"{safe_name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "lead_id", "first_name", "last_name", "email", "company",
                "company_size", "lifecycle_stage", "priority", "score", "reason",
            ])
            writer.writerows(rows)


def export_rejects(connection, output_path):
    rows = connection.execute("""
        SELECT source_file, source_id, reason, raw_record
        FROM rejects ORDER BY source_file, source_id
    """).fetchall()
    with Path(output_path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["source_file", "source_id", "reason", "raw_record"])
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--warehouse", default="output/crm.db")
    parser.add_argument("--queue-dir", default="output/team_queues")
    parser.add_argument("--rejects", default="output/rejects.csv")
    parser.add_argument("--as-of", default="2026-11-16")
    parser.add_argument("--rule-version", default="v1")
    parser.add_argument("--sql-threshold", type=int, default=SQL_THRESHOLD)
    parser.add_argument("--mql-threshold", type=int, default=MQL_THRESHOLD)
    parser.add_argument("--max-reject-rate", type=float, default=0.10)
    parser.add_argument("--min-clean-leads", type=int, default=1)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.rule_version.strip():
        parser.error("--rule-version must not be empty")
    if args.mql_threshold < 0 or args.sql_threshold < args.mql_threshold:
        parser.error("thresholds must satisfy 0 <= --mql-threshold <= --sql-threshold")
    if not 0 <= args.max_reject_rate <= 1:
        parser.error("--max-reject-rate must be between 0 and 1")
    if args.min_clean_leads < 0:
        parser.error("--min-clean-leads must not be negative")

    base = Path(__file__).resolve().parent.parent
    raw_dir = (base / args.raw_dir).resolve()
    warehouse = (base / args.warehouse).resolve()
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    as_of = date.fromisoformat(args.as_of)
    run_id = f"run-{as_of.isoformat()}-{args.rule_version}"

    raw_leads = read_csv(raw_dir / "leads.csv")
    raw_activities = read_csv(raw_dir / "activities.csv")
    raw_opportunities = read_csv(raw_dir / "opportunities.csv")
    raw_orders = read_csv(raw_dir / "orders.csv")
    raw_tickets = read_csv(raw_dir / "tickets.csv")

    rejects = []
    clean_leads_list, mapping = clean_leads(raw_leads, rejects)
    valid_leads = {lead["lead_id"] for lead in clean_leads_list}
    activities = clean_activities(raw_activities, mapping, valid_leads, as_of, rejects)
    opportunities = clean_opportunities(raw_opportunities, mapping, valid_leads, rejects)
    orders = clean_orders(raw_orders, mapping, valid_leads, rejects)
    tickets = clean_tickets(raw_tickets, mapping, valid_leads, rejects)

    routing_rows = []
    score_rows = {}
    for lead in clean_leads_list:
        lead_id = lead["lead_id"]
        lead_activities = activities.get(lead_id, [])
        score = calculate_score(lead_activities, as_of)
        score_rows[lead_id] = score
        stage, team, priority, reason = route_lead(
            lead,
            lead_activities,
            opportunities.get(lead_id, []),
            orders.get(lead_id, []),
            tickets.get(lead_id, []),
            as_of,
            args.sql_threshold,
            args.mql_threshold,
        )
        routing_rows.append({
            "lead_id": lead_id,
            "stage": stage,
            "team": team,
            "priority": priority,
            "reason": reason,
        })

    stats = {
        "raw_leads": len(raw_leads),
        "clean_leads": len(clean_leads_list),
        "raw_activities": len(raw_activities),
        "clean_activities": sum(len(rows) for rows in activities.values()),
        "raw_opportunities": len(raw_opportunities),
        "clean_opportunities": sum(len(rows) for rows in opportunities.values()),
        "raw_orders": len(raw_orders),
        "clean_orders": sum(len(rows) for rows in orders.values()),
        "raw_tickets": len(raw_tickets),
        "clean_tickets": sum(len(rows) for rows in tickets.values()),
        "rejects": len(rejects),
        "routed_leads": len(routing_rows),
        "raw_total_rows": sum((
            len(raw_leads), len(raw_activities), len(raw_opportunities),
            len(raw_orders), len(raw_tickets),
        )),
    }
    reject_rate = len(rejects) / stats["raw_total_rows"] if stats["raw_total_rows"] else 0
    logging.info("Run ID: %s", run_id)
    logging.info("Rule version: %s", args.rule_version)
    logging.info("Reject rate: %.2f%% (limit %.2f%%)", reject_rate * 100, args.max_reject_rate * 100)
    for name, count in stats.items():
        logging.info("%s: %s", name, count)

    if len(clean_leads_list) < args.min_clean_leads:
        raise ValueError(
            f"Bad run: clean lead count {len(clean_leads_list)} is below "
            f"minimum {args.min_clean_leads}"
        )
    if len(routing_rows) != len(clean_leads_list):
        raise ValueError("Bad run: not every clean lead received exactly one route")
    if len({row["lead_id"] for row in routing_rows}) != len(routing_rows):
        raise ValueError("Bad run: duplicate lead routing assignments detected")
    if reject_rate > args.max_reject_rate:
        raise ValueError(
            f"Bad run: reject rate {reject_rate:.2%} exceeds "
            f"maximum {args.max_reject_rate:.2%}"
        )

    connection = sqlite3.connect(warehouse)
    try:
        create_schema(connection)
        load_all(
            connection, clean_leads_list, activities, opportunities, orders, tickets,
            routing_rows, rejects, score_rows, run_id, as_of, args.rule_version,
            args.sql_threshold, args.mql_threshold, stats,
        )
        export_queues(connection, base / args.queue_dir)
        export_rejects(connection, base / args.rejects)
        logging.info("Warehouse: %s", warehouse)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
