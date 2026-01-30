import json


def q_save_jobs(conn, jobs, source_url):
    """Save jobs to database with source URL tracking. Returns count of new jobs inserted."""
    if not jobs:
        return 0

    cursor = conn.cursor()
    inserted = 0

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
