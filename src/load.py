import sqlite3


def create_schema(connection):
    connection.executescript("""
    PRAGMA foreign_keys = ON;
    CREATE TABLE IF NOT EXISTS leads (
      lead_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, email TEXT UNIQUE,
      phone TEXT, company TEXT, company_size INTEGER, industry TEXT, country TEXT,
      source TEXT, status TEXT, created_date TEXT, owner TEXT
    );
    CREATE TABLE IF NOT EXISTS activities (
      activity_id TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
      activity_type TEXT NOT NULL, activity_date TEXT,
      FOREIGN KEY (lead_id) REFERENCES leads(lead_id)
    );
    CREATE TABLE IF NOT EXISTS opportunities (
      opp_id TEXT PRIMARY KEY, lead_id TEXT NOT NULL, stage TEXT NOT NULL,
      amount REAL NOT NULL, close_date TEXT,
      FOREIGN KEY (lead_id) REFERENCES leads(lead_id)
    );
    CREATE TABLE IF NOT EXISTS orders (
      order_id TEXT PRIMARY KEY, lead_id TEXT NOT NULL, order_date TEXT,
      amount REAL NOT NULL, contract_end_date TEXT,
      FOREIGN KEY (lead_id) REFERENCES leads(lead_id)
    );
    CREATE TABLE IF NOT EXISTS tickets (
      ticket_id TEXT PRIMARY KEY, lead_id TEXT NOT NULL, opened_date TEXT,
      status TEXT NOT NULL, severity TEXT NOT NULL,
      FOREIGN KEY (lead_id) REFERENCES leads(lead_id)
    );
    CREATE TABLE IF NOT EXISTS lead_scores (
      lead_id TEXT PRIMARY KEY, score INTEGER NOT NULL,
      FOREIGN KEY (lead_id) REFERENCES leads(lead_id)
    );
    CREATE TABLE IF NOT EXISTS lead_routing (
      lead_id TEXT PRIMARY KEY, lifecycle_stage TEXT NOT NULL, team TEXT NOT NULL,
      priority TEXT NOT NULL, reason TEXT NOT NULL, as_of TEXT NOT NULL,
      FOREIGN KEY (lead_id) REFERENCES leads(lead_id)
    );
    CREATE TABLE IF NOT EXISTS rejects (
      source_file TEXT NOT NULL, source_id TEXT, reason TEXT NOT NULL,
      raw_record TEXT, PRIMARY KEY(source_file, source_id, reason)
    );
    CREATE TABLE IF NOT EXISTS pipeline_runs (
      run_id TEXT PRIMARY KEY, as_of TEXT NOT NULL, status TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS pipeline_stats (
      run_id TEXT NOT NULL, stage TEXT NOT NULL, row_count INTEGER NOT NULL,
      PRIMARY KEY(run_id, stage)
    );
    CREATE TABLE IF NOT EXISTS rule_versions (
      rule_version TEXT PRIMARY KEY,
      sql_threshold INTEGER NOT NULL,
      mql_threshold INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS routing_snapshots (
      run_id TEXT NOT NULL,
      lead_id TEXT NOT NULL,
      lifecycle_stage TEXT NOT NULL,
      team TEXT NOT NULL,
      priority TEXT NOT NULL,
      reason TEXT NOT NULL,
      as_of TEXT NOT NULL,
      rule_version TEXT NOT NULL,
      PRIMARY KEY (run_id, lead_id)
    );
    """)


def clear_derived(connection):
    for table in ("lead_routing", "lead_scores", "activities", "opportunities", "orders", "tickets", "rejects", "leads"):
        connection.execute(f"DELETE FROM {table}")


def load_all(connection, clean_leads, activities, opportunities, orders, tickets,
             routing_rows, rejects, score_rows, run_id, as_of, rule_version,
             sql_threshold, mql_threshold, stats):
    saved_rules = connection.execute(
        "SELECT sql_threshold, mql_threshold FROM rule_versions WHERE rule_version = ?",
        (rule_version,),
    ).fetchone()
    if saved_rules is not None and saved_rules != (sql_threshold, mql_threshold):
        raise ValueError(
            f"Rule version {rule_version!r} already exists with different thresholds; "
            "use a new rule version."
        )

    clear_derived(connection)
    for lead in clean_leads:
        connection.execute("""
            INSERT INTO leads (lead_id,first_name,last_name,email,phone,company,company_size,
            industry,country,source,status,created_date,owner)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            lead["lead_id"], lead["first_name"], lead["last_name"], lead["email"],
            lead["phone"], lead["company"], lead["company_size"], lead["industry"],
            lead["country"], lead["source"], lead["_status"],
            lead["_created"].isoformat() if lead["_created"] else None, lead["owner"],
        ))

    for lead_id, rows in activities.items():
        for row in rows:
            connection.execute("INSERT OR IGNORE INTO activities VALUES (?,?,?,?)", (
                row["activity_id"], lead_id, row["activity_type"],
                row["_activity_date"].isoformat(),
            ))
    for lead_id, rows in opportunities.items():
        for row in rows:
            connection.execute("INSERT OR IGNORE INTO opportunities VALUES (?,?,?,?,?)", (
                row["opp_id"], lead_id, row["_stage"], float(row["_amount"]),
                row["_close_date"].isoformat(),
            ))
    for lead_id, rows in orders.items():
        for row in rows:
            connection.execute("INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?)", (
                row["order_id"], lead_id, row["_order_date"].isoformat(),
                float(row["_amount"]), row["_contract_end"].isoformat(),
            ))
    for lead_id, rows in tickets.items():
        for row in rows:
            connection.execute("INSERT OR IGNORE INTO tickets VALUES (?,?,?,?,?)", (
                row["ticket_id"], lead_id, row["_opened_date"].isoformat(),
                row["_status"], row["_severity"],
            ))

    connection.executemany(
        "INSERT INTO lead_scores VALUES (?,?)",
        [(lead_id, score) for lead_id, score in score_rows.items()],
    )
    connection.executemany("""
        INSERT INTO lead_routing VALUES (?,?,?,?,?,?)
    """, [(row["lead_id"], row["stage"], row["team"], row["priority"], row["reason"], as_of.isoformat())
          for row in routing_rows])
    connection.execute(
        "INSERT OR IGNORE INTO rule_versions VALUES (?,?,?)",
        (rule_version, sql_threshold, mql_threshold),
    )
    connection.executemany("""
        INSERT OR IGNORE INTO rejects VALUES (?,?,?,?)
    """, [(row["source_file"], row["source_id"], row["reason"], row["raw_record"])
          for row in rejects])
    connection.execute("INSERT OR REPLACE INTO pipeline_runs VALUES (?,?,?)",
                       (run_id, as_of.isoformat(), "success"))
    connection.executemany("""
        INSERT OR REPLACE INTO routing_snapshots
        VALUES (?,?,?,?,?,?,?,?)
    """, [
        (run_id, row["lead_id"], row["stage"], row["team"], row["priority"],
         row["reason"], as_of.isoformat(), rule_version)
        for row in routing_rows
    ])
    connection.executemany(
        "INSERT OR REPLACE INTO pipeline_stats VALUES (?,?,?)",
        [(run_id, name, count) for name, count in stats.items()],
    )
    connection.commit()
