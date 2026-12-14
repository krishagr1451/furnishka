import csv
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path

from .cleaning import (
    clean_email,
    clean_phone,
    normalize_country,
    normalize_status,
    parse_amount,
    parse_date,
)
from .routing import route_lead


TEAMS = [
    "Inside Sales",
    "Enterprise Sales",
    "Customer Success (Onboarding)",
    "Service",
    "Renewals",
    "Win-back",
    "Account Management",
    "Marketing Nurture",
    "Reactivation",
]


def read_csv(path):
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def clean_leads(raw_leads, rejects):
    clean = []
    email_groups = defaultdict(list)

    for row in raw_leads:
        email, reason = clean_email(row["email"])
        if reason:
            rejects.append({
                "source_file": "leads.csv",
                "source_id": row["lead_id"],
                "reason": reason,
                "raw_record": str(row),
            })
            continue
        email_groups[email].append(row)

    canonical_by_email = {}
    for email, rows in email_groups.items():
        def completeness(row):
            return sum(bool(str(row[field]).strip()) for field in (
                "first_name", "last_name", "phone", "company", "company_size",
                "industry", "country", "owner",
            ))
        canonical = sorted(rows, key=lambda row: (-completeness(row), row["lead_id"]))[0]
        canonical_by_email[email] = canonical["lead_id"]

    for email, rows in email_groups.items():
        canonical = sorted(rows, key=lambda row: (-sum(bool(str(row[field]).strip()) for field in (
            "first_name", "last_name", "phone", "company", "company_size",
            "industry", "country", "owner",
        )), row["lead_id"]))[0]
        canonical_id = canonical["lead_id"]
        for row in rows:
            if row["lead_id"] != canonical_id:
                rejects.append({
                    "source_file": "leads.csv",
                    "source_id": row["lead_id"],
                    "reason": f"duplicate_person_email canonical_lead_id={canonical_id}",
                    "raw_record": str(row),
                })

        size_raw = str(canonical["company_size"] or "").strip()
        try:
            company_size = int(size_raw) if size_raw else None
        except ValueError:
            company_size = None

        clean.append({
            "lead_id": canonical_id,
            "first_name": str(canonical["first_name"]).strip(),
            "last_name": str(canonical["last_name"]).strip(),
            "email": email,
            "phone": clean_phone(canonical["phone"]),
            "company": str(canonical["company"]).strip() or None,
            "company_size": company_size,
            "industry": str(canonical["industry"]).strip() or None,
            "country": normalize_country(canonical["country"]),
            "source": str(canonical["source"]).strip() or None,
            "_status": normalize_status(canonical["lead_status"]),
            "_created": parse_date(canonical["created_date"]),
            "owner": str(canonical["owner"]).strip() or None,
        })

    mapping = {}
    for email, rows in email_groups.items():
        canonical_id = canonical_by_email[email]
        for row in rows:
            mapping[row["lead_id"]] = canonical_id
    return clean, mapping


def clean_activities(raw, mapping, valid_leads, as_of, rejects):
    seen = set()
    grouped = defaultdict(list)
    allowed = {"web_visit", "email_open", "form_submit", "call", "meeting", "demo_request"}
    for row in raw:
        activity_id = row["activity_id"].strip()
        if activity_id in seen:
            rejects.append({
                "source_file": "activities.csv", "source_id": activity_id,
                "reason": "duplicate_activity_id", "raw_record": str(row),
            })
            continue
        seen.add(activity_id)
        source_lead = mapping.get(row["lead_id"], row["lead_id"])
        if source_lead not in valid_leads:
            rejects.append({
                "source_file": "activities.csv", "source_id": activity_id,
                "reason": "unknown_or_quarantined_lead_id", "raw_record": str(row),
            })
            continue
        activity_type = row["activity_type"].strip().lower()
        activity_date = parse_date(row["activity_date"])
        if activity_type not in allowed:
            rejects.append({
                "source_file": "activities.csv", "source_id": activity_id,
                "reason": "invalid_activity_type", "raw_record": str(row),
            })
            continue
        if activity_date is None:
            rejects.append({
                "source_file": "activities.csv", "source_id": activity_id,
                "reason": "invalid_activity_date", "raw_record": str(row),
            })
            continue
        cleaned = dict(row)
        cleaned["_activity_date"] = activity_date
        cleaned["lead_id"] = source_lead
        cleaned["activity_type"] = activity_type
        grouped[source_lead].append(cleaned)
    return grouped


def clean_opportunities(raw, mapping, valid_leads, rejects):
    grouped = defaultdict(list)
    seen = set()
    allowed = {"Qualification", "Proposal", "Negotiation", "Closed Won", "Closed Lost"}
    for row in raw:
        opp_id = row["opp_id"].strip()
        if opp_id in seen:
            rejects.append({"source_file": "opportunities.csv", "source_id": opp_id,
                           "reason": "duplicate_opportunity_id", "raw_record": str(row)})
            continue
        seen.add(opp_id)
        source_lead = mapping.get(row["lead_id"], row["lead_id"])
        if source_lead not in valid_leads:
            rejects.append({"source_file": "opportunities.csv", "source_id": opp_id,
                           "reason": "unknown_or_quarantined_lead_id", "raw_record": str(row)})
            continue
        stage = row["stage"].strip()
        amount = parse_amount(row["amount"])
        close_date = parse_date(row["close_date"])
        if stage not in allowed:
            rejects.append({"source_file": "opportunities.csv", "source_id": opp_id,
                            "reason": "invalid_opportunity_stage", "raw_record": str(row)})
            continue
        if amount is None or close_date is None:
            rejects.append({"source_file": "opportunities.csv", "source_id": opp_id,
                            "reason": "invalid_amount_or_close_date", "raw_record": str(row)})
            continue
        cleaned = dict(row)
        cleaned["lead_id"] = source_lead
        cleaned["_stage"] = stage
        cleaned["_amount"] = amount
        cleaned["_close_date"] = close_date
        grouped[source_lead].append(cleaned)
    return grouped


def clean_orders(raw, mapping, valid_leads, rejects):
    grouped = defaultdict(list)
    seen = set()
    for row in raw:
        order_id = row["order_id"].strip()
        if order_id in seen:
            rejects.append({"source_file": "orders.csv", "source_id": order_id,
                            "reason": "duplicate_order_id", "raw_record": str(row)})
            continue
        seen.add(order_id)
        source_lead = mapping.get(row["lead_id"], row["lead_id"])
        if source_lead not in valid_leads:
            rejects.append({"source_file": "orders.csv", "source_id": order_id,
                            "reason": "unknown_or_quarantined_lead_id", "raw_record": str(row)})
            continue
        amount = parse_amount(row["amount"])
        order_date = parse_date(row["order_date"])
        contract_end = parse_date(row["contract_end_date"])
        if amount is None or order_date is None or contract_end is None:
            rejects.append({"source_file": "orders.csv", "source_id": order_id,
                            "reason": "invalid_amount_or_order_date", "raw_record": str(row)})
            continue
        if contract_end < order_date:
            rejects.append({"source_file": "orders.csv", "source_id": order_id,
                            "reason": "contract_end_before_order_date", "raw_record": str(row)})
            continue
        cleaned = dict(row)
        cleaned["lead_id"] = source_lead
        cleaned["_amount"] = amount
        cleaned["_order_date"] = order_date
        cleaned["_contract_end"] = contract_end
        grouped[source_lead].append(cleaned)
    return grouped


def clean_tickets(raw, mapping, valid_leads, rejects):
    grouped = defaultdict(list)
    seen = set()
    allowed_status = {"Open", "Pending", "Escalated", "Closed"}
    allowed_severity = {"Low", "Medium", "High"}
    for row in raw:
        ticket_id = row["ticket_id"].strip()
        if ticket_id in seen:
            rejects.append({"source_file": "tickets.csv", "source_id": ticket_id,
                            "reason": "duplicate_ticket_id", "raw_record": str(row)})
            continue
        seen.add(ticket_id)
        source_lead = mapping.get(row["lead_id"], row["lead_id"])
        if source_lead not in valid_leads:
            rejects.append({"source_file": "tickets.csv", "source_id": ticket_id,
                            "reason": "unknown_or_quarantined_lead_id", "raw_record": str(row)})
            continue
        status = str(row["status"]).strip().title()
        severity = str(row["severity"]).strip().title()
        opened_date = parse_date(row["opened_date"])
        if status not in allowed_status or severity not in allowed_severity or opened_date is None:
            rejects.append({"source_file": "tickets.csv", "source_id": ticket_id,
                            "reason": "invalid_ticket_status_severity_or_date", "raw_record": str(row)})
            continue
        cleaned = dict(row)
        cleaned["lead_id"] = source_lead
        cleaned["_status"] = status
        cleaned["_severity"] = severity
        cleaned["_opened_date"] = opened_date
        grouped[source_lead].append(cleaned)
    return grouped
