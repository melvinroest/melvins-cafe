import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from db import get_connection

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}

def fetch_job_detail(job):
    """Fetch the raw HTML for a single job"""
    session = requests.Session()
    session.headers.update(HEADERS)
    
    try:
        session.get(f"https://{job['domain']}/careers", timeout=10)
        r = session.get(job['job_url'], timeout=10)
        if r.status_code == 200:
            job['raw_html'] = r.text
            job['fetched_at'] = datetime.now().isoformat()
        else:
            job['raw_html'] = None
            job['fetched_at'] = None
            job['error'] = f"HTTP {r.status_code}"
    except Exception as e:
        job['raw_html'] = None
        job['fetched_at'] = None
        job['error'] = str(e)
    
    return job

def scrape_jobs(jobs_df, max_workers=10):
    """Scrape raw HTML for jobs"""
    conn = get_connection()
    jobs = jobs_df.to_dicts()
    
    print(f"Scraping {len(jobs)} jobs...")
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_job_detail, job): job for job in jobs}
        
        succeeded = 0
        failed = 0
        
        for i, future in enumerate(as_completed(futures)):
            if i % 10 == 0:
                print(f"  {i}/{len(jobs)}...")
            
            job = future.result()
            if job['raw_html']:
                conn.execute("""
                    UPDATE avature_job_details 
                    SET raw_html = ?, fetched_at = ?
                    WHERE domain = ? AND job_id = ?
                """, (job['raw_html'], job['fetched_at'], job['domain'], job['job_id']))
                succeeded += 1
            else:
                failed += 1
                print(f"  Failed: {job['job_url']} - {job.get('error')}")
    
    conn.commit()
    conn.close()
    
    print(f"\nDone! Succeeded: {succeeded}, Failed: {failed}")

if __name__ == "__main__":
    import polars as pl
    
    conn = get_connection()
    unfetched_jobs = pl.read_database("""
        SELECT domain, job_id, job_url 
        FROM avature_job_details 
        WHERE fetched_at IS NULL
    """, conn)
    conn.close()
    
    scrape_jobs(unfetched_jobs)