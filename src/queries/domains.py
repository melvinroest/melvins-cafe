from datetime import datetime

from db import get_connection, q


def mark_discovery_complete(conn, domain):
    """Mark a domain's job discovery as complete and clear progress."""
    conn.execute("""
        UPDATE avature_domains_xml_stats
        SET jobs_discovery_completed_at = ?, last_probed_id = NULL
        WHERE domain = ?
    """, (datetime.now().isoformat(), domain))
    conn.commit()


def get_last_probed_id(conn, domain):
    """Get the last probed ID for resuming discovery."""
    cursor = conn.execute("""
        SELECT last_probed_id FROM avature_domains_xml_stats WHERE domain = ?
    """, (domain,))
    row = cursor.fetchone()
    return row[0] if row and row[0] else None


def update_last_probed_id(conn, domain, last_id):
    """Update the last probed ID for a domain."""
    conn.execute("""
        UPDATE avature_domains_xml_stats SET last_probed_id = ? WHERE domain = ?
    """, (last_id, domain))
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


def fetch_incomplete_domains_df():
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
