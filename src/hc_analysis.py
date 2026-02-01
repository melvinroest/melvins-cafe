import marimo

__generated_with = "0.19.6"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo
    import polars as pl
    import requests
    import time
    import json
    import xmltodict
    import sqlite3
    from datetime import datetime, timedelta
    from math import log2
    import re
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import socket
    import os
    from itertools import cycle

    # My own stuff
    import xml_parser
    import importlib
    import vpn

    importlib.reload(xml_parser)
    from xml_parser import (
        parse_xml_feed,
        parse_jobs_from_response,
        get_vacancy_ids_from_xml_items,
        get_job_detail_urls,
    )
    import db

    importlib.reload(db)
    from db.client import get_connection, query_to_polars

    importlib.reload(vpn)
    from vpn import vpn_client

    WG_DIR = os.path.expanduser("~/wireguard")
    CONFIGS = [f for f in os.listdir(WG_DIR) if f.endswith(".conf")]
    return (
        ThreadPoolExecutor,
        as_completed,
        datetime,
        get_connection,
        get_vacancy_ids_from_xml_items,
        mo,
        parse_jobs_from_response,
        parse_xml_feed,
        pl,
        query_to_polars,
        requests,
        socket,
        timedelta,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
    # Scraping Methodology

    ## Architecture Of The Codebase
    I'm using this Marimo document to analyze the data. I've also created a sqlite database so that this Marimo doc and independent Python tools can relatively easily communicate with it. The reason I've chosen for a database is because you never know when you need the relational aspect of it. Saving data in `.csv` or `.parquet` files for "communication" of this sort gets messy fast.

    After playing around for many hours, and falling into a rabbit hole that led to nowhere, I decided to get more structured by following a funnel model.
    The funnel is as follows for a specific case (e.g. `/careers/SearchJobs/feed/`):
    1. Enumerate domains
    2. Check the existence of a career site with job listings on it
    3. Scrape all the `JobDetail` URLs via a linear scan through the XML feed
    4. Scrape the individual job postings
    5. See what is left from the domain enumeration and invent a new case (and perhaps a new model, if needed)

    You'll see many of these steps back as subsections in this notebook.

    ## Domain Enumeration
    Domain enumeration was done via `subdomain_enum.py` on various VPN locations. Countries included are: Canada, France, Germany, Japan, Australia and the USA. I later noticed that it didn't matter much. But it's there. Files like this and similar files are stored in the `datalake` folder (a fancy word for "random data thrown onto a pile"). There are a few files that were from an earlier time when I enumerated domains. These were enumerated from the Netherlands (`avavature_subs.txt` and `avature_subs2.txt`).

    ## Finding Career Sites
    While there are many unique URLs [1] I've focused on the main one for now. If I happen to focus on unique cases, I'll expand this section with it.

    Finding career sites has been mainly done by scanning for the standard RSS feed which is visible in `url = f"https://{domain}/careers/SearchJobs/feed/"` in `find_career_sites.py`. Why did I go this route? RSS is meant to be consumed! So there are very few protections against it.

    ## Scrape all the `JobDetail` URLs
    There are other ways to do this but I really *really* fell down the rabbit hole of trying to make it work via the XML feed. I don't know why, maybe because I didn't want to deal with JavaScript enabled sites that would, probably, be secured way better than the XML feed. Call it a "hacker's intuition" because that's really what it is. I once wrote a literature review on when intuition could be trusted versus not (long story short: if you have a lot of experience in a topic), and I do have some experience in it. I'd call my intuition therefore somewhat trustworthy. But also, trying to make it work this way was just pure fun. And since this assignment has no financial compensation to it, that counts for a lot, haha.

    I'm also learning a lot of new things from this specific part since I already need to think about how to circumvent simple rate limits. While I've scraped things before in my life, I never scraped at any sizable scale. Well... wait, when I did, I had months of time, I didn't need it all at once. Now I need it all at once, so I'm learning new things. I'm investing quite some time into getting this part right, so I can take the lessons about rate limits to scraping individual job postings.

    I'm having a lot of fun with it. This is the first time I've ever scraped at scale. The lessons are useful, especially the VPN rotation things. I held off doing that for a long time as I first didn't want to go that route but I saw it was inevitable and would make my life a lot easier.

    I later also decided to refactor my code to make it a bit more readable. I was rushing the whole time up until now. Refactoring took a long time but was worth it.

    ## Scraping The Individual Job Postings
    I did this by leveraging my code architecture from scraping all the `JobDetail` URLs. I left it at doing one request per domain per VPN rotation. So 100 domains would be 1 request to each domain at the same time before I'd rotate VPNs totalling 100 requests per rotation. I could've implemented a burst feature (e.g. 50 requests, rotate, 50 requests, rotate, all on one domain) but I felt like I ran out of time to do that for this challenge. I probably will do it in my free time because I am that curious!

    I purposefully did not do anything regarding `202` and the `challenge.js` AWS throws at you. I think it's legal but I'm not fully sure. While I'd love to run a PlayWright, Selenium or Puppeteer script to look human-like, I decided to skip that this time. Fun fact, I did have a [small talk about Selenium once](https://youtube.com/watch?si=g12m7aZtDWtMMgwJ&t=2270&v=FeFrt-kdvms&feature=youtu.be) (pun intended).

    It is important to note when I was at this stage, I did not use the notebook at all anymore. You can also read that at the end of this notebook. The notebook was simply for exploration purposes. And initially, it was also used for scraping purposes as I like interactive coding in the beginning to start things off.

    **Footnotes**

    [1] https://mckinsey.avature.net/ is interesting and very custom for example. To find out the job board exists you could do https://mckinsey.avature.net/careers/RelatedJobs/feed/. It seems whenever there's a feed with an item, it's a vacancy, even if it isn't `JobDetail` specifically. But I haven't focused on URLs like this.
    """
    )
    return


@app.cell(hide_code=True)
def _(pl):
    files = {
        "urls": "urls.txt",
        "ca": "canada.txt",
        "fr": "france.txt",
        "de": "germany.txt",
        "jp": "japan.txt",
        "au": "australia.txt",
        "usa": "usa_ma.txt",
        "ava": "avature_subs.txt",
        "ava2": "avature_subs2.txt",
    }

    # Load and tag each source
    frames = []
    for key, filename in files.items():
        with open(f"datalake/{filename}") as f:
            lines = [line.strip() for line in f if line.strip()]
            df = pl.DataFrame({"raw": lines})

            # Extract domain from URLs for urls.txt, others are already domains
            if key == "urls":
                df = df.with_columns(
                    pl.col("raw").str.extract(
                        r"https?://([^/?]+)", 1).alias("domain")
                ).drop("raw")
            else:
                df = df.rename({"raw": "domain"})

            frames.append(df.with_columns(pl.lit(True).alias(f"in_{key}")))

    # Combine all
    all_domains = (
        pl.concat(frames, how="diagonal")
        .group_by("domain")
        .agg(*[pl.col(f"in_{key}").any().fill_null(False) for key in files.keys()])
    )

    # Count how many sources each domain appears in
    source_cols = [f"in_{key}" for key in files.keys()]
    all_domains = all_domains.with_columns(
        pl.sum_horizontal(source_cols).alias("source_count")
    )

    # Stats
    print(f"Total unique domains: {len(all_domains)}")
    print(all_domains.group_by("source_count").len().sort("source_count"))

    for key in files.keys():
        others = [f"in_{k}" for k in files.keys() if k != key]
        unique = all_domains.filter(
            pl.col(f"in_{key}") & ~pl.any_horizontal(others))
        print(f"Only in {key}: {len(unique)}")
    return (all_domains,)


@app.cell(hide_code=True)
def _(all_domains, get_connection):
    # Insert unique domains
    unique_domains = all_domains["domain"].unique().to_list()

    def insert_unique_domains(ud):
        conn = get_connection()
        conn.executemany(
            "INSERT OR IGNORE INTO domains (domain) VALUES (?)",
            [(d,) for d in unique_domains],
        )
        conn.commit()
        conn.close()
        print(f"Inserted {len(ud)} unique domains")

    # insert_unique_domains(unique_domains)
    return


@app.cell(hide_code=True)
def _(get_connection, pl):
    def get_domain_status():
        conn = get_connection()
        df = pl.read_database(
            query="SELECT * FROM domain_status", connection=conn)
        conn.close()
        return df

    ds = get_domain_status()
    return (ds,)


@app.cell(hide_code=True)
def _(ds, pl):
    # Filtering the easy ones first, I can always do the sandbox, staging and testing ones later
    ds_filtered = ds.filter(
        (pl.col("has_careers") == True)
        & (~pl.col("final_url").str.contains(r"^https?://.*sandbox.*"))
        & (~pl.col("final_url").str.contains(r"^https?://.*staging.*"))
        & (~pl.col("final_url").str.contains(r"^https?://.*testing.*"))
    )
    ds_filtered
    return (ds_filtered,)


@app.cell(hide_code=True)
def _(domain, ds_filtered, get_connection, pl, socket):
    # Are all instances hosted on the same IP or different ones? Mostly different ones
    _results = {}
    for _domain in ds_filtered["domain"]:
        try:
            ip = socket.gethostbyname(_domain)
            _results[_domain] = ip
        except socket.gaierror:
            _results[domain] = "NXDOMAIN"

    # Convert results dict to a DataFrame
    _ip_df = pl.DataFrame(
        {"domain": list(_results.keys()), "ip": list(_results.values())}
    )

    # Group by IP and count
    _ip_counts = (
        _ip_df.group_by("ip")
        .agg(pl.count().alias("count"))
        .sort("count", descending=True)
    )

    _ip_grouped = (
        _ip_df.group_by("ip")
        .agg([pl.count().alias("count"), pl.col("domain").alias("domains")])
        .sort("count", descending=True)
    )

    def save_ip_mappings(df):
        conn = get_connection()
        for row in df.iter_rows(named=True):
            conn.execute(
                """
                INSERT OR REPLACE INTO domain_ips (domain, ip)
                VALUES (?, ?)
            """,
                (row["domain"], row["ip"]),
            )
        conn.commit()
        conn.close()
        print(f"Saved {len(df)} domain IPs")

    # save_ip_mappings(_ip_df)

    _ip_grouped
    return


@app.cell(hide_code=True)
def _(datetime, ds_filtered, parse_jobs_from_response, parse_xml_feed, pl):
    # Are dates increasing?
    def parse_xml_ids(domain, xml_str):
        try:
            items, channel = parse_xml_feed(xml_str)

            # Get the feed URL from atom:link
            atom_link = channel.get("atom:link", {})
            if isinstance(atom_link, dict):
                feed_url = atom_link.get("@href")
            else:
                feed_url = None

            jobs = parse_jobs_from_response(domain, xml_str)
            if not jobs:
                return None, feed_url, None, None, None

            ids = [job["job_id"] for job in jobs]
            pub_dates = [job["pub_date"]
                         for job in jobs if job.get("pub_date")]
            has_pub_date = bool(pub_dates)
            sample_url = jobs[0]["job_url"]
            return ids, feed_url, sample_url, pub_dates, has_pub_date
        except Exception as e:
            return None, None, None, None, None

    def check_dates_increasing(pub_dates):
        if not pub_dates or len(pub_dates) < 2:
            return None
        try:
            parsed = []
            for d in pub_dates:
                if d:
                    parsed.append(datetime.strptime(
                        d, "%a, %d %b %Y %H:%M:%S %z"))
                else:
                    return None
            return all(b >= a for a, b in zip(parsed[:-1], parsed[1:]))
        except:
            return None

    # Parse all XMLs
    results = []
    for _i, (domain, xml_str) in enumerate(
        zip(ds_filtered["domain"].to_list(), ds_filtered["raw"].to_list())
    ):
        ids, feed_url, sample_url, pub_dates, has_pub_date = parse_xml_ids(
            domain, xml_str
        )

        n_items = len(ids) if ids else 0

        # Determine increasing status with explicit "insufficient_data" for 0-1 items
        if n_items <= 1:
            ids_increasing = "insufficient_data"
            dates_increasing = "insufficient_data"
        else:
            ids_increasing = all(b > a for a, b in zip(ids[:-1], ids[1:]))
            dates_increasing = check_dates_increasing(pub_dates)

        results.append(
            {
                "idx": _i,
                "n_items": n_items,
                "min_id": min(ids) if ids else None,
                "max_id": max(ids) if ids else None,
                "ids_increasing": ids_increasing,
                "has_pub_date": has_pub_date,
                "dates_increasing": dates_increasing,
                "feed_url": feed_url,
                "sample_url": sample_url,
            }
        )

    results_df = pl.DataFrame(results)

    # Filter to only those with enough data
    sufficient_data = results_df.filter(pl.col("n_items") > 1)

    print(
        f"Parsed: {results_df.filter(
            pl.col('n_items') > 0).height} / {len(ds_filtered)}"
    )
    print(f"Sufficient data (2+ items): {sufficient_data.height}")
    print(
        f"Insufficient data (0-1 items): {results_df.filter(
            pl.col('n_items') <= 1).height}"
    )
    print(
        f"IDs always increasing: {sufficient_data.filter(
            pl.col('ids_increasing') == True).height} / {sufficient_data.height}"
    )
    print(
        f"Dates always increasing: {sufficient_data.filter(pl.col('dates_increasing') == True).height} / {
            sufficient_data.filter(pl.col('dates_increasing').is_not_null()).height}"
    )
    results_df
    return (domain,)


@app.cell
def _(ds_filtered, parse_jobs_from_response):
    parse_jobs_from_response(ds_filtered["domain"][0], ds_filtered["raw"][0])
    return


@app.cell
def _(ds_filtered):
    ds_filtered["raw"][0]
    return


@app.cell
def _(ds_filtered, parse_jobs_from_response):
    parse_jobs_from_response(ds_filtered["domain"][0], ds_filtered["raw"][0])[0][
        "job_url"
    ]
    return


@app.cell(hide_code=True)
def _(
    datetime,
    get_vacancy_ids_from_xml_items,
    parse_jobs_from_response,
    requests,
    timedelta,
):
    _HEADERS = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }

    # Get the bounds of all the vacancy ids
    def get_id_range(domain, verbose=True):

        def log(msg):
            if verbose:
                print(msg)

        session = requests.Session()
        session.headers.update(_HEADERS)

        # First hit the base page to get cookies
        try:
            session.get(f"https://{domain}/careers", timeout=10)
        except:
            pass

        all_ids = set()
        all_pub_dates = []

        log(f"[{domain}] Fetching default feed...")
        url = f"https://{domain}/careers/SearchJobs/feed/"
        try:
            r = session.get(url, timeout=10)
            if r.status_code != 200:
                return {"domain": domain, "error": f"HTTP {r.status_code}"}
            jobs = parse_jobs_from_response(domain, r.text)
            if jobs:
                ids = get_vacancy_ids_from_xml_items(jobs)
                all_ids.update(ids)
                for job in jobs:
                    if job.get("pub_date"):
                        all_pub_dates.append(job["pub_date"])
                log(
                    f"  Default feed: {len(ids)} items, IDs {
                        min(ids):,} - {max(ids):,}"
                )
        except Exception as e:
            log(f"  Default feed: error - {e}")

        if not all_ids:
            return {"domain": domain, "error": "No IDs found"}

        min_id = min(all_ids)
        initial_count = len(all_ids)

        if initial_count < 20:
            log(f"  Complete: only {initial_count} items found")
            return {
                "domain": domain,
                "complete": True,
                "count": initial_count,
                "min_id": min_id,
                "estimated_max_id": max(all_ids),
                "highest_pub_date": max(all_pub_dates) if all_pub_dates else None,
            }

        log(f"  Probing recent dates...")
        for days_ago in range(10):  # Go for 10 days ago
            date = datetime.now() - timedelta(days=days_ago)
            date_str = date.strftime("%Y%m%d")
            url = f"https://{domain}/careers/SearchJobs/{date_str}/feed/"
            try:
                r = session.get(url, timeout=10)
                jobs = parse_jobs_from_response(domain, r.text)
                if jobs:
                    ids = get_vacancy_ids_from_xml_items(jobs)
                    if ids:
                        prev_max = max(all_ids)
                        all_ids.update(ids)
                        new_max = max(all_ids)
                        for job in jobs:
                            if job.get("pub_date"):
                                all_pub_dates.append(job["pub_date"])
                        marker = " ⬆" if new_max > prev_max else ""
                        log(
                            f"  {date_str}: {len(ids)} items, max {
                                max(ids):,}{marker}"
                        )
                    else:
                        log(f"  {date_str}: no items")
            except Exception as e:
                log(f"  {date_str}: error - {e}")

        highest_pub_date = None
        if all_pub_dates:
            try:
                parsed_dates = []
                for d in all_pub_dates:
                    parsed_dates.append(
                        datetime.strptime(d, "%a, %d %b %Y %H:%M:%S %z")
                    )
                highest_pub_date = max(parsed_dates).strftime("%Y-%m-%d")
            except:
                highest_pub_date = max(all_pub_dates)

        log(
            f"  Done: {len(all_ids)} unique IDs, range {
                min_id:,} - {max(all_ids):,}, highest pubDate: {highest_pub_date}"
        )

        return {
            "domain": domain,
            "complete": False,
            "min_id": min_id,
            "estimated_max_id": max(all_ids),
            "address_space": max(all_ids) - min_id,
            "unique_ids_found": len(all_ids),
            "highest_pub_date": highest_pub_date,
        }

    return (get_id_range,)


@app.cell(hide_code=True)
def _(ThreadPoolExecutor, as_completed, get_id_range, pl):
    def get_estimated_address_space(domains, batch_size=20):
        # vpn_cycle = cycle(CONFIGS)
        all_results = []

        for batch_start in range(0, len(domains), batch_size):
            batch = domains[batch_start: batch_start + batch_size]

            # Switch VPN
            # vpn_down(WG_DIR)
            # config = next(vpn_cycle)
            # vpn_up(config, WG_DIR)
            # print(f"\n[VPN: {config}] Processing batch {batch_start}-{batch_start + len(batch)}")

            # Process batch
            with ThreadPoolExecutor(max_workers=batch_size) as executor:
                futures = {executor.submit(
                    get_id_range, d, False): d for d in batch}

                for future in as_completed(futures):
                    all_results.append(future.result())

            print(f"Batch complete: {len(all_results)}/{len(domains)}")

        # vpn_down(WG_DIR)

        df = pl.DataFrame(all_results)

        # Summary
        errors = df.filter(pl.col("error").is_not_null())
        complete = df.filter(pl.col("complete") == True)
        incomplete = df.filter(
            (pl.col("complete") == False) | (pl.col("complete").is_null())
        )

        print(f"\n--- Summary ---")
        print(f"Total: {len(df)}")
        print(f"Errors: {len(errors)}")
        print(f"Complete (<20 items): {len(complete)}")
        print(
            f"Incomplete (20+ items): {
                len(incomplete.filter(pl.col('error').is_null()))}"
        )

        if len(errors) > 0:
            print(f"\nFailed domains:")
            for row in errors.iter_rows(named=True):
                print(f"  {row['domain']}: {row['error']}")

        return df

    # df_ranges = get_estimated_address_space(ds_filtered['domain'].to_list())
    return


@app.cell(hide_code=True)
def _(get_connection, pl):
    def save_avature_domains_xml_stats(df: pl.DataFrame):
        conn = get_connection()

        # Rename columns to match the table schema
        df_to_save = df.select(
            [
                pl.col("domain"),
                pl.col("complete").alias("is_complete"),
                pl.col("min_id").alias("est_min_id"),
                pl.col("estimated_max_id").alias("est_max_id"),
                pl.col("highest_pub_date"),
                pl.col("address_space"),
                pl.col("unique_ids_found").alias("density"),
            ]
        )

        # INSERT OR IGNORE prevents overwriting existing rows
        for row in df_to_save.iter_rows(named=True):
            conn.execute(
                """
                INSERT OR IGNORE INTO avature_domains_xml_stats
                (domain, is_complete, est_min_id, est_max_id, highest_pub_date, address_space, density)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    row["domain"],
                    row["is_complete"],
                    row["est_min_id"],
                    row["est_max_id"],
                    row["highest_pub_date"],
                    row["address_space"],
                    row["density"],
                ),
            )

        conn.commit()
        conn.close()

    # save_avature_domains_xml_stats(df_ranges.filter('error').is_null())
    return


@app.cell
def _(pl, query_to_polars):
    avature_domains_xml_stats = query_to_polars(
        "SELECT * FROM avature_domains_xml_stats"
    )
    avature_domains_xml_stats.filter(pl.col("is_complete") == False)
    return


@app.cell
def _(mo):
    mo.md(
        r"""
    # Scraping `JobDetails`
    I am going to scrape the actual `JobDetails` url in a separate program as I need to tweak it a lot. Marimo is a reactive model, so I don't really feel like everything going downstream yet again while I'm waiting for everything to finish.

    IT was a good way to program in an exploratory fashion so I could get a better sense of what is needed.
    """
    )
    return


if __name__ == "__main__":
    app.run()
