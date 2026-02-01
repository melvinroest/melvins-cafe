from dataclasses import dataclass


@dataclass
class ScrapeSummary:
    """Summary of a scraping session."""

    requests_made: int = 0
    jobs_found: int = 0
    outcome: str = "unknown"
