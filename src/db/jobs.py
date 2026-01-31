import json

import polars as pl

from .client import connection, query_to_polars

def save_jobs(jobs, source_url):
    """Save jobs to database with source URL tracking. Returns count of new jobs inserted."""
    if not jobs:
        return 0

    inserted = 0
    with connection() as conn:
        cursor = conn.cursor()

        for job in jobs:
            # Try to insert new row
            cursor.execute("""
                INSERT OR IGNORE INTO avature_job_details
                (domain, job_id, job_url, title, xml_feed_description, pub_date, discovered_via)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (job['domain'], job['job_id'], job['job_url'],
                  job['title'], job['xml_feed_description'], job['pub_date'],
                  json.dumps([source_url])))

            if cursor.rowcount > 0:
                inserted += 1
            else:
                # Row exists, merge source_url into discovered_via set
                cursor.execute("""
                    SELECT discovered_via FROM avature_job_details
                    WHERE domain = ? AND job_id = ?
                """, (job['domain'], job['job_id']))
                row = cursor.fetchone()

                existing = set(json.loads(row[0])) if row and row[0] else set()
                existing.add(source_url)

                cursor.execute("""
                    UPDATE avature_job_details
                    SET discovered_via = ?
                    WHERE domain = ? AND job_id = ?
                """, (json.dumps(sorted(existing)), job['domain'], job['job_id']))

        conn.commit()
    return inserted


def refs_per_ip_df(limit=None, domain=None) -> pl.DataFrame:
    return query_to_polars("""
        SELECT d.ip, a.domain, a.job_id, a.job_url
        FROM avature_job_details a
        JOIN domain_ips d ON d.domain = a.domain
        WHERE fetched_at IS NULL
    """)
