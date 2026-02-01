import logging
import os
import random
import signal
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .vpn import vpn_client
from .vpn_rotator import VPNRotator
from .rotation_coordinator import VPNRotationCoordinator
from http_client import RequestTracker

logger = logging.getLogger(__name__)


def run_with_vpn_rotation(
    rows,
    process_row,
    vpn_configs,
    request_tracker: RequestTracker,
    max_workers=20,
    get_row_label=None,
):
    """
    Run parallel workers with coordinated VPN rotation.

    Generic runner that handles:
    - VPN rotation setup and teardown
    - ThreadPoolExecutor management
    - Ctrl+C signal handling
    - Worker coordination

    Args:
        rows: List of items to process
        process_row: Function (row, coordinator, worker_id, rotator) -> result
        vpn_configs: List of VPN config filenames to cycle through
        max_workers: Maximum parallel workers (default 20)
        get_row_label: Optional function (row) -> str for logging. Defaults to str(row).

    Returns:
        List of results from process_row calls
    """
    if not rows:
        logger.info("No items to process.")
        return []

    if get_row_label is None:
        get_row_label = str

    # Shuffle configs so we don't always start with the same one
    vpn_configs = list(vpn_configs)
    random.shuffle(vpn_configs)

    # Collect IPs from current batch for cooldown tracking
    batch_ips = [row.get("ip")
                 for row in rows if hasattr(row, "get") and row.get("ip")]

    # Create rotator to handle VPN rotation logic
    rotator = VPNRotator(batch_ips, vpn_configs, request_tracker)

    # Initial VPN connection
    rotator.rotate()

    num_workers = len(rows)
    coordinator = VPNRotationCoordinator(
        num_workers, rotator.rotate, mark_bad_fn=rotator.mark_bad
    )

    # Set up Ctrl+C handler with force-quit on 3 presses within 10 seconds
    ctrl_c_times = []

    def signal_handler(_sig, _frame):
        now = time.time()
        ctrl_c_times.append(now)

        # Keep only presses within last 10 seconds
        recent = [t for t in ctrl_c_times if now - t < 10]
        ctrl_c_times.clear()
        ctrl_c_times.extend(recent)

        if len(ctrl_c_times) >= 3:
            logger.info(
                "\n\n[3x Ctrl+C detected - forcing immediate shutdown...]")
            vpn_client.down()
            os.kill(os.getpid(), signal.SIGKILL)
        else:
            logger.info(
                f"\n\n[Ctrl+C detected ({len(ctrl_c_times)
                                         }/3) - requesting graceful shutdown...]"
            )
            coordinator.request_shutdown()

    old_handler = signal.signal(signal.SIGINT, signal_handler)

    logger.info(
        f"Processing {num_workers} items in parallel with VPN rotation [VPN: {
            rotator.current_config}]"
    )

    def worker(worker_id, row):
        """Worker wrapper that handles exceptions."""
        try:
            return process_row(row, coordinator, worker_id, rotator)
        except Exception as e:
            label = get_row_label(row)
            logger.info(f"  {label}: Error - {e}")
            coordinator.mark_done(worker_id)
            return None

    # Run all workers in parallel
    results = []
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(worker, i, row): row for i, row in enumerate(rows)
            }
            for future in as_completed(futures):
                row = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    label = get_row_label(row)
                    logger.info(f"  {label}: Unhandled error - {e}")

        total_requests, rate = request_tracker.get_stats()
        logger.info(
            f"\nStats: {total_requests:,} requests, {
                rate:.1f} req/s avg"
        )
    finally:
        # Always clean up VPN and restore signal handler
        vpn_client.down()
        logger.info("VPN disconnected.")
        signal.signal(signal.SIGINT, old_handler)

    return results
