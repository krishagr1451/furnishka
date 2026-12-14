import csv
import sqlite3

import pytest

from src.run_pipeline import main
from src.pipeline import clean_leads


LEAD_FIELDS = [
    "lead_id", "first_name", "last_name", "email", "phone", "company",
    "company_size", "industry", "country", "source", "lead_status",
    "created_date", "owner",
]
ACTIVITY_FIELDS = ["activity_id", "lead_id", "activity_type", "activity_date"]


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_duplicate_email_lead_is_quarantined():
    raw = [
        {
            "lead_id": "L1", "first_name": "A", "last_name": "Person",
            "email": " A.Person@example.com ", "phone": "", "company": "Co",
            "company_size": "100", "industry": "Software", "country": "US",
            "source": "Website", "lead_status": "new",
            "created_date": "2026-11-01", "owner": "",
        },
        {
            "lead_id": "L2", "first_name": "A", "last_name": "Person",
            "email": "a.person@example.com", "phone": "123456789",
            "company": "Co", "company_size": "100", "industry": "Software",
            "country": "USA", "source": "Referral", "lead_status": "working",
            "created_date": "01/11/2026", "owner": "owner",
        },
    ]
    clean, mapping = clean_leads(raw, [])
    assert len(clean) == 1
    assert clean[0]["lead_id"] == "L2"
    assert mapping["L1"] == "L2"
    assert mapping["L2"] == "L2"


def test_pipeline_is_idempotent_and_preserves_rule_history(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    write_csv(raw_dir / "leads.csv", LEAD_FIELDS, [{
        "lead_id": "L1", "first_name": "Test", "last_name": "Lead",
        "email": "test@example.com", "phone": "123456789",
        "company": "Example", "company_size": "100", "industry": "Software",
        "country": "US", "source": "Website", "lead_status": "New",
        "created_date": "2026-10-01", "owner": "",
    }])
    write_csv(raw_dir / "activities.csv", ACTIVITY_FIELDS, [
        {"activity_id": "A1", "lead_id": "L1", "activity_type": "demo_request", "activity_date": "2026-11-10"},
        {"activity_id": "A2", "lead_id": "L1", "activity_type": "meeting", "activity_date": "2026-11-10"},
        {"activity_id": "A3", "lead_id": "L1", "activity_type": "form_submit", "activity_date": "2026-11-10"},
    ])
    write_csv(raw_dir / "opportunities.csv", [
        "opp_id", "lead_id", "stage", "amount", "close_date",
    ], [])
    write_csv(raw_dir / "orders.csv", [
        "order_id", "lead_id", "order_date", "amount", "contract_end_date",
    ], [])
    write_csv(raw_dir / "tickets.csv", [
        "ticket_id", "lead_id", "opened_date", "status", "severity",
    ], [])

    warehouse = tmp_path / "output" / "crm.db"
    queues = tmp_path / "output" / "queues"
    rejects = tmp_path / "output" / "rejects.csv"
    common_args = [
        "--raw-dir", str(raw_dir),
        "--warehouse", str(warehouse),
        "--queue-dir", str(queues),
        "--rejects", str(rejects),
    ]

    monkeypatch.setattr("sys.argv", ["run_pipeline", *common_args])
    main()
    monkeypatch.setattr("sys.argv", ["run_pipeline", *common_args])
    main()

    connection = sqlite3.connect(warehouse)
    assert connection.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0] == 3
    assert connection.execute("SELECT COUNT(*) FROM routing_snapshots").fetchone()[0] == 1
    assert connection.execute(
        "SELECT lifecycle_stage FROM routing_snapshots WHERE rule_version = 'v1'"
    ).fetchone()[0] == "SQL"
    connection.close()

    monkeypatch.setattr("sys.argv", [
        "run_pipeline", *common_args, "--rule-version", "v2",
        "--sql-threshold", "70",
    ])
    main()
    connection = sqlite3.connect(warehouse)
    snapshots = connection.execute(
        "SELECT rule_version, lifecycle_stage FROM routing_snapshots ORDER BY rule_version"
    ).fetchall()
    assert snapshots == [("v1", "SQL"), ("v2", "MQL")]
    assert connection.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM routing_snapshots").fetchone()[0] == 2
    connection.close()

    monkeypatch.setattr("sys.argv", [
        "run_pipeline", *common_args, "--rule-version", "v1",
        "--sql-threshold", "65",
    ])
    with pytest.raises(ValueError, match="use a new rule version"):
        main()
    connection = sqlite3.connect(warehouse)
    assert connection.execute("SELECT COUNT(*) FROM routing_snapshots").fetchone()[0] == 2
    assert connection.execute(
        "SELECT lifecycle_stage FROM lead_routing WHERE lead_id = 'L1'"
    ).fetchone()[0] == "MQL"
    connection.close()
    assert len(list(queues.glob("*.csv"))) == 9

    write_csv(raw_dir / "leads.csv", LEAD_FIELDS, [
        {
            "lead_id": "L1", "first_name": "Test", "last_name": "Lead",
            "email": "test@example.com", "phone": "123456789",
            "company": "Example", "company_size": "100", "industry": "Software",
            "country": "US", "source": "Website", "lead_status": "New",
            "created_date": "2026-10-01", "owner": "",
        },
        {
            "lead_id": "L2", "first_name": "Bad", "last_name": "Email",
            "email": "not-an-email", "phone": "", "company": "",
            "company_size": "", "industry": "", "country": "",
            "source": "Website", "lead_status": "New",
            "created_date": "2026-10-01", "owner": "",
        },
    ])
    monkeypatch.setattr("sys.argv", [
        "run_pipeline", *common_args, "--rule-version", "v3",
    ])
    with pytest.raises(ValueError, match="reject rate"):
        main()
