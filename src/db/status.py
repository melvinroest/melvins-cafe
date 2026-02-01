import polars as pl

from .client import query_to_polars


def jobref_summary_stats() -> pl.DataFrame:
    """Return aggregate discovery status counts."""
    return query_to_polars(
        """
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN jobs_discovery_completed_at IS NOT NULL THEN 1 ELSE 0 END) as completed,
            SUM(CASE WHEN jobs_discovery_completed_at IS NULL AND last_probed_id IS NOT NULL THEN 1 ELSE 0 END) as in_progress,
            SUM(CASE WHEN jobs_discovery_completed_at IS NULL AND last_probed_id IS NULL THEN 1 ELSE 0 END) as not_started,
            SUM(CASE WHEN skip = 1 THEN 1 ELSE 0 END) as skipped
        FROM avature_domains_xml_stats
        WHERE canonical_domain = domain
    """
    )


def jobref_remaining_ids_per_domain() -> pl.DataFrame:
    """Return remaining IDs per domain for estimating batches."""
    return query_to_polars(
        """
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
    """
    )


def job_summary_stats() -> pl.DataFrame:
    """Return aggregate job page fetch status counts."""
    return query_to_polars(
        """
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN fetched_at IS NOT NULL THEN 1 ELSE 0 END) as fetched,
            SUM(CASE WHEN fetched_at IS NULL THEN 1 ELSE 0 END) as remaining
        FROM avature_job_details
    """
    )
