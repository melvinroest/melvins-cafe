import json
import time
import math
from datetime import datetime
from itertools import cycle
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import threading
from db import get_connection, q
from xml_parser import parse_xml_feed
from vpn import vpn

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}

BATCH_SIZE = 20
REQUEST_DELAY = 0.1  # seconds between requests
MAX_PARALLEL_DOMAINS = 20  # number of domains to process in parallel

# Request rate tracking
_request_count = 0
_request_lock = threading.Lock()
_start_time = None


def log_request():
    """Increment request counter."""
    global _request_count, _start_time
    with _request_lock:
        if _start_time is None:
            _start_time = time.time()
        _request_count += 1


def get_request_stats():
    """Get current request rate stats."""
    with _request_lock:
        if _start_time is None:
            return 0, 0.0
        elapsed = time.time() - _start_time
        rate = _request_count / elapsed if elapsed > 0 else 0
        return _request_count, rate


def reset_request_stats():
    """Reset request counter."""
    global _request_count, _start_time
    with _request_lock:
        _request_count = 0
        _start_time = None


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
        # Prefer guid['#text'] (permalink) over link
        job_url = item.get('guid', {}).get('#text') or item.get('link') or item.get('guid')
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
            'xml_feed_description': item.get('description'),
            'pub_date': item.get('pubDate')
        })

    return jobs


def save_jobs(conn, jobs, source_url):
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


def fetch_default_feed(session, domain, feed_url):
    """Fetch the default feed. Returns (jobs, is_complete)."""
    try:
        log_request()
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
    """
    Probe a batch of IDs using boolean OR syntax.

    Uses Lucene-style query: "123" OR "124" OR "125"
    - Quoted IDs for exact matching
    - OR operator (case-insensitive) for boolean union
    - Returns (jobs, status_code) tuple
    """
    # Build "ID" OR "ID" OR "ID" query string
    id_string = '" OR "'.join(str(id) for id in id_batch)
    url = f'https://{domain}/careers/SearchJobs/"{id_string}"/feed/'

    try:
        log_request()
        r = session.get(url, timeout=10)
        if r.status_code != 200:
            return [], r.status_code

        jobs = parse_jobs_from_response(domain, r.text)
        # Filter to only jobs whose ID was in our batch (avoid false positives)
        batch_set = set(id_batch)
        return [j for j in jobs if j['job_id'] in batch_set], 200

    except Exception as e:
        return [], f"error:{e}"


def discover_domain(domain, feed_url, est_min_id=None, est_max_id=None):
    """
    Discover all jobs for a domain.

    - Fetches default feed first
    - If < 20 jobs: done (domain is complete)
    - If >= 20 jobs: batch probe the ID range (requires est_min_id/est_max_id)
    """
    conn = get_connection()
    session = create_session(domain)

    # First, try default feed to get initial jobs
    jobs, is_actually_complete = fetch_default_feed(session, domain, feed_url)

    if is_actually_complete:
        # Fewer than 20 jobs, we got them all
        inserted = save_jobs(conn, jobs, feed_url)
        mark_discovery_complete(conn, domain)
        print(f"  {domain}: Actually complete! {len(jobs)} jobs ({inserted} new)")
        conn.close()
        return len(jobs)

    # Save initial batch from default feed
    total_found = len(jobs)
    save_jobs(conn, jobs, feed_url)

    # Update is_complete flag if domain was wrongly marked as complete
    conn.execute("""
        UPDATE avature_domains_xml_stats SET is_complete = 0 WHERE domain = ? AND is_complete = 1
    """, (domain,))
    conn.commit()

    # Calculate search range and probe
    search_min, search_max = calculate_search_range(est_min_id, est_max_id)

    # Check for resume point
    last_probed = get_last_probed_id(conn, domain)
    if last_probed and last_probed >= search_min:
        resume_from = last_probed + 1
        batches_skipped = math.ceil((resume_from - search_min) / BATCH_SIZE)
        print(f"  {domain}: est_min={est_min_id:,}, est_max={est_max_id:,} -> search {search_min:,} to {search_max:,}")
        print(f"  {domain}: Resuming from ID {resume_from:,} (skipping {batches_skipped:,} batches)")
    else:
        resume_from = search_min
        batches_skipped = 0
        print(f"  {domain}: est_min={est_min_id:,}, est_max={est_max_id:,} -> search {search_min:,} to {search_max:,}")

    total_ids = search_max - search_min + 1
    total_batches = math.ceil(total_ids / BATCH_SIZE)
    remaining_batches = math.ceil((search_max - resume_from + 1) / BATCH_SIZE)

    print(f"  {domain}: {remaining_batches:,} batches to go")

    batches_done = batches_skipped
    rate_limit_backoff = 1  # Start at 1s for 429s
    max_rate_limit_backoff = 600  # 10 minutes max

    for id_batch in generate_id_batches(resume_from, search_max):
        # Retry loop for this batch
        blocked_retries = 0
        blocked_backoff = 120  # Start at 2 minutes for 403s and 406s

        while True:
            jobs, status = probe_id_batch(session, domain, id_batch)

            if status == 200:
                rate_limit_backoff = 1  # Reset on success
                break

            if status == 429:
                print(f"  {domain}: Rate limited (429), backing off {rate_limit_backoff}s...")
                time.sleep(rate_limit_backoff)
                rate_limit_backoff = min(rate_limit_backoff * 2, max_rate_limit_backoff)

            elif status in (403, 406):
                if blocked_retries > 3:
                    current_vpn = vpn.get_current() or "unknown"
                    print(f"  {domain}: HTTP {status} after 3 retries. VPN config: {current_vpn}")
                    print(f"  {domain}: Stopping - needs VPN rotation")
                    conn.close()
                    return total_found

                print(f"  {domain}: HTTP {status}, retry {blocked_retries + 1}/3, backing off {blocked_backoff}s...")
                time.sleep(blocked_backoff)
                blocked_backoff *= 2
                blocked_retries += 1

            else:
                # Other errors: use rate limit backoff
                print(f"  {domain}: HTTP {status}, backing off {rate_limit_backoff}s...")
                time.sleep(rate_limit_backoff)
                rate_limit_backoff = min(rate_limit_backoff * 2, max_rate_limit_backoff)

        if jobs:
            # Build the URL that was used for this batch
            id_string = '" OR "'.join(str(id) for id in id_batch)
            batch_url = f'https://{domain}/careers/SearchJobs/"{id_string}"/feed/'
            inserted = save_jobs(conn, jobs, batch_url)
            total_found += inserted

        # Only update progress after successful probe
        update_last_probed_id(conn, domain, id_batch[-1])
        batches_done += 1

        # Progress update every 100 batches
        if batches_done % 100 == 0:
            pct = (batches_done / total_batches) * 100
            _, rate = get_request_stats()
            print(f"    {batches_done}/{total_batches} batches ({pct:.1f}%) - {total_found} jobs found - {rate:.1f} req/s")

        time.sleep(REQUEST_DELAY)

    mark_discovery_complete(conn, domain)
    conn.close()
    print(f"  {domain}: Complete - {total_found} jobs found")
    return total_found


def discover_complete_domains(limit=None, parallel=True):
    """Discover jobs for domains marked as complete (< 20 jobs)."""
    domains_df = q("""
        SELECT domain, feed_url, est_min_id, est_max_id
        FROM avature_domains_xml_stats
        WHERE is_complete = 1
          AND skip = 0
          AND canonical_domain = domain
          AND jobs_discovery_completed_at IS NULL
    """)

    if len(domains_df) == 0:
        print("No complete domains to process.")
        return

    if limit:
        domains_df = domains_df.head(limit)

    rows = list(domains_df.iter_rows(named=True))
    print(f"Processing {len(rows)} complete domains...")

    reset_request_stats()

    if parallel and len(rows) > 1:
        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_DOMAINS) as executor:
            futures = {
                executor.submit(
                    discover_domain,
                    row['domain'], row['feed_url'], row['est_min_id'], row['est_max_id']
                ): row['domain']
                for row in rows
            }
            for future in as_completed(futures):
                domain = futures[future]
                try:
                    future.result()
                except Exception as e:
                    print(f"  {domain}: Error - {e}")
    else:
        for row in rows:
            discover_domain(
                domain=row['domain'],
                feed_url=row['feed_url'],
                est_min_id=row['est_min_id'],
                est_max_id=row['est_max_id']
            )
            print()

    total_requests, rate = get_request_stats()
    print(f"\nStats: {total_requests:,} requests, {rate:.1f} req/s avg")


def select_smallest_per_ip(domains_df, limit):
    """Select up to `limit` domains, picking the smallest per unique IP."""
    seen_ips = set()
    selected = []

    for row in domains_df.iter_rows(named=True):
        ip = row.get('ip')
        # If no IP info, treat as unique (allow it)
        if ip is None or ip not in seen_ips:
            selected.append(row)
            if ip:
                seen_ips.add(ip)
            if len(selected) >= limit:
                break

    return selected


def discover_incomplete_domains(limit=BATCH_SIZE, parallel=True, strategy="smallest-per-ip"):
    """
    Discover jobs for domains marked as incomplete (20+ jobs).

    strategy:
        "smallest-per-ip" (default) - pick smallest per unique IP, avoids shared rate limits
        "smallest" - pick X smallest regardless of IP
    """
    domains_df = q("""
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

    if len(domains_df) == 0:
        print("No incomplete domains to process.")
        return

    current_vpn = vpn.get_current() or "none"

    if strategy == "smallest-per-ip":
        rows = select_smallest_per_ip(domains_df, limit)
        unique_ips = len(set(r.get('ip') for r in rows if r.get('ip')))
        print(f"Processing {len(rows)} incomplete domains ({unique_ips} unique IPs, smallest-per-ip) [VPN: {current_vpn}]")
    else:  # "smallest"
        rows = list(domains_df.head(limit).iter_rows(named=True))
        print(f"Processing {len(rows)} incomplete domains (smallest first, ignoring IP clustering) [VPN: {current_vpn}]")

    reset_request_stats()

    if parallel and len(rows) > 1:
        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_DOMAINS) as executor:
            futures = {
                executor.submit(
                    discover_domain,
                    row['domain'], row['feed_url'], row['est_min_id'], row['est_max_id']
                ): row['domain']
                for row in rows
            }
            for future in as_completed(futures):
                domain = futures[future]
                try:
                    future.result()
                except Exception as e:
                    print(f"  {domain}: Error - {e}")
    else:
        for row in rows:
            discover_domain(
                domain=row['domain'],
                feed_url=row['feed_url'],
                est_min_id=row['est_min_id'],
                est_max_id=row['est_max_id']
            )
            print()

    total_requests, rate = get_request_stats()
    print(f"\nStats: {total_requests:,} requests, {rate:.1f} req/s avg")


def discover_with_vpn_rotation():
    """Process all incomplete domains, rotating VPN between batches."""
    configs = vpn.list_configs()
    config_cycle = cycle(configs)
    batch_num = 0

    while True:
        # Rotate VPN
        vpn.down()
        config = next(config_cycle)
        vpn.up(config)
        batch_num += 1
        print(f"\n{'='*60}")
        print(f"[Batch {batch_num}] VPN: {config}")
        print(f"{'='*60}")

        # Check if any domains remain
        remaining = q("""
            SELECT COUNT(*) as cnt FROM avature_domains_xml_stats
            WHERE is_complete = 0 AND skip = 0 AND canonical_domain = domain
            AND jobs_discovery_completed_at IS NULL
        """)
        remaining_count = remaining['cnt'][0]
        if remaining_count == 0:
            print("All domains complete!")
            vpn.down()
            break

        print(f"{remaining_count} domains remaining")

        # Process one batch (BATCH_SIZE domains)
        discover_incomplete_domains()

    vpn.down()
    print("\nDone! VPN disconnected.")


if __name__ == "__main__":
    import sys

    # Check for --seq flag (sequential mode, no parallelism)
    sequential = "--seq" in sys.argv
    if sequential:
        sys.argv.remove("--seq")

    # Check for --smallest flag (ignore IP clustering)
    use_smallest = "--smallest" in sys.argv
    if use_smallest:
        sys.argv.remove("--smallest")
    strategy = "smallest" if use_smallest else "smallest-per-ip"

    if len(sys.argv) > 1:
        cmd = sys.argv[1]

        if cmd == "complete":
            limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
            discover_complete_domains(limit=limit, parallel=not sequential)

        elif cmd == "incomplete":
            if len(sys.argv) > 2:
                discover_incomplete_domains(limit=int(sys.argv[2]), parallel=not sequential, strategy=strategy)
            else:
                discover_incomplete_domains(parallel=not sequential, strategy=strategy)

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
            discover_domain(r['domain'], r['feed_url'], r['est_min_id'], r['est_max_id'])

        elif cmd == "auto":
            discover_with_vpn_rotation()

        else:
            print(f"Unknown command: {cmd}")
            print("Usage:")
            print("  python jobdetails_discovery.py complete [N] [--seq]          # Process complete domains (< 20 jobs)")
            print("  python jobdetails_discovery.py incomplete [N] [--seq|--smallest]  # Process incomplete domains")
            print("  python jobdetails_discovery.py domain <name>                 # Process single domain")
            print("  python jobdetails_discovery.py auto                          # Auto-rotate VPN between batches")
            print("")
            print("Options:")
            print("  --seq       Run sequentially (no parallel processing)")
            print("  --smallest  Pick N smallest domains regardless of IP (default: 1 per unique IP)")

    else:
        print("Usage:")
        print("  python jobdetails_discovery.py complete [N] [--seq]          # Process complete domains (< 20 jobs)")
        print("  python jobdetails_discovery.py incomplete [N] [--seq|--smallest]  # Process incomplete domains")
        print("  python jobdetails_discovery.py domain <name>                 # Process single domain")
        print("  python jobdetails_discovery.py auto                          # Auto-rotate VPN between batches")
        print("")
        print("Options:")
        print("  --seq       Run sequentially (no parallel processing)")
        print("  --smallest  Pick N smallest domains regardless of IP (default: 1 per unique IP)")
