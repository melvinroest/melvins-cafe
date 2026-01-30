from datetime import datetime

import polars as pl

from db import get_connection, q


def q_mark_discovery_complete(conn, domain):
    """Mark a domain's job discovery as complete and clear progress."""
    conn.execute("""
        UPDATE avature_domains_xml_stats
        SET jobs_discovery_completed_at = ?, last_probed_id = NULL
        WHERE domain = ?
    """, (datetime.now().isoformat(), domain))
    conn.commit()


def q_get_last_probed_id(conn, domain):
    """Get the last probed ID for resuming discovery."""
    cursor = conn.execute("""
        SELECT last_probed_id FROM avature_domains_xml_stats WHERE domain = ?
    """, (domain,))
    row = cursor.fetchone()
    return row[0] if row and row[0] else None


def q_update_last_probed_id(conn, domain, last_id):
    """Update the last probed ID for a domain."""
    conn.execute("""
        UPDATE avature_domains_xml_stats SET last_probed_id = ? WHERE domain = ?
    """, (last_id, domain))
    conn.commit()


def q_mark_domain_incomplete(conn, domain):
    """Ensure a domain is marked as incomplete."""
    conn.execute("""
        UPDATE avature_domains_xml_stats
        SET is_complete = 0
        WHERE domain = ? AND is_complete = 1
    """, (domain,))
    conn.commit()


def get_domain_ip(domain):
    """Get the IP for a domain from domain_ips table."""
    conn = get_connection()
    cursor = conn.execute("""
        SELECT ip FROM domain_ips WHERE domain = ?
    """, (domain,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row and row[0] else None


def q_fetch_incomplete_domains_df():
    """Fetch incomplete domains ordered by remaining work."""
    return q("""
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
    """)


def q_fetch_complete_domains_df():
    """Fetch domains marked as complete (< 20 jobs) but not yet discovered."""
    return q("""
        SELECT domain, feed_url, est_min_id, est_max_id
        FROM avature_domains_xml_stats
        WHERE is_complete = 1
          AND skip = 0
          AND canonical_domain = domain
          AND jobs_discovery_completed_at IS NULL
    """)


def q_fetch_domain_row(domain_name):
    """Fetch a single domain row by exact domain name."""
    conn = get_connection()
    cursor = conn.execute("""
        SELECT domain, feed_url, est_min_id, est_max_id
        FROM avature_domains_xml_stats
        WHERE domain = ?
    """, (domain_name,))
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return pl.DataFrame([])

    return pl.DataFrame(rows, schema=columns)
