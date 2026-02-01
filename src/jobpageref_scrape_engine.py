from datatypes import ScrapeSummary
from http_client import TrackedSession, RequestTracker
from vpn import VPN_ROTATION_THRESHOLD
from xml_parser import parse_jobs_from_response
import time
import math
import logging

import db

logger = logging.getLogger(__name__)

REQUEST_TRACKER = RequestTracker()
BATCH_SIZE = 20
REQUEST_DELAY = 0.1  # seconds between requests


def compute_resume_state(last_probed, search_min, search_max, batch_size=BATCH_SIZE):
    """Compute resume and batch counts for a search range."""
    if last_probed and last_probed >= search_min:
        resume_from = last_probed + 1
        batches_skipped = math.ceil((resume_from - search_min) / batch_size)
    else:
        resume_from = search_min
        batches_skipped = 0

    total_ids = search_max - search_min + 1
    total_batches = math.ceil(total_ids / batch_size)

    if resume_from > search_max:
        remaining_batches = 0
    else:
        remaining_batches = math.ceil(
            (search_max - resume_from + 1) / batch_size)

    return resume_from, batches_skipped, total_batches, remaining_batches


def print_progress(batches_done, total_batches, total_found):
    """Print periodic progress including request rate."""
    pct = (batches_done / total_batches) * 100
    _, rate = REQUEST_TRACKER.get_stats()
    logger.info(
        f"    {batches_done}/{total_batches} batches ({pct:.1f}%) - {
            total_found} jobs found - {rate:.1f} req/s"
    )


def fetch_default_feed(session, domain, feed_url):
    """Fetch the default feed. Returns (jobs, is_complete). Tracking is automatic via TrackedSession."""
    try:
        r = session.get(feed_url, timeout=10)
        if r.status_code != 200:
            logger.warning(f"  {domain}: HTTP {r.status_code}")
            return [], None

        jobs = parse_jobs_from_response(domain, r.text)
        is_complete = len(jobs) < BATCH_SIZE
        return jobs, is_complete

    except Exception as e:
        logger.error(f"  {domain}: Error - {e}")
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


def build_batch_url(domain, id_batch):
    """Build the SearchJobs feed URL for a batch of IDs."""
    id_string = '" OR "'.join(str(id) for id in id_batch)
    return f'https://{domain}/careers/SearchJobs/"{id_string}"/feed/'


def _shutdown_result(domain, total_found):
    """Log shutdown and return shutdown summary."""
    logger.info(f"  {domain}: Shutdown requested, stopping...")
    return ScrapeSummary(
        jobs_found=total_found,
        outcome="shutdown",
        requests_made=REQUEST_TRACKER.get_total_count(),
    )


def probe_id_batch(session, domain, id_batch):
    """
    Probe a batch of IDs using boolean OR syntax. Tracking is automatic via TrackedSession.

    Uses Lucene-style query: "123" OR "124" OR "125"
    - Quoted IDs for exact matching
    - OR operator (case-insensitive) for boolean union
    - Returns (jobs, status_code) tuple
    """
    url = build_batch_url(domain, id_batch)

    try:
        r = session.get(url, timeout=10)
        if r.status_code != 200:
            return [], r.status_code

        jobs = parse_jobs_from_response(domain, r.text)
        # Filter to only jobs whose ID was in our batch (avoid false positives)
        batch_set = set(id_batch)
        return [j for j in jobs if j["job_id"] in batch_set], 200

    except Exception as e:
        return [], f"error:{e}"


def save_for_small_domain(domain, feed_url, jobs, worker_id, coordinator):
    inserted = db.jobs.save_jobs(jobs, feed_url)
    db.domains.mark_discovery_complete(domain)
    logger.info(
        f"  {domain}: Actually complete! {
            len(jobs)} jobs ({inserted} new)"
    )
    coordinator.mark_done(worker_id)


def scrape_domain_for_jobrefs(
    domain, feed_url, est_min_id, est_max_id, coordinator, worker_id, rotator
):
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
    - Marks VPN as burned on 406 errors (uses rotator for current config/IPs)
    """
    session = TrackedSession(REQUEST_TRACKER, domain)

    # First, try default feed to get initial jobs
    jobs, is_actually_complete = fetch_default_feed(session, domain, feed_url)
    coordinator.log_request(worker_id)

    if is_actually_complete:
        # Fewer than 20 jobs, we got them all
        save_for_small_domain(domain, feed_url, jobs, worker_id, coordinator)
        return ScrapeSummary(jobs_found=len(jobs), outcome="completed", requests_made=1)

    # Save initial batch from default feed
    total_found = len(jobs)
    db.jobs.save_jobs(jobs, feed_url)

    # Calculate search range and probe
    search_min, search_max = calculate_search_range(est_min_id, est_max_id)

    # Check for resume point
    last_probed = db.domains.get_last_probed_id(domain)
    resume_from, batches_skipped, total_batches, remaining_batches = (
        compute_resume_state(last_probed, search_min, search_max)
    )
    logger.info(
        f"  {domain}: est_min={est_min_id:,}, est_max={
            est_max_id:,} -> search {search_min:,} to {search_max:,}"
    )
    if batches_skipped:
        logger.info(
            f"  {domain}: Resuming from ID {
                resume_from:,} (skipping {batches_skipped:,} batches)"
        )

    logger.info(f"  {domain}: {remaining_batches:,} batches to go")

    batches_done = batches_skipped

    for id_batch in generate_id_batches(resume_from, search_max):
        if coordinator.is_shutdown_requested():
            return _shutdown_result(domain, total_found)

        # Check if we should halt for VPN rotation before this batch
        if coordinator.should_halt(worker_id):
            logger.info(
                f"  {domain}: Hit {
                    VPN_ROTATION_THRESHOLD} requests, waiting for VPN rotation..."
            )
            coordinator.halt_and_wait(worker_id, reason="request_limit")
            # After rotation, recreate session (new IP means new cookies needed)
            session = TrackedSession(REQUEST_TRACKER, domain)

        # Retry loop for a single batch
        while True:
            if coordinator.is_shutdown_requested():
                return _shutdown_result(domain, total_found)

            jobs, status = probe_id_batch(session, domain, id_batch)
            coordinator.log_request(worker_id)

            if status == 200:
                break

            # On any error, if we have a coordinator, halt and wait for VPN rotation
            # Special handling for 406: mark VPN as burned
            if status == 406:
                logger.warning(
                    f"  {
                        domain}: HTTP 406 - marking VPN {rotator.current_config} as burned for 30 minutes..."
                )
                rotator.mark_burned()

            logger.warning(
                f"  {domain}: HTTP {
                    status}, halting for VPN rotation..."
            )
            coordinator.halt_and_wait(worker_id, reason=f"http_{status}")
            # After rotation, recreate session and retry because IP address change
            session = TrackedSession(REQUEST_TRACKER, domain)

        if jobs:
            batch_url = build_batch_url(domain, id_batch)
            inserted = db.jobs.save_jobs(jobs, batch_url)
            total_found += inserted

        # Only update progress after successful probe
        db.domains.update_last_probed_id(domain, id_batch[-1])
        batches_done += 1

        # Progress update every 100 batches
        if batches_done % 100 == 0:
            print_progress(batches_done, total_batches, total_found)

        time.sleep(REQUEST_DELAY)

    coordinator.mark_done(worker_id)

    db.domains.mark_discovery_complete(domain)
    logger.info(f"  {domain}: Complete - {total_found} jobs found")
    return ScrapeSummary(
        jobs_found=total_found,
        outcome="completed",
        requests_made=REQUEST_TRACKER.get_total_count(),
    )
