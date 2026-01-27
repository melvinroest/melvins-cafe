import time
import math
from datetime import datetime
import requests
from db import get_connection, q
from xml_parser import parse_xml_feed

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}

BATCH_SIZE = 20
REQUEST_DELAY = 0.5  # seconds between requests


def create_session(domain):
    """Create a session with cookies from hitting /careers first."""
    session = requests.Session()
    session.headers.update(HEADERS)
    try:
        session.get(f"https://{domain}/careers", timeout=10)
    except Exception:
        pass  # Continue anyway, some domains don't need cookies
    return session


def parse_jobs_from_response(domain, text):
    """Parse job data from XML feed response."""
    result = parse_xml_feed(text)
    if not result:
        return []

    items, _ = result
    if isinstance(items, dict):
        items = [items]

    jobs = []
    for item in items:
        job_url = item.get('link') or item.get('guid', {}).get('#text') or item.get('guid')
        if not job_url:
            continue

        try:
            job_id = int(job_url.rstrip('/').split('/')[-1])
        except ValueError:
            continue  # Skip if ID isn't numeric

        jobs.append({
            'domain': domain,
            'job_id': job_id,
            'job_url': job_url,
            'title': item.get('title'),
            'description': item.get('description'),
            'pub_date': item.get('pubDate')
        })

    return jobs


def save_jobs(conn, jobs):
    """Save jobs to database. Returns count of new jobs inserted."""
    if not jobs:
        return 0

    cursor = conn.cursor()
    inserted = 0
    for job in jobs:
        cursor.execute("""
            INSERT OR IGNORE INTO avature_job_details
            (domain, job_id, job_url, title, description, pub_date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (job['domain'], job['job_id'], job['job_url'],
              job['title'], job['description'], job['pub_date']))
        inserted += cursor.rowcount

    conn.commit()
    return inserted


def mark_discovery_complete(conn, domain):
    """Mark a domain's job discovery as complete."""
    conn.execute("""
        UPDATE avature_domains_xml_stats
        SET jobs_discovery_completed_at = ?
        WHERE domain = ?
    """, (datetime.now().isoformat(), domain))
    conn.commit()


def fetch_default_feed(session, domain, feed_url):
    """Fetch the default feed. Returns (jobs, is_complete)."""
    try:
        r = session.get(feed_url, timeout=10)
        if r.status_code != 200:
            print(f"  {domain}: HTTP {r.status_code}")
            return [], None

        jobs = parse_jobs_from_response(domain, r.text)
        is_complete = len(jobs) < BATCH_SIZE
        return jobs, is_complete

    except Exception as e:
        print(f"  {domain}: Error - {e}")
        return [], None


def calculate_search_range(est_min_id, est_max_id):
    """Calculate the search range with margin for error."""
    spread = est_max_id - est_min_id
    margin = max(int(spread * 0.02), 500)

    search_min = max(1, est_min_id - margin)
    search_max = est_max_id + margin

    return search_min, search_max


def generate_id_batches(search_min, search_max, batch_size=BATCH_SIZE):
    """Generate batches of consecutive IDs."""
    for start in range(search_min, search_max + 1, batch_size):
        end = min(start + batch_size - 1, search_max)
        yield list(range(start, end + 1))


def probe_id_batch(session, domain, id_batch):
    """Probe a batch of IDs. Returns list of jobs found."""
    # Build space-separated ID string
    id_string = " ".join(str(id) for id in id_batch)
    url = f"https://{domain}/careers/SearchJobs/{id_string}/feed/"

    try:
        r = session.get(url, timeout=10)
        if r.status_code != 200:
            return []

        jobs = parse_jobs_from_response(domain, r.text)
        # Filter to only jobs whose ID was in our batch (avoid false positives)
        batch_set = set(id_batch)
        return [j for j in jobs if j['job_id'] in batch_set]

    except Exception:
        return []


def discover_complete_domains():
    """Discover jobs for domains with < 20 jobs (single page)."""
    domains_df = q("""
        SELECT domain, feed_url
        FROM avature_domains_xml_stats
        WHERE is_complete = 1
          AND skip = 0
          AND canonical_domain = domain
          AND jobs_discovery_completed_at IS NULL
    """)

    if len(domains_df) == 0:
        print("No complete domains to process.")
        return

    print(f"Processing {len(domains_df)} complete domains...")

    conn = get_connection()
    total_jobs = 0

    for row in domains_df.iter_rows(named=True):
        domain = row['domain']
        feed_url = row['feed_url']

        session = create_session(domain)
        jobs, _ = fetch_default_feed(session, domain, feed_url)

        if jobs:
            inserted = save_jobs(conn, jobs)
            total_jobs += inserted
            print(f"  {domain}: {len(jobs)} jobs ({inserted} new)")
        else:
            print(f"  {domain}: 0 jobs")

        mark_discovery_complete(conn, domain)

    conn.close()
    print(f"\nComplete domains: {total_jobs} total jobs saved.")


def discover_incomplete_domain(domain, feed_url, est_min_id, est_max_id):
    """Discover all jobs for a single incomplete domain via batch probing."""
    conn = get_connection()
    session = create_session(domain)

    # First, try default feed to get initial jobs
    jobs, is_actually_complete = fetch_default_feed(session, domain, feed_url)

    if is_actually_complete:
        # Fewer than 20 jobs, we got them all
        inserted = save_jobs(conn, jobs)
        mark_discovery_complete(conn, domain)
        print(f"  {domain}: Actually complete! {len(jobs)} jobs ({inserted} new)")
        conn.close()
        return len(jobs)

    # Save initial batch
    total_found = len(jobs)
    save_jobs(conn, jobs)

    # Calculate search range and probe
    search_min, search_max = calculate_search_range(est_min_id, est_max_id)
    total_ids = search_max - search_min + 1
    total_batches = math.ceil(total_ids / BATCH_SIZE)

    print(f"  {domain}: Probing IDs {search_min:,} to {search_max:,} ({total_batches:,} batches)")

    batches_done = 0
    for id_batch in generate_id_batches(search_min, search_max):
        jobs = probe_id_batch(session, domain, id_batch)

        if jobs:
            inserted = save_jobs(conn, jobs)
            total_found += inserted

        batches_done += 1

        # Progress update every 100 batches
        if batches_done % 100 == 0:
            pct = (batches_done / total_batches) * 100
            print(f"    {batches_done}/{total_batches} batches ({pct:.1f}%) - {total_found} jobs found")

        time.sleep(REQUEST_DELAY)

    mark_discovery_complete(conn, domain)
    conn.close()
    print(f"  {domain}: Complete - {total_found} jobs found")
    return total_found


def discover_incomplete_domains(limit=None):
    """Discover jobs for all incomplete domains."""
    domains_df = q("""
        SELECT domain, feed_url, est_min_id, est_max_id, address_space
        FROM avature_domains_xml_stats
        WHERE is_complete = 0
          AND skip = 0
          AND canonical_domain = domain
          AND jobs_discovery_completed_at IS NULL
        ORDER BY address_space ASC
    """)

    if len(domains_df) == 0:
        print("No incomplete domains to process.")
        return

    if limit:
        domains_df = domains_df.head(limit)

    print(f"Processing {len(domains_df)} incomplete domains (smallest first)...")

    for row in domains_df.iter_rows(named=True):
        discover_incomplete_domain(
            domain=row['domain'],
            feed_url=row['feed_url'],
            est_min_id=row['est_min_id'],
            est_max_id=row['est_max_id']
        )
        print()  # Blank line between domains


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        cmd = sys.argv[1]

        if cmd == "complete":
            discover_complete_domains()

        elif cmd == "incomplete":
            limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
            discover_incomplete_domains(limit=limit)

        elif cmd == "domain":
            if len(sys.argv) < 3:
                print("Usage: python jobdetails_discovery.py domain <domain_name>")
                sys.exit(1)
            domain_name = sys.argv[2]
            row = q(f"""
                SELECT domain, feed_url, est_min_id, est_max_id
                FROM avature_domains_xml_stats
                WHERE domain = '{domain_name}'
            """)
            if len(row) == 0:
                print(f"Domain not found: {domain_name}")
                sys.exit(1)
            r = row.row(0, named=True)
            discover_incomplete_domain(r['domain'], r['feed_url'], r['est_min_id'], r['est_max_id'])

        else:
            print(f"Unknown command: {cmd}")
            print("Usage:")
            print("  python jobdetails_discovery.py complete          # Process complete domains")
            print("  python jobdetails_discovery.py incomplete [N]    # Process incomplete domains (optionally limit to N)")
            print("  python jobdetails_discovery.py domain <name>     # Process single domain")

    else:
        print("Usage:")
        print("  python jobdetails_discovery.py complete          # Process complete domains")
        print("  python jobdetails_discovery.py incomplete [N]    # Process incomplete domains (optionally limit to N)")
        print("  python jobdetails_discovery.py domain <name>     # Process single domain")
