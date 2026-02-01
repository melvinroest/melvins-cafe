import time
import logging

import db
from http_client import TrackedSession, RequestTracker
from vpn import VPN_ROTATION_THRESHOLD
from datatypes import ScrapeSummary
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

REQUEST_TRACKER = RequestTracker()
REQUEST_DELAY = 0.1


def _extract_domain_from_url(url: str) -> str:
    """Extract domain from a job URL for session warm-up."""
    return urlparse(url).netloc


def fetch_job_page(session, job_url, timeout=10):
    """Fetch raw HTML for a job page. Returns (html, status_code, error)."""
    logger.info(f"fetch_job_page: {job_url}")  # debug ✅
    try:
        r = session.get(job_url, timeout=timeout)
        if r.status_code == 200:
            logger.info("HTTP 200")
            return r.text, r.status_code, None
        if r.status_code == 202:
            logger.warning(
                "HTTP 202 for %s headers=%s len(body)=%s",
                job_url,
                dict(r.headers),
                len(r.text),
            )
        return None, r.status_code, f"HTTP {r.status_code}"

    except Exception as e:
        return None, None, str(e)


def _shutdown_result(ip, jobs_fetched):
    """Log shutdown and return shutdown summary."""
    logger.info(f"  {ip}: Shutdown requested, stopping...")
    return ScrapeSummary(
        jobs_found=jobs_fetched,
        outcome="shutdown",
        requests_made=REQUEST_TRACKER.get_total_count(),
    )


def scrape_ip_for_jobpages(ip, job_urls, coordinator, worker_id, rotator):
    """
    Fetch all job pages for an IP address.

    Mirrors scrape_domain_for_jobrefs but for job page HTML:
    - Loops through job URLs (instead of ID batches)
    - Handles VPN coordination (halt, wait, recreate session)
    - Handles 406 errors (mark VPN as burned)
    - Saves each page to DB immediately
    """
    if not job_urls:
        coordinator.mark_done(worker_id)
        return ScrapeSummary(jobs_found=0, outcome="completed", requests_made=0)

    # Use first URL's domain for session warm-up
    first_domain = _extract_domain_from_url(job_urls[0])
    session = TrackedSession(REQUEST_TRACKER, first_domain)

    jobs_fetched = 0
    total_urls = len(job_urls)

    logger.info(f"  {[ip]}: {[job_urls]} to fetch")

    for i, job_url in enumerate(job_urls):
        if coordinator.is_shutdown_requested():
            return _shutdown_result(ip, jobs_fetched)

        # Check if we should halt for VPN rotation
        if coordinator.should_halt(worker_id):
            logger.info(
                f"  {ip}: Hit {
                    VPN_ROTATION_THRESHOLD} requests, waiting for VPN rotation..."
            )
            coordinator.halt_and_wait(worker_id, reason="request_limit")
            session = TrackedSession(REQUEST_TRACKER, first_domain)

        # Retry loop for a single page
        # while True: # disabled the while loop for now
        if coordinator.is_shutdown_requested():
            return _shutdown_result(ip, jobs_fetched)

        html, status, error = fetch_job_page(session, job_url)
        coordinator.log_request(worker_id)

        if status == 202:
            logger.warning(
                f"{job_url}: \n\n\nHTTP 202\nmarking it in the db and moving on\n\n\n"
            )
            db.jobs.mark_status_for_url(status, job_url)
            # break

        if status == 200 or status is None:
            logger.info("scrape_ip_for_jobpages/HTTP 200")
            # break

        if status == 406:
            logger.warning(
                f"  {ip}: HTTP 406 - marking VPN {rotator.current_config} as burned..."
            )
            rotator.mark_burned()

            # logger.warning(f"  {ip}: HTTP {status}, halting for VPN rotation...")
            # coordinator.halt_and_wait(worker_id, reason=f"http_{status}")
            # session = TrackedSession(REQUEST_TRACKER, first_domain)

        # Save result
        if html:
            logger.info(f"{job_url}: db.jobs.save_job_html(job_url, html)")
            db.jobs.save_job_html(job_url, html)
            jobs_fetched += 1
        else:
            logger.warning(f"  {ip}: Failed {job_url} - {error}")

        # Progress update every 50 pages
        if (i + 1) % 50 == 0:
            logger.info(f"  {ip}: {i + 1}/{total_urls} pages fetched")

        time.sleep(REQUEST_DELAY)

    coordinator.mark_done(worker_id)
    logger.info(f"  {job_url}: Complete - {jobs_fetched} pages fetched")
    return ScrapeSummary(
        jobs_found=jobs_fetched,
        outcome="completed",
        requests_made=REQUEST_TRACKER.get_total_count(),
    )
