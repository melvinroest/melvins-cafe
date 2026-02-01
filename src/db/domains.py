from datetime import datetime
import polars as pl
from .client import connection, execute, query_to_polars


def mark_discovery_complete(domain):
    """Mark a domain's job discovery as complete and clear progress."""
    execute(
        """
        UPDATE avature_domains_xml_stats
        SET jobs_discovery_completed_at = ?, last_probed_id = NULL
        WHERE domain = ?
    """,
        (datetime.now().isoformat(), domain),
    )


def get_last_probed_id(domain):
    """Get the last probed ID for resuming discovery."""
    with connection() as conn:
        cursor = conn.execute(
            """
            SELECT last_probed_id FROM avature_domains_xml_stats WHERE domain = ?
        """,
            (domain,),
        )
        row = cursor.fetchone()
        return row[0] if row and row[0] else None


def update_last_probed_id(domain, last_id):
    """Update the last probed ID for a domain."""
    execute(
        """
        UPDATE avature_domains_xml_stats SET last_probed_id = ? WHERE domain = ?
    """,
        (last_id, domain),
    )


def mark_domain_incomplete(domain):
    """Ensure a domain is marked as incomplete."""
    execute(
        """
        UPDATE avature_domains_xml_stats
        SET is_complete = 0
        WHERE domain = ? AND is_complete = 1
    """,
        (domain,),
    )


def get_domain_ip(domain):
    """Get the IP for a domain from domain_ips table."""
    with connection() as conn:
        cursor = conn.execute(
            """
            SELECT ip FROM domain_ips WHERE domain = ?
        """,
            (domain,),
        )
        row = cursor.fetchone()
        return row[0] if row and row[0] else None


def fetch_for_remaining_work_df() -> pl.DataFrame:
    """Fetch domains ordered by remaining work."""
    return query_to_polars(
        """
        SELECT s.domain, s.feed_url, s.est_min_id, s.est_max_id, s.address_space, s.last_probed_id,
            d.ip,
            CASE
                WHEN s.last_probed_id IS NOT NULL THEN s.est_max_id - s.last_probed_id
                ELSE s.address_space
            END AS remaining_work
        FROM avature_domains_xml_stats s
        LEFT JOIN domain_ips d ON s.domain = d.domain
        WHERE s.is_complete = 0
          AND s.skip = 0
          AND s.canonical_domain = s.domain
          AND s.jobs_discovery_completed_at IS NULL
        ORDER BY remaining_work ASC
    """
    )
