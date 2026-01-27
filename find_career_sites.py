import asyncio
from collections import Counter
from datetime import datetime
import httpx
from db import get_connection


# --- Classification ---

def categorize(row: dict) -> str:
    if row['error']:
        err = row['error'].lower()
        if any(x in err for x in ['timeout', 'connect', 'resolve', 'ssl', 'refused']):
            return 'dead'
        return 'error_other'
    if row['status'] and row['status'] >= 400:
        return 'dead' if row['status'] == 404 else 'maybe'
    if row['has_careers']:
        return 'confirmed'
    return 'no_match'


# --- Database ---

def save_one(row: dict):
    conn = get_connection()
    conn.execute("""
        INSERT OR REPLACE INTO domain_status 
        (domain, category, has_careers, final_url, status, error, checked_at, raw)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (row['domain'], row['category'], row['has_careers'], 
          row['final_url'], row['status'], row['error'], 
          datetime.now().isoformat(), row['raw']))
    conn.commit()
    conn.close()


def get_domains_to_check() -> list[str]:
    """Get domains that aren't confirmed yet."""
    conn = get_connection()
    cursor = conn.execute("""
        SELECT d.domain 
        FROM domains d
        LEFT JOIN domain_status ds ON d.domain = ds.domain
        WHERE ds.category IS NULL OR ds.category != 'confirmed'
    """)
    domains = [row[0] for row in cursor.fetchall()]
    conn.close()
    return domains


# --- Scraping ---

async def check_careers(client: httpx.AsyncClient, domain: str) -> dict:
    url = f"https://{domain}/careers/SearchJobs/feed/"
    try:
        resp = await client.get(url, timeout=10, follow_redirects=True)
        return {
            'domain': domain,
            'has_careers': 'JobDetail' in resp.text,
            'final_url': str(resp.url),
            'status': resp.status_code,
            'error': None,
            'raw': resp.text
        }
    except Exception as e:
        return {
            'domain': domain,
            'has_careers': None,
            'final_url': None,
            'status': None,
            'error': str(e),
            'raw': None
        }


async def check_all(domains: list[str], concurrency: int = 2, limit: int | None = None) -> list[dict]:
    if limit:
        domains = domains[:limit]
    
    semaphore = asyncio.Semaphore(concurrency)
    completed = 0
    total = len(domains)
    last_reported = 0
    start = asyncio.get_running_loop().time()
    
    async def check_one(client: httpx.AsyncClient, domain: str) -> dict:
        nonlocal completed, last_reported
        async with semaphore:
            result = await check_careers(client, domain)
            result['category'] = categorize(result)
            save_one(result)
            
            completed += 1
            pct = (completed / total) * 100
            if pct >= last_reported + 5:
                last_reported = (pct // 5) * 5
                elapsed = asyncio.get_running_loop().time() - start
                print(f"{int(last_reported)}% ({completed}/{total}) - {completed/elapsed:.1f} req/s")
            return result
    
    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(*[check_one(client, d) for d in domains])
    
    elapsed = asyncio.get_running_loop().time() - start
    print(f"\nDone in {elapsed:.1f}s ({len(domains)/elapsed:.1f} req/s avg)")
    return results


# --- Main ---

if __name__ == "__main__":
    to_check = get_domains_to_check()
    print(f"Checking {len(to_check)} domains")
    
    if not to_check:
        print("Nothing to check!")
    else:
        results = asyncio.run(check_all(to_check))
        counts = Counter(r['category'] for r in results)
        print(f"Results: {dict(counts)}")