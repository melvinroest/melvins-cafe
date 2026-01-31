from http_client import create_tracked_session


def create_job_page_session(domain):
    """Create a tracked session and warm cookies for a domain."""
    return create_tracked_session(domain)


def fetch_job_page(session, job_url, timeout=10):
    """Fetch raw HTML for a job page. Returns (html, status_code, error)."""
    try:
        r = session.get(job_url, timeout=timeout)
        if r.status_code != 200:
            return None, r.status_code, f"HTTP {r.status_code}"
        return r.text, r.status_code, None
    except Exception as e:
        return None, None, str(e)


def scrape_job_page(job, session=None, timeout=10):
    """
    Fetch a job page and return a result dict.

    Note: this does not persist anything. Callers should update the DB
    immediately (streaming persistence) and set fetched_at on write.
    """
    session = session or create_job_page_session(job["domain"])
    raw_html, status_code, error = fetch_job_page(session, job["job_url"], timeout=timeout)

    return {
        "domain": job["domain"],
        "job_id": job["job_id"],
        "job_url": job["job_url"],
        "raw_html": raw_html,
        "status_code": status_code,
        "error": error,
    }
