import argparse
import logging
from datetime import datetime
import polars as pl
import db
import jobpage_scrape_engine
from vpn import vpn_client, run_with_vpn_rotation
from logging_utils import setup_logging

logger = logging.getLogger(__name__)

MAX_PARALLEL_IPS = 1 # Default 20


# def get_scrape_infos(jobrefs_per_ip_df: pl.DataFrame, limit: int) -> pl.DataFrame:
#     """Get scrape_infos for the next batch based on smallest workload per unique IP."""
#     grouped = (
#         jobrefs_per_ip_df
#         .group_by("ip")
#         .agg([
#             pl.col("job_url").alias("job_urls"),
#             pl.len().alias("remaining_work")
#         ])
#         .sort("remaining_work")
#     )

def get_scrape_infos(jobrefs: pl.DataFrame, limit: int) -> pl.DataFrame:
    """Get scrape_infos for the next batch based on smallest workload per unique IP."""
    return jobrefs.head(limit)


def process_single_ip(scrape_info, coordinator, worker_id, rotator):
    """Process all job pages for a single IP."""
    started_at = datetime.now().isoformat()

    result = jobpage_scrape_engine.scrape_ip_for_jobpages(
        ip=scrape_info['ip'],
        job_urls=[scrape_info['job_url']],
        coordinator=coordinator,
        worker_id=worker_id,
        rotator=rotator,
    )

    logger.info("process_single_ip %s", "saving result") #debug

    db.scrape_sessions.save(
        domain=None,
        ip=scrape_info['ip'],
        vpn_config=rotator.current_config,
        started_at=started_at,
        ended_at=datetime.now().isoformat(),
        requests_made=result.requests_made,
        jobs_found=result.jobs_found,
        outcome=result.outcome,
    )

    return result


def scrape_jobpages_with_vpn_rotation():
    """
    Process all job pages in batches with parallel VPN rotation.
    Groups by IP to avoid hitting endpoints too much.
    """
    batch_num = 0

    while True:
        # jobrefs_per_ip_df = db.jobs.refs_per_ip_df()
        jobrefs = db.jobs.refs_domains_evenly_spaced()

        if len(jobrefs) == 0:
            logger.info("\nAll job pages fetched!")
            break

        batch_num += 1

        scrape_infos = get_scrape_infos(jobrefs, MAX_PARALLEL_IPS)
        total_jobs = scrape_infos.height

        logger.info(f"\n{'='*60}")
        logger.info(f"Batch {batch_num} for {total_jobs} job pages")
        logger.info(f"{'='*60}")

        run_with_vpn_rotation(
            rows=scrape_infos.to_dicts(),
            process_row=process_single_ip,
            vpn_configs=vpn_client.list_configs(),
            request_tracker=jobpage_scrape_engine.REQUEST_TRACKER,
            max_workers=MAX_PARALLEL_IPS,
            get_row_label=lambda r: r['ip']
        )

    logger.info("\nDone!")

def build_parser():
    parser = argparse.ArgumentParser(description="Fetch job page HTML for discovered jobs")
    subparsers = parser.add_subparsers(dest="cmd", required=False)

    subparsers.add_parser("status", help="Show fetch status")

    return parser


def main():
    setup_logging()
    args = build_parser().parse_args()

    if args.cmd == "status":
        stats = db.status.job_summary_stats()  # TODO: implement this
        logger.info("Job Page Status:")
        logger.info(f"  {stats}")
        return

    scrape_jobpages_with_vpn_rotation()


if __name__ == "__main__":
    main()
