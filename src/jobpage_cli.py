import argparse
import logging
from datetime import datetime
import polars as pl
import db
from jobpage_scrape_engine import scrape_job_page
from vpn import vpn_client, run_with_vpn_rotation

logger = logging.getLogger(__name__)

MAX_PARALLEL_IPS = 20

def get_status(domain=None):
    query = """
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN fetched_at IS NOT NULL THEN 1 ELSE 0 END) as fetched,
            SUM(CASE WHEN fetched_at IS NULL THEN 1 ELSE 0 END) as remaining
        FROM avature_job_details
    """
    params = []
    if domain:
        query += " WHERE domain = ?"
        params.append(domain)
    conn = get_connection()
    row = conn.execute(query, params).fetchone()
    conn.close()
    total, fetched, remaining = row[0], row[1] or 0, row[2] or 0
    return total, fetched, remaining


def process_jobpage_row(row, coordinator, worker_id, rotator):
    """Process a single job page with VPN rotation support."""
    result = scrape_job_page(row)

    # Persist immediately
    conn = get_connection()
    if result["raw_html"]:
        conn.execute(
            """
            UPDATE avature_job_details
            SET raw_html = ?, fetched_at = ?
            WHERE domain = ? AND job_id = ?
            """,
            (result["raw_html"], datetime.now().isoformat(), result["domain"], result["job_id"]),
        )
        conn.commit()
        outcome = "success"
    else:
        outcome = "failed"
        logger.warning(f"  Failed: {result['job_url']} - {result.get('error')}")
    conn.close()

    # Mark done with coordinator
    coordinator.mark_done(worker_id)

    return {"job_url": result["job_url"], "outcome": outcome}

def find_smallest_workload_per_unique_ip(jobrefs_per_ip_df: pl.DataFrame, limit: int) -> pl.DataFrame:
    grouped = (
        jobrefs_per_ip_df
        .group_by(["ip", "domain"])
        .agg([
            pl.col("job_url").alias("job_urls"),
            pl.count().alias("remaining_work")
        ])
        .sort("remaining_work")
    )

    non_null = grouped.filter(pl.col("ip").is_not_null()).unique(subset=["ip"], keep="first")
    nulls = grouped.filter(pl.col("ip").is_null())

    return (
        pl.concat([non_null, nulls])
        .sort("remaining_work")
        .head(limit)
        .to_dicts()
    )

def get_scrape_infos(jobrefs_per_ip_df, limit):
    """Get scrape_infos for the next batch based smallest workload per unique IP."""

    scrape_infos = find_smallest_workload_per_unique_ip(jobrefs_per_ip_df, limit)
    unique_ips = len(set(r.get('ip') for r in scrape_infos if r.get('ip')))
    selection_msg = f"Selected {len(scrape_infos)} domains ({unique_ips} unique IPs, smallest-per-ip)"
    return scrape_infos, selection_msg

def scrape_jobpages_with_vpn_rotation():
    """
    Process all domains that have a job url in batches with parallel VPN rotation.
    Continues until all domains have scraped their vacancy.
    """
    batch_num = 0

    while True:
        # you want a count of vacancies per IP, companies don't matter anymore I think
        jobrefs_per_ip_df = db.jobs.refs_per_ip_df()
        requests_per_ip = (
            jobrefs_per_ip_df.group_by("ip")
            .agg(pl.col("job_id").n_unique().alias("job_count"))
            .sort("job_count", descending=True)
        )

        if len(jobrefs_per_ip_df) == 0:
            logger.info("\nAll job pages fetched!")
            break

        batch_num += 1
        logger.info(f"\n{'='*60}")
        logger.info(f"Batch {batch_num}: {len(jobrefs_per_ip_df)} job pages (VPN rotation)")
        logger.info(f"{'='*60}")

        scrape_infos, selection_msg = get_scrape_infos(jobrefs_per_ip_df, MAX_PARALLEL_IPS)

        results = run_with_vpn_rotation(
            rows=rows,
            process_row=process_jobpage_row,
            request_tracker=...,
            vpn_configs=vpn_configs,
            max_workers=max_workers,
            get_row_label=lambda r: r['job_url'],
        )

        succeeded = sum(1 for r in results if r and r.get('outcome') == 'success')
        failed = len(results) - succeeded
        logger.info(f"\nBatch {batch_num} done: {succeeded} succeeded, {failed} failed")

    logger.info("\nDone!")

def build_parser():
    parser = argparse.ArgumentParser(description="Fetch job page HTML for discovered jobs")
    subparsers = parser.add_subparsers(dest="cmd", required=False)

    subparsers.add_parser("status", help="Show fetch status")

    return parser


def main():
    args = build_parser().parse_args()

    if args.cmd == "status":
        total, fetched, remaining = get_status(domain=args.domain)
        logger.info("Job Page Status:")
        logger.info(f"  Total:     {total}")
        logger.info(f"  Fetched:   {fetched}")
        logger.info(f"  Remaining: {remaining}")
        return

    # Default: run with VPN rotation
    scrape_jobpages_with_vpn_rotation()


if __name__ == "__main__":
    main()
