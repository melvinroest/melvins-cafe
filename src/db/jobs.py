import json
from datetime import datetime

import polars as pl

from .client import connection, execute, query_to_polars


def save_jobs(jobs, source_url):
    """Save jobs to database with source URL tracking. Returns count of new jobs inserted."""
    if not jobs:
        return 0

    inserted = 0
    with connection() as conn:
        cursor = conn.cursor()

        for job in jobs:
            # Try to insert new row
            cursor.execute(
                """
                INSERT OR IGNORE INTO avature_job_details
                (domain, job_id, job_url, title, xml_feed_description, pub_date, discovered_via)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    job["domain"],
                    job["job_id"],
                    job["job_url"],
                    job["title"],
                    job["xml_feed_description"],
                    job["pub_date"],
                    json.dumps([source_url]),
                ),
            )

            if cursor.rowcount > 0:
                inserted += 1
            else:
                # Row exists, merge source_url into discovered_via set
                cursor.execute(
                    """
                    SELECT discovered_via FROM avature_job_details
                    WHERE domain = ? AND job_id = ?
                """,
                    (job["domain"], job["job_id"]),
                )
                row = cursor.fetchone()

                existing = set(json.loads(row[0])) if row and row[0] else set()
                existing.add(source_url)

                cursor.execute(
                    """
                    UPDATE avature_job_details
                    SET discovered_via = ?
                    WHERE domain = ? AND job_id = ?
                """,
                    (json.dumps(sorted(existing)),
                     job["domain"], job["job_id"]),
                )

        conn.commit()
    return inserted


def refs_per_ip_df(limit=None, domain=None) -> pl.DataFrame:
    return query_to_polars(
        """
        SELECT d.ip, a.domain, a.job_id, a.job_url
        FROM avature_job_details a
        JOIN domain_ips d ON d.domain = a.domain
        WHERE fetched_at IS NULL
    """
    )


def refs_ips_evenly_spaced() -> pl.DataFrame:
    """
    Return unfetched job refs ordered to evenly interleave IPs.

    Strategy: assign each row a fractional position within [0,1)
    based on its per-IP index, then order by that position.
    This produces a smooth weighted round-robin ordering.
    """
    return query_to_polars(
        """
        WITH base AS (
            SELECT
                d.ip,
                a.domain,
                a.job_id,
                a.job_url,
                ROW_NUMBER() OVER (
                    PARTITION BY d.ip
                    ORDER BY a.job_id
                ) - 1 AS ip_idx,
                COUNT(*) OVER (PARTITION BY d.ip) AS ip_count
            FROM avature_job_details a
            JOIN domain_ips d ON d.domain = a.domain
            WHERE a.fetched_at IS NULL
        )
        SELECT ip, domain, job_id, job_url
        FROM base
        ORDER BY
            (CAST(ip_idx AS REAL) / ip_count),
            ip,
            job_id
    """
    )


def refs_domains_evenly_spaced() -> pl.DataFrame:
    """
    Return unfetched job refs ordered to evenly interleave IPs.

    Strategy: assign each row a fractional position within [0,1)
    based on its per-IP index, then order by that position.
    """
    return query_to_polars(
        """
        WITH base AS (
            SELECT
                d.ip,
                a.domain,
                a.job_id,
                a.job_url,
                ROW_NUMBER() OVER (
                    PARTITION BY d.ip
                    ORDER BY a.job_id
                ) - 1 AS ip_idx,
                COUNT(*) OVER (PARTITION BY d.ip) AS ip_count
            FROM avature_job_details a
            JOIN domain_ips d ON d.domain = a.domain
            WHERE a.fetched_at IS NULL
        )
        SELECT ip, domain, job_id, job_url
        FROM base
        ORDER BY
            (CAST(ip_idx AS REAL) / ip_count),
            ip,
            job_id
    """
    )


def mark_status_for_url(status_code: str, job_url: str):
    """Mark status for jobs that have no relevant content."""
    execute(
        """
        UPDATE avature_job_details
        SET status_code_at_fetch = ?, fetched_at = ?
        WHERE job_url = ?
    """,
        (str(status_code), datetime.now().isoformat(), job_url),
    )


def save_job_html(job_url: str, html: str):
    """Save fetched HTML for a job page, marking it as fetched."""
    execute(
        """
        UPDATE avature_job_details
        SET raw_html = ?, fetched_at = ?
        WHERE job_url = ?
    """,
        (html, datetime.now().isoformat(), job_url),
    )
