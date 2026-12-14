import sqlite3
from pathlib import Path


def test_high_severity_value_query_does_not_multiply_orders_by_tickets():
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "analytics.sql"
    analytics_sql = sql_path.read_text(encoding="utf-8")
    query = analytics_sql.split("-- 5. High-severity", 1)[1].split("/*", 1)[0]
    query = query[query.index("WITH"):].split(";", 1)[0].strip()

    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE leads (lead_id TEXT, company TEXT);
        CREATE TABLE orders (lead_id TEXT, amount REAL);
        CREATE TABLE tickets (lead_id TEXT, status TEXT, severity TEXT);
        INSERT INTO leads VALUES ('L1', 'Example Co');
        INSERT INTO orders VALUES ('L1', 100), ('L1', 200);
        INSERT INTO tickets VALUES
          ('L1', 'Open', 'High'), ('L1', 'Escalated', 'High');
    """)

    result = connection.execute(query).fetchone()
    assert result == ("L1", "Example Co", 300.0, 2)
    connection.close()
