# db.py
import sqlite3
from contextlib import contextmanager

import polars as pl

DB_PATH = "avature_jobs.db"


def _init_db():
    create_schema()


def create_schema():
    execute(
        """
        CREATE TABLE IF NOT EXISTS domains (
            domain TEXT PRIMARY KEY
        )
    """
    )

    execute(
        """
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
    """
    )

    execute(
        """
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
    """
    )

    execute(
        """
        CREATE TABLE IF NOT EXISTS avature_job_details (
            domain TEXT NOT NULL,
            job_id INTEGER NOT NULL,
            job_url TEXT NOT NULL,
            title TEXT,
            xml_feed_description TEXT,
            pub_date TEXT,
            raw_html TEXT,
            discovered_at TEXT DEFAULT CURRENT_TIMESTAMP,
            discovered_via TEXT,
            fetched_at TEXT,
            status_code_at_fetch TEXT,
            PRIMARY KEY (domain, job_id),
            FOREIGN KEY (domain) REFERENCES avature_domains_xml_stats(domain)
        )
    """
    )

    execute(
        """
        CREATE TABLE IF NOT EXISTS domain_ips (
            domain TEXT PRIMARY KEY,
            ip TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """
    )

    execute(
        """
        CREATE TABLE IF NOT EXISTS ips (
            ip TEXT PRIMARY KEY,
            comment TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """
    )

    execute(
        """
        CREATE TABLE IF NOT EXISTS scrape_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT,
            ip TEXT,
            vpn_config TEXT,
            started_at TEXT,
            ended_at TEXT,
            requests_made INTEGER,
            jobs_found INTEGER,
            outcome TEXT
        )
    """
    )

    # --- Zipf tables (title, body, both) ---
    execute(
        """
        CREATE TABLE IF NOT EXISTS zipf_title_words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT NOT NULL UNIQUE,
            count INTEGER NOT NULL,
            rank INTEGER NOT NULL,
            computed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """
    )

    execute(
        """
        CREATE TABLE IF NOT EXISTS zipf_body_words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT NOT NULL UNIQUE,
            count INTEGER NOT NULL,
            rank INTEGER NOT NULL,
            computed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """
    )

    execute(
        """
        CREATE TABLE IF NOT EXISTS zipf_both_words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT NOT NULL UNIQUE,
            count INTEGER NOT NULL,
            rank INTEGER NOT NULL,
            computed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """
    )

    # --- Per-vacancy wordcloud words ---
    execute(
        """
        CREATE TABLE IF NOT EXISTS vacancy_wordcloud_words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT NOT NULL,
            job_id INTEGER NOT NULL,
            zipf_source TEXT NOT NULL,       -- "title" | "body" | "both"
            word TEXT NOT NULL,
            zipf_word_id INTEGER,            -- id in the relevant zipf_* table
            zipf_count INTEGER,
            zipf_rank INTEGER,
            computed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (domain, job_id, zipf_source, word)
        )
    """
    )


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    """Get a raw connection. Caller is responsible for closing."""
    return sqlite3.connect(db_path)


@contextmanager
def connection(db_path: str = DB_PATH):
    """Context manager for database connections."""
    conn = sqlite3.connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def execute(query, params=()):
    """Execute a single statement and commit."""
    with connection() as conn:
        conn.execute(query, params)
        conn.commit()


def query_to_polars(query, **kwargs) -> pl.DataFrame:
    with connection() as conn:
        return pl.read_database(query, conn, **kwargs)


# Initialize on import
_init_db()
