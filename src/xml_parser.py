from __future__ import annotations

import xmltodict
import re

from datatypes import JobPageRef, RSSMetadata, RSSData, JobDetailUrl, JobId


def parse_xml_feed(xml_str: str) -> RSSData:
    try:
        # Some inputs include leading whitespace before the XML declaration.
        data = xmltodict.parse(xml_str.lstrip())
        channel = data["rss"]["channel"]
        items = channel.get("item", [])
        # xmltodict returns a dict when there is only one <item>; normalize to list.
        if isinstance(items, dict):
            items = [items]
        return items, channel
    except Exception as e:
        return None, None


def get_job_detail_urls(items: list[JobPageRef]) -> list[JobDetailUrl]:
    urls = []
    for item in items:
        url = item.get("job_url")
        if url:
            urls.append(url)

    return urls


def get_job_id(url: str) -> JobId:
    return int(url.rstrip("/").split("/")[-1])


def get_vacancy_ids_from_xml_items(items: list[JobPageRef]) -> list[JobId]:
    """Extract vacancy IDs from parsed items"""
    ids = []
    for item in items:
        job_id = item.get("job_id")
        if job_id is not None:
            ids.append(job_id)
    return ids


def parse_job_from_item(domain, item) -> JobPageRef | None:
    job_url = item.get("guid", {}).get(
        "#text") or item.get("link") or item.get("guid")
    if not job_url:
        return
    try:
        job_id = get_job_id(job_url)
    except ValueError:
        return  # Skip if ID isn't numeric, we are only scraping numeric ideas

    return {
        "domain": domain,
        "job_id": job_id,
        "job_url": job_url,
        "title": item.get("title"),
        "xml_feed_description": item.get("description"),
        "pub_date": item.get("pubDate"),
    }


def parse_jobs_from_response(domain, text) -> list[JobPageRef]:
    """Parse job data from XML feed response."""
    result = parse_xml_feed(text)
    if not result:
        return []

    items, _ = result
    if not isinstance(items, list):
        raise TypeError(
            f"parse_xml_feed returned {
                type(items).__name__}, expected list"
        )
    job_references = []
    for item in items:
        job = parse_job_from_item(domain, item)
        if job is not None:
            job_references.append(job)
    return job_references
