from typing import TypedDict


class RSSMetadata(TypedDict, total=False):
    """RSS feed metadata from channel element."""

    title: str
    description: str
    link: str
    item: list[dict] | dict  # Single item or list
    lastBuildDate: str


type RSSData = tuple[list[dict], RSSMetadata] | tuple[None, None]
type JobDetailUrl = str
type JobId = int
