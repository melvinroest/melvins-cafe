import xmltodict
import re
from typing import TypedDict, NotRequired

"""
An example of the XML we'd parse:

<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:wfw="http://wellformedweb.org/CommentAPI/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:sy="http://purl.org/rss/1.0/modules/syndication/" xmlns:slash="http://purl.org/rss/1.0/modules/slash/">
  <channel>
    <title>careers</title>
    <description>careers</description>
    <link>https://uclahealth.avature.net/careers</link>
    <atom:link href="https://uclahealth.avature.net/careers/SearchJobs/feed/" rel="self" type="application/rss+xml"/>
    <item>
      <title><![CDATA[Staff Physician - Venice Family Clinic - Inglewood]]></title>
      <description><![CDATA[ - 6172]]></description>
      <guid isPermaLink="true">https://uclahealth.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153</guid>
      <link>https://uclahealth.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153</link>
      <pubDate>Thu, 11 May 2023 00:00:00 +0000</pubDate>
    </item>

    ...

    <item>
      <title><![CDATA[Attending Physician- Staff Anesthesiologist, Westwood]]></title>
      <description><![CDATA[ - 26192]]></description>
      <guid isPermaLink="true">https://uclahealth.avature.net/careers/JobDetail/Attending-Physician-Staff-Anesthesiologist-Westwood/26278</guid>
      <link>https://uclahealth.avature.net/careers/JobDetail/Attending-Physician-Staff-Anesthesiologist-Westwood/26278</link>
      <pubDate>Tue, 25 Jul 2023 00:00:00 +0000</pubDate>
    </item>
    <lastBuildDate>Mon, 23 Sep 2024 00:00:00 +0000</lastBuildDate>
  </channel>
</rss>
"""

# I added type hints here becaue I just could not read the code clearly without it
# RSS Feed Item structure                                               
class JobReference(TypedDict):                                           
    """A single job posting from the RSS feed"""                        
    title: str                                                          
    description: str                                                    
    guid: str | dict  # Can be string or dict with '#text' key
    link: str                                                           
    pubDate: NotRequired[str]  # Not always present

class RSSMetadata(TypedDict, total=False):                               
    """RSS metadata"""                                          
    title: str                                                          
    description: str                                                    
    link: str                                                           
    item: list[JobReference] | JobReference  # Single item or list        
    lastBuildDate: str 

type RSSData = tuple[list[JobReference] | JobReference, RSSMetadata] | tuple[None, None]
type JobDetailUrl = str
type JobId = int

def parse_xml_feed(xml_str: str) -> RSSData:
    try:
        data = xmltodict.parse(xml_str)
        channel = data['rss']['channel']
        items = channel.get('item', [])
        return items, channel
    except Exception as e:
        return None, None

def get_job_detail_urls(items: list[JobReference]) -> list[JobDetailUrl]:
    urls = []
    for item in items:
        guid = item.get('guid', {})
        url = guid.get('#text') if isinstance(guid, dict) else guid
        urls.append(url)
    
    return urls
    
        
def get_vacancy_ids_from_xml_items(items: list[JobReference]) -> list[JobId]:
    """Extract vacancy IDs from parsed items"""    
    ids = []
    for item in items:
        guid = item.get('guid', {})
        url = guid.get('#text') if isinstance(guid, dict) else guid
        if url:
            match = re.search(r'/(\d+)$', url) #match for something like /345345
            if match:
                ids.append(int(match.group(1)))
    return ids