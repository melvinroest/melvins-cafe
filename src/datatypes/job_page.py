from typing import TypedDict, NotRequired


class JobPageRef(TypedDict):
    """A discovered job page reference (from feeds)."""

    domain: str
    job_id: int
    job_url: str
    title: str | None
    xml_feed_description: str | None
    pub_date: NotRequired[str]


class JobPage(JobPageRef, total=False):
    """A fetched job page with HTML content."""

    raw_html: str
