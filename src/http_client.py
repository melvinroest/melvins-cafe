# http_client.py
"""Shared HTTP utilities for scraping Avature job sites."""

import time
import threading
import requests

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}


class RequestTracker:
    """Thread-safe request counter for tracking scraping rate."""

    def __init__(self):
        self._count = 0
        self._lock = threading.Lock()
        self._start_time = None

    def log_request(self):
        """Increment request counter."""
        with self._lock:
            if self._start_time is None:
                self._start_time = time.time()
            self._count += 1

    def get_stats(self):
        """Get current request rate stats. Returns (count, rate_per_second)."""
        with self._lock:
            if self._start_time is None:
                return 0, 0.0
            elapsed = time.time() - self._start_time
            rate = self._count / elapsed if elapsed > 0 else 0
            return self._count, rate

    def get_count(self):
        """Get current request count."""
        with self._lock:
            return self._count

    def reset(self):
        """Reset request counter."""
        with self._lock:
            self._count = 0
            self._start_time = None


class TrackedSession:
    """
    A requests.Session that auto-logs to a RequestTracker.

    Combines session management (cookies, headers) with request tracking.
    Multiple TrackedSessions can share one RequestTracker for aggregate stats.
    """

    def __init__(self, tracker: RequestTracker, domain: str = None):
        """
        Create a tracked session.

        Args:
            tracker: RequestTracker to log requests to
            domain: If provided, warms up session by hitting /careers for cookies
        """
        self.tracker = tracker
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        if domain:
            self._warm_up(domain)

    def _warm_up(self, domain: str):
        """Hit /careers to get session cookies (some Avature domains require this)."""
        try:
            self.session.get(f"https://{domain}/careers", timeout=10)
        except Exception:
            pass  # Continue anyway, some domains don't need cookies

    def get(self, url, track=True, **kwargs):
        """
        Make a GET request, automatically tracking it.

        Args:
            url: URL to fetch
            track: If True (default), log this request to the tracker
            **kwargs: Passed to requests.Session.get()
        """
        if track:
            self.tracker.log_request()
        return self.session.get(url, **kwargs)


# Global tracker instance for convenience
request_tracker = RequestTracker()


def create_tracked_session(domain: str = None, tracker: RequestTracker = None) -> TrackedSession:
    """
    Create a TrackedSession with optional domain warm-up.

    Args:
        domain: Domain to warm up (hit /careers for cookies)
        tracker: RequestTracker to use (defaults to global request_tracker)
    """
    return TrackedSession(tracker or request_tracker, domain)
