from logging_utils import setup_logging
from vpn import vpn_client, run_with_vpn_rotation
import jobpageref_scrape_engine
import db
from contextlib import contextmanager
import polars as pl
from datetime import datetime
import math
import argparse
import logging

logger = logging.getLogger(__name__)

# This program discovers job references. It does not attempt to scrape the jobs themselves.
# For that: see jobpage_scrape.py

MAX_PARALLEL_DOMAINS = 20  # Default = 20
BATCH_SIZE = jobpageref_scrape_engine.BATCH_SIZE

_FULL_POLARS_CONFIG = pl.Config(
    tbl_rows=-1,
    tbl_cols=-1,
    tbl_width_chars=200,
    fmt_str_lengths=200,
    apply_on_context_enter=True,
)

# Utilities / Auxiliary functions


@contextmanager
def polars_full_display():
    """Ensure full DataFrame display while in context."""
    with _FULL_POLARS_CONFIG:
        yield


def build_batch_stats_df(scrape_infos: pl.DataFrame):
    """Build a Polars DataFrame with batch statistics for selected rows."""
    stats = []

    # Doing this for-loop based as the polars way of doing it becomes quite unreadable
    for row in scrape_infos.iter_rows(named=True):
        est_min_id = row["est_min_id"]
        est_max_id = row["est_max_id"]
        search_min, search_max = jobpageref_scrape_engine.calculate_search_range(
            est_min_id, est_max_id
        )

        last_probed = row.get("last_probed_id")
        if last_probed and last_probed >= search_min:
            resume_from = last_probed + 1
            batches_skipped = math.ceil(
                (resume_from - search_min) / BATCH_SIZE)
        else:
            resume_from = search_min
            batches_skipped = 0

        if resume_from > search_max:
            remaining_batches = 0
        else:
            remaining_batches = math.ceil(
                (search_max - resume_from + 1) / BATCH_SIZE)

        stats.append(
            {
                "domain": row["domain"],
                "ip": row.get("ip"),
                "est_min_id": est_min_id,
                "est_max_id": est_max_id,
                "search_min": search_min,
                "search_max": search_max,
                "last_probed_id": last_probed,
                "resume_from": resume_from,
                "batches_skipped": batches_skipped,
                "remaining_batches": remaining_batches,
            }
        )

    return pl.DataFrame(stats) if stats else pl.DataFrame([])


def print_batch_stats(scrape_infos: pl.DataFrame, title, verbose=False):
    """Print batch stats as a Polars DataFrame sorted by remaining batches."""
    stats_df = build_batch_stats_df(scrape_infos)
    if stats_df.is_empty():
        return
    stats_df = stats_df.sort("remaining_batches", descending=True)
    logger.info(f"\n{title}")
    with polars_full_display():
        if verbose:
            logger.info(f"\n{stats_df}")
        else:
            logger.info(
                f"\n{stats_df.select(
                    ['domain', 'remaining_batches'])}"
            )


# Core Logic


def get_scrape_infos(domains_df: pl.DataFrame, limit: int) -> pl.DataFrame:
    """Get scrape_infos for the next batch based smallest workload per unique IP."""
    non_null = domains_df.filter(pl.col("ip").is_not_null()).unique(
        subset=["ip"], keep="first"
    )
    nulls = domains_df.filter(pl.col("ip").is_null())

    return pl.concat([non_null, nulls]).sort("remaining_work").head(limit)


def process_single_domain(scrape_info, coordinator, worker_id, rotator):
    """Process a single domain for scraping and saving."""
    started_at = datetime.now().isoformat()

    result = jobpageref_scrape_engine.scrape_domain_for_jobrefs(
        domain=scrape_info["domain"],
        feed_url=scrape_info["feed_url"],
        est_min_id=scrape_info["est_min_id"],
        est_max_id=scrape_info["est_max_id"],
        coordinator=coordinator,
        worker_id=worker_id,
        rotator=rotator,
    )

    db.scrape_sessions.save(
        domain=scrape_info["domain"],
        ip=scrape_info.get("ip"),
        vpn_config=rotator.current_config,
        started_at=started_at,
        ended_at=datetime.now().isoformat(),
        requests_made=result.requests_made,
        jobs_found=result.jobs_found,
        outcome=result.outcome,
    )

    return result


def scrape_jobrefs_with_vpn_rotation():
    """
    1. Process all domains in batches with parallel VPN rotation.
    2. Then saves.
    It does this until it is done.
    """
    batch_num = 0

    while True:
        domains_df = db.domains.fetch_for_remaining_work_df()

        if len(domains_df) == 0:
            logger.info("\nAll domains complete!")
            break

        batch_num += 1

        scrape_infos = get_scrape_infos(domains_df, MAX_PARALLEL_DOMAINS)
        # scrape_infos: List of domain dicts with domain, feed_url, est_min_id, est_max_id, ip
        num_domains = scrape_infos.height
        unique_ips = scrape_infos["ip"].drop_nulls().n_unique()

        logger.info(
            f"\n{'='*60}\nBatch {batch_num}: {num_domains} domains\n{'='*60}")
        logger.info(
            f"Selected {num_domains} domains ({
                unique_ips} unique IPs, smallest-per-ip)"
        )
        print_batch_stats(
            scrape_infos, "Batch stats (sorted by remaining_batches)", verbose=False
        )

        run_with_vpn_rotation(
            rows=scrape_infos.to_dicts(),
            process_row=process_single_domain,
            vpn_configs=vpn_client.list_configs(),
            request_tracker=jobpageref_scrape_engine.REQUEST_TRACKER,
            max_workers=MAX_PARALLEL_DOMAINS,
            get_row_label=lambda scrape_info: scrape_info["domain"],
        )

    logger.info("\nDone!")


# CLI related functions


def build_parser():
    parser = argparse.ArgumentParser(
        description="Discover Avature job details via XML feeds"
    )
    subparsers = parser.add_subparsers(dest="cmd", required=False)

    parser_status = subparsers.add_parser(
        "status", help="Show remaining work and next batch plan"
    )
    parser_status.add_argument(
        "--verbose", action="store_true", help="Show full batch stats tables"
    )

    return parser


def main(argv=None):
    setup_logging()
    args = build_parser().parse_args(argv)

    if args.cmd == "status":
        # Show how many companies are left to scrape
        stats = db.status.jobref_summary_stats()
        if len(stats) == 0:
            logger.error(
                "There are no job references or no summary statistics available about them"
            )
            return

        row = stats.row(0, named=True)
        remaining = row["in_progress"] + row["not_started"] - row["skipped"]

        logger.info("Domain Discovery Status:")
        logger.info(f"  Total domains:    {row['total']}")
        logger.info(f"  Completed:        {row['completed']}")
        logger.info(
            f"  In progress:      {
                row['in_progress']} (partially scraped)"
        )
        logger.info(f"  Not started:      {row['not_started']}")
        logger.info(f"  Skipped:          {row['skipped']}")
        logger.info("  ---------------------")
        logger.info(f"  Remaining:        {remaining}")

        # Show batches estimate
        remaining_df = db.status.jobref_remaining_ids_per_domain()
        if len(remaining_df) > 0:
            total_remaining_ids = remaining_df["remaining_ids"].sum()
            est_batches = total_remaining_ids // BATCH_SIZE
            logger.info(f"\n  Est. batches remaining: ~{est_batches:,}")
            logger.info(
                f"  Est. requests remaining: ~{
                    est_batches:,} (1 per batch)"
            )

        # Show next batch plan (dry run)
        domains_df = db.domains.fetch_for_remaining_work_df()
        if len(domains_df) > 0:
            batch_limit = MAX_PARALLEL_DOMAINS
            scrape_infos, selection_msg = get_scrape_infos(
                domains_df, batch_limit)
            logger.info(f"\nNext batch (dry run): {selection_msg}")
            print_batch_stats(
                scrape_infos,
                "Batch stats (sorted by remaining_batches)",
                verbose=args.verbose,
            )

        return

    # The default
    scrape_jobrefs_with_vpn_rotation()


if __name__ == "__main__":
    main()
