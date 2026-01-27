# migrations.py
"""
Database migrations for career_checks.db
Run with: python migrations.py <migration_name>
"""
from db import get_connection


def migration_001_add_skip_columns():
    """
    Add canonical_domain, skip, skip_reason columns and trigger.
    Executed: 2026-01-27
    """
    conn = get_connection()

    cursor = conn.execute("PRAGMA table_info(avature_domains_xml_stats)")
    columns = {row[1] for row in cursor.fetchall()}

    if 'canonical_domain' not in columns:
        conn.execute("ALTER TABLE avature_domains_xml_stats ADD COLUMN canonical_domain TEXT")
        print("Added canonical_domain column")
    if 'skip' not in columns:
        conn.execute("ALTER TABLE avature_domains_xml_stats ADD COLUMN skip BOOLEAN DEFAULT 0")
        print("Added skip column")
    if 'skip_reason' not in columns:
        conn.execute("ALTER TABLE avature_domains_xml_stats ADD COLUMN skip_reason TEXT")
        print("Added skip_reason column")

    # Set canonical_domain to domain for existing rows where it's NULL
    result = conn.execute("UPDATE avature_domains_xml_stats SET canonical_domain = domain WHERE canonical_domain IS NULL")
    print(f"Set canonical_domain for {result.rowcount} rows")

    conn.commit()

    # Trigger to auto-populate canonical_domain on insert
    conn.execute("DROP TRIGGER IF EXISTS set_canonical_domain")
    conn.execute("""
        CREATE TRIGGER set_canonical_domain
        AFTER INSERT ON avature_domains_xml_stats
        WHEN NEW.canonical_domain IS NULL
        BEGIN
            UPDATE avature_domains_xml_stats
            SET canonical_domain = domain
            WHERE domain = NEW.domain;
        END
    """)
    print("Created trigger set_canonical_domain")

    conn.commit()
    conn.close()
    print("Migration complete")


def migration_002_add_jobs_discovery_completed_at():
    """
    Add jobs_discovery_completed_at column to track when domain probing finished.
    Executed: 2026-01-27
    """
    conn = get_connection()

    cursor = conn.execute("PRAGMA table_info(avature_domains_xml_stats)")
    columns = {row[1] for row in cursor.fetchall()}

    if 'jobs_discovery_completed_at' not in columns:
        conn.execute("ALTER TABLE avature_domains_xml_stats ADD COLUMN jobs_discovery_completed_at TEXT")
        print("Added jobs_discovery_completed_at column")
    else:
        print("Column jobs_discovery_completed_at already exists")

    conn.commit()
    conn.close()
    print("Migration complete")


def migration_003_add_discovered_via():
    """
    Add discovered_via column to track which URLs were used to discover each job.
    Stored as JSON array of unique URL strings.
    Executed: 2026-01-27
    """
    conn = get_connection()

    cursor = conn.execute("PRAGMA table_info(avature_job_details)")
    columns = {row[1] for row in cursor.fetchall()}

    if 'discovered_via' not in columns:
        conn.execute("ALTER TABLE avature_job_details ADD COLUMN discovered_via TEXT")
        print("Added discovered_via column")
    else:
        print("Column discovered_via already exists")

    conn.commit()
    conn.close()
    print("Migration complete")


MIGRATIONS = {
    "001_add_skip_columns": migration_001_add_skip_columns,
    "002_add_jobs_discovery_completed_at": migration_002_add_jobs_discovery_completed_at,
    "003_add_discovered_via": migration_003_add_discovered_via,
}


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Available migrations:")
        for name in MIGRATIONS:
            print(f"  {name}")
        print("\nUsage: python migrations.py <migration_name>")
    else:
        name = sys.argv[1]
        if name in MIGRATIONS:
            MIGRATIONS[name]()
        else:
            print(f"Unknown migration: {name}")
