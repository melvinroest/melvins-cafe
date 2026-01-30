import json
import time
import math
import sys
import random
import signal
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import threading
import polars as pl
from contextlib import contextmanager
from db import get_connection, q
from xml_parser import parse_xml_feed
from vpn import vpn_client, RotationCoordinator, VPN_ROTATION_THRESHOLD, cooldown_tracker
from logging_utils import setup_logging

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
_vpn_rotation_needed = False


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
    global _request_count, _start_time, _vpn_rotation_needed
    with _request_lock:
        _request_count = 0
        _start_time = None
        _vpn_rotation_needed = False


def get_request_count():
    """Get current request count."""
    with _request_lock:
        return _request_count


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


def log_scrape_session(domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome):
    """Log a scrape session to the database."""
    conn = get_connection()
    conn.execute("""
        INSERT INTO scrape_sessions (domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome))
    conn.commit()
    conn.close()


def get_domain_ip(domain):
    """Get the IP for a domain from domain_ips table."""
    result = q(f"SELECT ip FROM domain_ips WHERE domain = '{domain}'")
    if len(result) > 0:
        return result['ip'][0]
    return None


def fetch_default_feed(session, domain, feed_url, request_logger=None):
    """Fetch the default feed. Returns (jobs, is_complete)."""
    try:
        if request_logger:
            request_logger()
        else:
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
    margin = max(int(est_max_id * 0.01), 500)

    search_min = max(1, est_min_id - margin)
    search_max = est_max_id + margin

    return search_min, search_max


def generate_id_batches(search_min, search_max, batch_size=BATCH_SIZE):
    """Generate batches of consecutive IDs."""
    for start in range(search_min, search_max + 1, batch_size):
        end = min(start + batch_size - 1, search_max)
        yield list(range(start, end + 1))


def probe_id_batch(session, domain, id_batch, request_logger=None):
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
        if request_logger:
            request_logger()
        else:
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


def discover_domain(domain, feed_url, est_min_id=None, est_max_id=None, coordinator=None, worker_id=None, current_vpn_config=None, batch_ips=None):
    """
    Discover all jobs for a domain.

    - Fetches default feed first
    - If < 20 jobs: done (domain is complete)
    - If >= 20 jobs: batch probe the ID range (requires est_min_id/est_max_id)

    If coordinator is provided, coordinates with other workers for VPN rotation:
    - Halts after 99 requests per VPN session
    - Halts when entering backoff (rate limited)
    - Resumes after VPN rotation
    - Checks for shutdown requests (Ctrl+C)
    - Marks VPN as burned on 406 errors
    """
    conn = get_connection()
    session = create_session(domain)

    def do_log_request():
        """Log request to both global counter and coordinator if present."""
        log_request()
        if coordinator and worker_id is not None:
            return coordinator.log_request(worker_id)
        return None

    def check_halt_needed():
        """Check if we should halt for VPN rotation."""
        if coordinator and worker_id is not None:
            return coordinator.should_halt(worker_id)
        return False

    # First, try default feed to get initial jobs
    jobs, is_actually_complete = fetch_default_feed(session, domain, feed_url, request_logger=do_log_request)

    if is_actually_complete:
        # Fewer than 20 jobs, we got them all
        inserted = save_jobs(conn, jobs, feed_url)
        mark_discovery_complete(conn, domain)
        print(f"  {domain}: Actually complete! {len(jobs)} jobs ({inserted} new)")
        if coordinator and worker_id is not None:
            coordinator.mark_done(worker_id)
        conn.close()
        return {"jobs_found": len(jobs), "outcome": "completed"}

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
        # Check for shutdown request
        if coordinator and coordinator.is_shutdown_requested():
            print(f"  {domain}: Shutdown requested, stopping...")
            conn.close()
            return {"jobs_found": total_found, "outcome": "shutdown"}

        # Check if we should halt for VPN rotation before this batch
        if check_halt_needed():
            print(f"  {domain}: Hit {VPN_ROTATION_THRESHOLD} requests, waiting for VPN rotation...")
            coordinator.halt_and_wait(worker_id, reason="request_limit")
            # After rotation, recreate session (new IP means new cookies needed)
            session = create_session(domain)

        # Retry loop for this batch
        blocked_retries = 0

        while True:
            # Check for shutdown request in retry loop
            if coordinator and coordinator.is_shutdown_requested():
                print(f"  {domain}: Shutdown requested, stopping...")
                conn.close()
                return {"jobs_found": total_found, "outcome": "shutdown"}

            jobs, status = probe_id_batch(session, domain, id_batch, request_logger=do_log_request)

            if status == 200:
                break

            # On any error, if we have a coordinator, halt and wait for VPN rotation
            if coordinator and worker_id is not None:
                # Special handling for 406: mark VPN as burned
                if status == 406 and current_vpn_config and batch_ips:
                    config = current_vpn_config[0]
                    print(f"  {domain}: HTTP 406 - marking VPN {config} as burned for 10 minutes...")
                    cooldown_tracker.mark_burned(config, batch_ips)

                print(f"  {domain}: HTTP {status}, halting for VPN rotation...")
                coordinator.halt_and_wait(worker_id, reason=f"http_{status}")
                # After rotation, recreate session and retry
                session = create_session(domain)
                blocked_retries = 0  # Reset retries after VPN rotation
                continue

            # No coordinator - use old backoff logic
            if status == 429:
                print(f"  {domain}: Rate limited (429), backing off {rate_limit_backoff}s...")
                time.sleep(rate_limit_backoff)
                rate_limit_backoff = min(rate_limit_backoff * 2, max_rate_limit_backoff)

            elif status in (403, 406):
                blocked_backoffs = [301, 601, 901]  # ~5, 10, 15 minutes for 403s and 406s
                if blocked_retries >= 3:
                    current_vpn = vpn_client.get_current() or "unknown"
                    print(f"  {domain}: HTTP {status} after 3 retries. VPN config: {current_vpn}")
                    print(f"  {domain}: Stopping - needs VPN rotation")
                    conn.close()
                    return {"jobs_found": total_found, "outcome": f"blocked_{status}"}

                backoff = blocked_backoffs[blocked_retries]
                print(f"  {domain}: HTTP {status}, retry {blocked_retries + 1}/3, backing off {backoff}s (~{backoff // 60} min)...")
                time.sleep(backoff)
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

    # Mark this worker as done
    if coordinator and worker_id is not None:
        coordinator.mark_done(worker_id)

    mark_discovery_complete(conn, domain)
    conn.close()
    print(f"  {domain}: Complete - {total_found} jobs found")
    return {"jobs_found": total_found, "outcome": "completed"}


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


_FULL_POLARS_CONFIG = pl.Config(
    tbl_rows=-1,
    tbl_cols=-1,
    tbl_width_chars=200,
    fmt_str_lengths=200,
    apply_on_context_enter=True,
)


@contextmanager
def polars_full_display():
    """Ensure full DataFrame display while in context."""
    with _FULL_POLARS_CONFIG:
        yield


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


def select_incomplete_rows(domains_df, limit, strategy):
    """Select rows for the next batch based on strategy."""
    if strategy == "smallest-per-ip":
        rows = select_smallest_per_ip(domains_df, limit)
        unique_ips = len(set(r.get('ip') for r in rows if r.get('ip')))
        selection_msg = f"Selected {len(rows)} incomplete domains ({unique_ips} unique IPs, smallest-per-ip)"
    else:  # "smallest"
        rows = list(domains_df.head(limit).iter_rows(named=True))
        selection_msg = f"Selected {len(rows)} incomplete domains (smallest first, ignoring IP clustering)"
    return rows, selection_msg


def build_batch_stats_df(rows):
    """Build a Polars DataFrame with batch statistics for selected rows."""
    stats = []
    for row in rows:
        est_min_id = row['est_min_id']
        est_max_id = row['est_max_id']
        search_min, search_max = calculate_search_range(est_min_id, est_max_id)

        last_probed = row.get('last_probed_id')
        if last_probed and last_probed >= search_min:
            resume_from = last_probed + 1
            batches_skipped = math.ceil((resume_from - search_min) / BATCH_SIZE)
        else:
            resume_from = search_min
            batches_skipped = 0

        if resume_from > search_max:
            remaining_batches = 0
        else:
            remaining_batches = math.ceil((search_max - resume_from + 1) / BATCH_SIZE)

        stats.append({
            "domain": row['domain'],
            "ip": row.get('ip'),
            "est_min_id": est_min_id,
            "est_max_id": est_max_id,
            "search_min": search_min,
            "search_max": search_max,
            "last_probed_id": last_probed,
            "resume_from": resume_from,
            "batches_skipped": batches_skipped,
            "remaining_batches": remaining_batches,
        })

    return pl.DataFrame(stats) if stats else pl.DataFrame([])


def print_batch_stats(rows, title, verbose=False):
    """Print batch stats as a Polars DataFrame sorted by remaining batches."""
    stats_df = build_batch_stats_df(rows)
    if stats_df.is_empty():
        return
    stats_df = stats_df.sort("remaining_batches", descending=True)
    print(f"\n{title}")
    if verbose:
        with polars_full_display():
            print(stats_df)
    else:
        print(stats_df.select(["domain", "remaining_batches"]))


def run_parallel_with_rotation(rows, vpn_configs):
    """
    Run discovery for multiple domains in parallel with coordinated VPN rotation.

    - All domains run in parallel
    - Each domain halts after 99 requests or when rate limited
    - When ALL domains are halted, VPN is rotated
    - After rotation, all domains resume
    - VPN configs have a 5min+1s cooldown per IP

    Args:
        rows: List of domain dicts with domain, feed_url, est_min_id, est_max_id, ip
        vpn_configs: List of VPN config filenames to cycle through
    """
    if not rows:
        print("No domains to process.")
        return

    # Shuffle configs so we don't always start with the same one
    vpn_configs = list(vpn_configs)  # Make a copy
    random.shuffle(vpn_configs)

    # Collect IPs from current batch for cooldown tracking
    batch_ips = [row.get('ip') for row in rows if row.get('ip')]
    current_config = [None]  # Use list to allow mutation in closure

    def rotate_vpn():
        """Rotate to next VPN config, respecting cooldown."""
        vpn_client.down()

        # Get next available config (waits if all on cooldown)
        config = cooldown_tracker.wait_and_get(vpn_configs, batch_ips)

        # Check when this config was last used
        last_ts, seconds_ago = cooldown_tracker.get_last_used(config, batch_ips)

        vpn_client.up(config)

        # Record that this config was used for these IPs
        cooldown_tracker.record_usage(config, batch_ips)

        current_config[0] = config
        reset_request_stats()

        now_str = datetime.now().strftime("%H:%M:%S")
        if last_ts is None:
            print(f"[{now_str}] VPN rotated to: {config} (first use this session)")
        else:
            mins_ago = int(seconds_ago // 60)
            secs_ago = int(seconds_ago % 60)
            print(f"[{now_str}] VPN rotated to: {config} (last used {mins_ago}m {secs_ago}s ago)")

        # Small delay to let VPN connection stabilize
        time.sleep(2)

    def mark_bad_vpn():
        """Mark current VPN as bad."""
        if current_config[0]:
            cooldown_tracker.mark_bad(current_config[0])

    # Initial VPN connection
    rotate_vpn()

    num_workers = len(rows)
    coordinator = RotationCoordinator(num_workers, rotate_vpn, mark_bad_fn=mark_bad_vpn)

    # Set up Ctrl+C handler
    def signal_handler(_sig, _frame):
        print("\n\n[Ctrl+C detected - requesting graceful shutdown...]")
        coordinator.request_shutdown()

    old_handler = signal.signal(signal.SIGINT, signal_handler)

    print(f"Processing {num_workers} domains in parallel with VPN rotation [VPN: {current_config[0]}]")
    reset_request_stats()

    def worker(worker_id, row):
        """Worker function for each domain."""
        try:
            ip = row.get('ip')
            started_at = datetime.now().isoformat()

            result = discover_domain(
                domain=row['domain'],
                feed_url=row['feed_url'],
                est_min_id=row['est_min_id'],
                est_max_id=row['est_max_id'],
                coordinator=coordinator,
                worker_id=worker_id,
                current_vpn_config=current_config,
                batch_ips=batch_ips
            )

            ended_at = datetime.now().isoformat()
            jobs_found = result.get("jobs_found", 0) if result else 0
            outcome = result.get("outcome", "unknown") if result else "error"
            log_scrape_session(row['domain'], ip, current_config[0], started_at, ended_at, 0, jobs_found, outcome)

            return result
        except Exception as e:
            print(f"  {row['domain']}: Error - {e}")
            coordinator.mark_done(worker_id)
            return {"jobs_found": 0, "outcome": "error"}

    # Run all workers in parallel
    try:
        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_DOMAINS) as executor:
            futures = {
                executor.submit(worker, i, row): row['domain']
                for i, row in enumerate(rows)
            }
            for future in as_completed(futures):
                domain = futures[future]
                try:
                    future.result()
                except Exception as e:
                    print(f"  {domain}: Unhandled error - {e}")

        total_requests, rate = get_request_stats()
        print(f"\nStats: {total_requests:,} requests, {rate:.1f} req/s avg")
    finally:
        # Always clean up VPN and restore signal handler
        vpn_client.down()
        print("VPN disconnected.")
        signal.signal(signal.SIGINT, old_handler)


def discover_incomplete_domains(limit=BATCH_SIZE, strategy="smallest-per-ip", verbose=False):
    """
    Discover jobs for domains marked as incomplete (20+ jobs).
    Always uses parallel processing with coordinated VPN rotation.

    strategy:
        "smallest-per-ip" (default) - pick smallest per unique IP, avoids shared rate limits
        "smallest" - pick X smallest regardless of IP
    """
    domains_df = fetch_incomplete_domains_df()

    if len(domains_df) == 0:
        print("No incomplete domains to process.")
        return

    rows, selection_msg = select_incomplete_rows(domains_df, limit, strategy)
    print(selection_msg)
    print_batch_stats(rows, "Batch stats (sorted by remaining_batches)", verbose=verbose)

    vpn_configs = vpn_client.list_configs()
    run_parallel_with_rotation(rows, vpn_configs)


def discover_with_vpn_rotation():
    """
    Process all incomplete domains in batches with parallel VPN rotation.
    Continues until all domains are complete.
    """
    vpn_configs = vpn_client.list_configs()
    batch_num = 0

    while True:
        batch_num += 1
        # Get next batch of domains (smallest remaining work, one per IP)
        domains_df = fetch_incomplete_domains_df()

        if len(domains_df) == 0:
            print("\nAll domains complete!")
            break

        rows = select_smallest_per_ip(domains_df, MAX_PARALLEL_DOMAINS)
        print(f"\n{'='*60}")
        print(f"Batch {batch_num}: {len(rows)} domains")
        print(f"{'='*60}")

        run_parallel_with_rotation(rows, vpn_configs)

    print("\nDone!")


if __name__ == "__main__":
    setup_logging()

    # Check for --seq flag (sequential mode, only for complete command)
    sequential = "--seq" in sys.argv
    if sequential:
        sys.argv.remove("--seq")

    # Check for --smallest flag (ignore IP clustering)
    use_smallest = "--smallest" in sys.argv
    if use_smallest:
        sys.argv.remove("--smallest")
    strategy = "smallest" if use_smallest else "smallest-per-ip"

    # Check for --single-batch-mode flag (self-documenting, this is the default for incomplete)
    if "--single-batch-mode" in sys.argv:
        sys.argv.remove("--single-batch-mode")
    # Check for --verbose flag (show full batch stats)
    verbose = "--verbose" in sys.argv
    if verbose:
        sys.argv.remove("--verbose")

    if len(sys.argv) > 1:
        cmd = sys.argv[1]

        if cmd == "complete":
            limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
            discover_complete_domains(limit=limit, parallel=not sequential)

        elif cmd == "incomplete":
            limit = int(sys.argv[2]) if len(sys.argv) > 2 else BATCH_SIZE
            discover_incomplete_domains(limit=limit, strategy=strategy, verbose=verbose)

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

        elif cmd == "status":
            # Show how many companies are left to scrape
            stats = q("""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN jobs_discovery_completed_at IS NOT NULL THEN 1 ELSE 0 END) as completed,
                    SUM(CASE WHEN jobs_discovery_completed_at IS NULL AND last_probed_id IS NOT NULL THEN 1 ELSE 0 END) as in_progress,
                    SUM(CASE WHEN jobs_discovery_completed_at IS NULL AND last_probed_id IS NULL THEN 1 ELSE 0 END) as not_started,
                    SUM(CASE WHEN skip = 1 THEN 1 ELSE 0 END) as skipped
                FROM avature_domains_xml_stats
                WHERE canonical_domain = domain
            """)
            row = stats.row(0, named=True)
            remaining = row['in_progress'] + row['not_started'] - row['skipped']

            print(f"Domain Discovery Status:")
            print(f"  Total domains:    {row['total']}")
            print(f"  Completed:        {row['completed']}")
            print(f"  In progress:      {row['in_progress']} (partially scraped)")
            print(f"  Not started:      {row['not_started']}")
            print(f"  Skipped:          {row['skipped']}")
            print(f"  ─────────────────────")
            print(f"  Remaining:        {remaining}")

            # Show batches estimate
            remaining_df = q("""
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
            if len(remaining_df) > 0:
                total_remaining_ids = remaining_df['remaining_ids'].sum()
                est_batches = total_remaining_ids // BATCH_SIZE
                print(f"\n  Est. batches remaining: ~{est_batches:,}")
                print(f"  Est. requests remaining: ~{est_batches:,} (1 per batch)")

            # Show next batch plan (dry run)
            domains_df = fetch_incomplete_domains_df()
            if len(domains_df) > 0:
                batch_limit = MAX_PARALLEL_DOMAINS
                rows, selection_msg = select_incomplete_rows(domains_df, batch_limit, strategy)
                print(f"\nNext batch (dry run): {selection_msg}")
                print_batch_stats(rows, "Batch stats (sorted by remaining_batches)", verbose=verbose)

        else:
            print(f"Unknown command: {cmd}")
            print("Usage:")
            print("  python jobdetails_discovery.py status                 # Show remaining work")
            print("  python jobdetails_discovery.py complete [N] [--seq]   # Process complete domains (< 20 jobs)")
            print("  python jobdetails_discovery.py incomplete [N]         # Process N incomplete domains (single batch)")
            print("  python jobdetails_discovery.py domain <name>          # Process single domain (no VPN rotation)")
            print("  python jobdetails_discovery.py auto                   # Process ALL domains until done")
            print("")
            print("Options:")
            print("  --seq              Run sequentially (complete command only)")
            print("  --smallest         Pick N smallest domains regardless of IP (default: 1 per unique IP)")
            print("  --single-batch-mode  Self-documenting flag (default for incomplete)")
            print("  --verbose          Show full batch stats tables")

    else:
        print("Usage:")
        print("  python jobdetails_discovery.py status                 # Show remaining work")
        print("  python jobdetails_discovery.py complete [N] [--seq]   # Process complete domains (< 20 jobs)")
        print("  python jobdetails_discovery.py incomplete [N]         # Process N incomplete domains (single batch)")
        print("  python jobdetails_discovery.py domain <name>          # Process single domain (no VPN rotation)")
        print("  python jobdetails_discovery.py auto                   # Process ALL domains until done")
        print("")
        print("Options:")
        print("  --seq              Run sequentially (complete command only)")
        print("  --smallest         Pick N smallest domains regardless of IP (default: 1 per unique IP)")
        print("  --single-batch-mode  Self-documenting flag (default for incomplete)")
        print("  --verbose          Show full batch stats tables")
