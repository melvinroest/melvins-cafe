from db import q


def q_get_discovery_status_stats():
    """Return aggregate discovery status counts."""
    return q("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN jobs_discovery_completed_at IS NOT NULL THEN 1 ELSE 0 END) as completed,
            SUM(CASE WHEN jobs_discovery_completed_at IS NULL AND last_probed_id IS NOT NULL THEN 1 ELSE 0 END) as in_progress,
            SUM(CASE WHEN jobs_discovery_completed_at IS NULL AND last_probed_id IS NULL THEN 1 ELSE 0 END) as not_started,
            SUM(CASE WHEN skip = 1 THEN 1 ELSE 0 END) as skipped
        FROM avature_domains_xml_stats
        WHERE canonical_domain = domain
    """)


def q_get_remaining_ids_df():
    """Return remaining IDs per domain for estimating batches."""
    return q("""
        SELECT
            domain,
            CASE
                WHEN last_probed_id IS NOT NULL THEN est_max_id - last_probed_id
                ELSE address_space
            END AS remaining_ids
        FROM avature_domains_xml_stats
        WHERE canonical_domain = domain
        AND skip = 0
        AND jobs_discovery_completed_at IS NULL
    """)
