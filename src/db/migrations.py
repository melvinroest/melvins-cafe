# migrations.py
"""
Database migrations for avature_jobs.db
Run with: python migrations.py <migration_name>
"""
import logging
from .client import connection, execute

logger = logging.getLogger(__name__)


def migration_001_add_skip_columns():
    """
    Add canonical_domain, skip, skip_reason columns and trigger.
    Executed: 2026-01-27
    """
    with connection() as conn:
        cursor = conn.execute("PRAGMA table_info(avature_domains_xml_stats)")
        columns = {row[1] for row in cursor.fetchall()}

        if "canonical_domain" not in columns:
            conn.execute(
                "ALTER TABLE avature_domains_xml_stats ADD COLUMN canonical_domain TEXT"
            )
            logger.info("Added canonical_domain column")
        if "skip" not in columns:
            conn.execute(
                "ALTER TABLE avature_domains_xml_stats ADD COLUMN skip BOOLEAN DEFAULT 0"
            )
            logger.info("Added skip column")
        if "skip_reason" not in columns:
            conn.execute(
                "ALTER TABLE avature_domains_xml_stats ADD COLUMN skip_reason TEXT"
            )
            logger.info("Added skip_reason column")

        # Set canonical_domain to domain for existing rows where it's NULL
        result = conn.execute(
            "UPDATE avature_domains_xml_stats SET canonical_domain = domain WHERE canonical_domain IS NULL"
        )
        logger.info(f"Set canonical_domain for {result.rowcount} rows")

        conn.commit()

        # Trigger to auto-populate canonical_domain on insert
        conn.execute("DROP TRIGGER IF EXISTS set_canonical_domain")
        conn.execute(
            """
            CREATE TRIGGER set_canonical_domain
            AFTER INSERT ON avature_domains_xml_stats
            WHEN NEW.canonical_domain IS NULL
            BEGIN
                UPDATE avature_domains_xml_stats
                SET canonical_domain = domain
                WHERE domain = NEW.domain;
            END
        """
        )
        logger.info("Created trigger set_canonical_domain")

        conn.commit()

    logger.info("Migration complete")


def migration_002_add_jobs_discovery_completed_at():
    """
    Add jobs_discovery_completed_at column to track when domain probing finished.
    Executed: 2026-01-27
    """
    with connection() as conn:
        cursor = conn.execute("PRAGMA table_info(avature_domains_xml_stats)")
        columns = {row[1] for row in cursor.fetchall()}

        if "jobs_discovery_completed_at" not in columns:
            conn.execute(
                "ALTER TABLE avature_domains_xml_stats ADD COLUMN jobs_discovery_completed_at TEXT"
            )
            logger.info("Added jobs_discovery_completed_at column")
        else:
            logger.info("Column jobs_discovery_completed_at already exists")

        conn.commit()

    logger.info("Migration complete")


def migration_003_add_discovered_via():
    """
    Add discovered_via column to track which URLs were used to discover each job.
    Stored as JSON array of unique URL strings.
    Executed: 2026-01-27
    """
    with connection() as conn:
        cursor = conn.execute("PRAGMA table_info(avature_job_details)")
        columns = {row[1] for row in cursor.fetchall()}

        if "discovered_via" not in columns:
            conn.execute(
                "ALTER TABLE avature_job_details ADD COLUMN discovered_via TEXT"
            )
            logger.info("Added discovered_via column")
        else:
            logger.info("Column discovered_via already exists")

        conn.commit()

    logger.info("Migration complete")


def migration_004_add_last_probed_id():
    """
    Add last_probed_id column to track progress for resumable discovery.
    Executed: 2026-01-28
    """
    with connection() as conn:
        cursor = conn.execute("PRAGMA table_info(avature_domains_xml_stats)")
        columns = {row[1] for row in cursor.fetchall()}

        if "last_probed_id" not in columns:
            conn.execute(
                "ALTER TABLE avature_domains_xml_stats ADD COLUMN last_probed_id INTEGER"
            )
            logger.info("Added last_probed_id column")
        else:
            logger.info("Column last_probed_id already exists")

        conn.commit()

    logger.info("Migration complete")


def migration_005_add_domain_ips():
    """
    Add domain_ips table to track IP addresses of domains.
    Domains on the same IP likely share rate limits.
    Executed: 2026-01-28
    """
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_ips (
                domain TEXT PRIMARY KEY,
                ip TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """
        )
        logger.info("Created domain_ips table")

        conn.commit()

    logger.info("Migration complete")


def migration_006_add_ips_table():
    """
    Add ips table to store analysis/comments about IP clusters.
    Executed: 2026-01-28
    """
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ips (
                ip TEXT PRIMARY KEY,
                comment TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """
        )
        logger.info("Created ips table")

        # Populate with initial analysis
        ip_analysis = [
            ("13.236.132.89", "Likely AWS Sydney (ap-southeast-2) - 10 domains"),
            (
                "51.163.163.168",
                "Likely Azure Europe - part of 51.163.163.x cluster (~27 domains total)",
            ),
            ("51.163.163.169", "Likely Azure Europe - part of 51.163.163.x cluster"),
            ("51.163.163.136", "Likely Azure Europe - part of 51.163.163.x cluster"),
            ("51.163.163.173", "Likely Azure Europe - part of 51.163.163.x cluster"),
            ("51.163.163.163", "Likely Azure Europe - part of 51.163.163.x cluster"),
            ("51.163.163.159", "Likely Azure Europe - part of 51.163.163.x cluster"),
            ("51.163.163.156", "Likely Azure Europe - part of 51.163.163.x cluster"),
            ("51.163.163.157", "Likely Azure Europe - part of 51.163.163.x cluster"),
            (
                "74.217.56.173",
                "Likely US - part of 74.217.56.x cluster (~18 domains total)",
            ),
            ("74.217.56.210", "Likely US - part of 74.217.56.x cluster"),
            ("74.217.56.218", "Likely US - part of 74.217.56.x cluster"),
            ("74.217.56.219", "Likely US - part of 74.217.56.x cluster"),
            ("74.217.56.201", "Likely US - part of 74.217.56.x cluster"),
            ("74.217.56.223", "Likely US - part of 74.217.56.x cluster"),
            (
                "209.137.158.201",
                "Likely US - part of 209.137.158.x cluster (~20 domains total)",
            ),
            ("209.137.158.226", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.139", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.205", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.211", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.135", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.146", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.195", "Likely US - part of 209.137.158.x cluster"),
            ("209.137.158.132", "Likely US - part of 209.137.158.x cluster"),
            ("18.168.66.124", "Likely AWS London (eu-west-2) - 5 domains"),
            ("18.141.64.255", "Likely AWS Singapore (ap-southeast-1) - 5 domains"),
            ("95.172.66.165", "Likely Europe - part of 95.172.66.x cluster"),
            ("95.172.66.222", "Likely Europe - part of 95.172.66.x cluster"),
            ("95.172.66.166", "Likely Europe - part of 95.172.66.x cluster"),
        ]

        for ip, comment in ip_analysis:
            conn.execute(
                """
                INSERT OR IGNORE INTO ips (ip, comment) VALUES (?, ?)
            """,
                (ip, comment),
            )

        logger.info(f"Inserted {len(ip_analysis)} IP analyses")

        conn.commit()

    logger.info("Migration complete")


def migration_007_rename_description_column():
    """
    Rename description to xml_feed_description in avature_job_details.
    The actual description will come from raw_html later.
    Executed: 2026-01-28
    """
    with connection() as conn:
        cursor = conn.execute("PRAGMA table_info(avature_job_details)")
        columns = {row[1] for row in cursor.fetchall()}

        if "description" in columns:
            conn.execute(
                """
                ALTER TABLE avature_job_details
                RENAME COLUMN description TO xml_feed_description
            """
            )
            logger.info("Renamed description -> xml_feed_description")
        elif "xml_feed_description" in columns:
            logger.info("Column already named xml_feed_description, skipping")
        else:
            logger.info("Neither column exists, skipping")

        conn.commit()

    logger.info("Migration complete")


def migration_008_add_scrape_sessions():
    """
    Add scrape_sessions table to track VPN usage per domain.
    Executed: 2026-01-28
    """
    with connection() as conn:
        conn.execute(
            """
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
        """
        )
        logger.info("Created scrape_sessions table")

        conn.commit()

    logger.info("Migration complete")


def migration_009_fix_requests_made_zeros():
    """
    Set requests_made to NULL where it was incorrectly recorded as 0.
    Executed: 2026-01-31
    """
    with connection() as conn:
        conn.execute(
            """
            UPDATE scrape_sessions
            SET requests_made = NULL
            WHERE requests_made = 0
        """
        )
        logger.info("Set requests_made to NULL where it was 0")

        conn.commit()

    logger.info("Migration complete")


def migration_010_make_scrape_sessions_domain_nullable():
    """
    Make domain column nullable in scrape_sessions.
    IP-based scraping doesn't have a single domain.
    Executed: 2026-01-31
    """
    with connection() as conn:
        # SQLite doesn't support ALTER COLUMN, so recreate the table
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scrape_sessions_new (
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

        conn.execute(
            """
            INSERT INTO scrape_sessions_new
            SELECT * FROM scrape_sessions
        """
        )

        conn.execute("DROP TABLE scrape_sessions")
        conn.execute(
            "ALTER TABLE scrape_sessions_new RENAME TO scrape_sessions")
        conn.commit()

    logger.info("Made scrape_sessions.domain nullable")


def migration_011_add_status_code_to_job_details_fetch():
    """
    Hitting 202s, need to record them
    """
    with connection() as conn:
        execute(
            """
            ALTER TABLE avature_job_details ADD COLUMN status_code_at_fetch TEXT
        """
        )
        logger.info("Added status code column for fetched html to distinguish")


# I want to analyze the plaintext data because it's fun - the official challenge is over. Just doing this for fun.


def migration_012_add_plain_text_column_to_avature_job_details():
    """
    Adding a plain_text column
    """
    with connection() as conn:
        execute(
            """
            ALTER TABLE avature_job_details ADD COLUMN plain_text TEXT
        """
        )
        logger.info(
            "Added plain_text column because I want to analyze the plain text of the vacancy"
        )


def migration_013_add_apply_link_to_avature_job_details():
    """
    Adding an apply link column
    """
    with connection() as conn:
        execute(
            """
            ALTER TABLE avature_job_details ADD COLUMN applicationmethods_href TEXT;
        """
        )
        logger.info(
            "Added plain_text column because I want to analyze the plain text of the vacancy"
        )


MIGRATIONS = {
    "001_add_skip_columns": migration_001_add_skip_columns,
    "002_add_jobs_discovery_completed_at": migration_002_add_jobs_discovery_completed_at,
    "003_add_discovered_via": migration_003_add_discovered_via,
    "004_add_last_probed_id": migration_004_add_last_probed_id,
    "005_add_domain_ips": migration_005_add_domain_ips,
    "006_add_ips_table": migration_006_add_ips_table,
    "007_rename_description_column": migration_007_rename_description_column,
    "008_add_scrape_sessions": migration_008_add_scrape_sessions,
    "009_fix_requests_made_zeros": migration_009_fix_requests_made_zeros,
    "010_make_scrape_sessions_domain_nullable": migration_010_make_scrape_sessions_domain_nullable,
    "011_add_status_code_to_job_details_fetch": migration_011_add_status_code_to_job_details_fetch,
    "012_add_plain_text_column_to_avature_job_details": migration_012_add_plain_text_column_to_avature_job_details,
    "013_add_apply_link_to_avature_job_details": migration_013_add_apply_link_to_avature_job_details,
}


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        logger.info("Available migrations:")
        for name in MIGRATIONS:
            logger.info(f"  {name}")
        logger.info("\nUsage: python migrations.py <migration_name>")
    else:
        name = sys.argv[1]
        if name in MIGRATIONS:
            MIGRATIONS[name]()
        else:
            logger.info(f"Unknown migration: {name}")
