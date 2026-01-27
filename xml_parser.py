import xmltodict
import re

def parse_xml_feed(xml_str):
    try:
        data = xmltodict.parse(xml_str)
        channel = data['rss']['channel']
        items = channel.get('item', [])
        return items, channel
    except Exception as e:
        return None, None

def get_job_detail_urls(items):
    if not items:
        return []
    
    urls = []
    for item in items:
        guid = item.get('guid', {})
        url = guid.get('#text') if isinstance(guid, dict) else guid
        urls.append(url)
    
    return urls
    
        
def get_vacancy_ids_from_xml_items(items):
    """Extract vacancy IDs from parsed items"""
    if not items:
        return []
    
    ids = []
    for item in items:
        guid = item.get('guid', {})
        url = guid.get('#text') if isinstance(guid, dict) else guid
        if url:
            match = re.search(r'/(\d+)$', url) #match for something like /345345
            if match:
                ids.append(int(match.group(1)))
    return ids