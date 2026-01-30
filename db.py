# db.py
import sqlite3
import polars as pl

DB_PATH = "avature_jobs.db"

def _init_db():
    conn = sqlite3.connect(DB_PATH)
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS domains (
            domain TEXT PRIMARY KEY
        )
    """)
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS domain_status (
            domain TEXT PRIMARY KEY,
            category TEXT,
            has_careers BOOLEAN,
            final_url TEXT,
            status INTEGER,
            error TEXT,
            checked_at TEXT,
            raw TEXT
        )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS avature_domains_xml_stats (
        domain TEXT PRIMARY KEY,
        is_complete BOOLEAN,
        est_min_id INTEGER,
        est_max_id INTEGER,
        highest_pub_date TEXT,
        address_space INTEGER,
        density INTEGER,
        feed_url TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        canonical_domain TEXT,
        skip BOOLEAN DEFAULT 0,
        skip_reason TEXT,
        jobs_discovery_completed_at TEXT,
        last_probed_id INTEGER
    )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS avature_job_details (
            domain TEXT NOT NULL,
            job_id INTEGER NOT NULL,
            job_url TEXT NOT NULL,
            title TEXT,
            xml_feed_description TEXT,
            pub_date TEXT,
            raw_html TEXT,
            discovered_at TEXT DEFAULT CURRENT_TIMESTAMP,
            fetched_at TEXT,
            discovered_via TEXT,
            PRIMARY KEY (domain, job_id),
            FOREIGN KEY (domain) REFERENCES avature_domains_xml_stats(domain)
        )
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS domain_ips (
            domain TEXT PRIMARY KEY,
            ip TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS ips (
            ip TEXT PRIMARY KEY,
            comment TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS scrape_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT NOT NULL,
            ip TEXT,
            vpn_config TEXT,
            started_at TEXT,
            ended_at TEXT,
            requests_made INTEGER,
            jobs_found INTEGER,
            outcome TEXT
        )
        """)
    conn.commit()

    conn.close()

def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    return sqlite3.connect(db_path)

def q(query):
    conn = get_connection()
    df = pl.read_database(query, conn)
    conn.close()
    return df

# Initialize on import
_init_db()
