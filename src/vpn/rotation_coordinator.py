import threading
import logging

logger = logging.getLogger(__name__)

VPN_ROTATION_THRESHOLD = 99


class VPNRotationCoordinator:
    """
    Coordinates VPN rotation across parallel domain workers.

    Each worker tracks its own requests. When a worker hits 99 requests OR enters
    backoff (rate limited), it signals halt. Once ALL active workers are halted,
    VPN is rotated and all workers resume.
    """

    def __init__(self, num_workers, rotate_fn, mark_bad_fn=None):
        self.num_workers = num_workers
        self.rotate_fn = rotate_fn  # Callback to rotate VPN
        self.mark_bad_fn = mark_bad_fn  # Callback to mark VPN as bad
        self.lock = threading.Lock()
        self.condition = threading.Condition(self.lock)
        self.halted_workers = set()
        self.done_workers = set()
        self.generation = 0  # Increments on each VPN rotation
        self.worker_requests = {}  # worker_id -> request count this generation
        self.shutdown_requested = False  # Set to True on Ctrl+C

    def log_request(self, worker_id):
        """Log a request for a worker. Returns current count."""
        with self.lock:
            self.worker_requests[worker_id] = self.worker_requests.get(
                worker_id, 0) + 1
            return self.worker_requests[worker_id]

    def get_request_count(self, worker_id):
        """Get current request count for a worker."""
        with self.lock:
            return self.worker_requests.get(worker_id, 0)

    def should_halt(self, worker_id):
        """Check if worker has hit the request threshold."""
        with self.lock:
            return self.worker_requests.get(worker_id, 0) > VPN_ROTATION_THRESHOLD

    def request_shutdown(self):
        """Request graceful shutdown (e.g., on Ctrl+C)."""
        with self.condition:
            self.shutdown_requested = True
            self.condition.notify_all()

    def is_shutdown_requested(self):
        """Check if shutdown was requested."""
        with self.lock:
            return self.shutdown_requested

    def halt_and_wait(self, worker_id, reason="limit"):
        """
        Called when a worker needs to halt (hit 99 requests or entering backoff).
        Blocks until VPN is rotated. Returns the new generation number.
        """
        with self.condition:
            # Check for shutdown request
            if self.shutdown_requested:
                return self.generation

            # Already done? Don't wait
            if worker_id in self.done_workers:
                return self.generation

            self.halted_workers.add(worker_id)
            current_gen = self.generation

            # Check if all active workers are now halted
            active_count = self.num_workers - len(self.done_workers)
            halted_count = len(self.halted_workers)

            if halted_count >= active_count and active_count > 0:
                # Check if all workers failed immediately (bad VPN detection)
                # If generation > 0 (not first connection) and all workers have < 5 requests, VPN is bad
                if self.generation > 0 and self.mark_bad_fn:
                    max_requests = (
                        max(self.worker_requests.values())
                        if self.worker_requests
                        else 0
                    )
                    if max_requests < 5:
                        logger.warning(
                            f"All workers failed immediately after rotation (max {
                                max_requests} requests)"
                        )
                        logger.warning("Marking VPN as BAD")
                        self.mark_bad_fn()

                # All workers halted - rotate VPN
                logger.info("=" * 60)
                logger.info(
                    f"All {active_count} workers halted ({
                        reason}), rotating VPN..."
                )
                self.rotate_fn()
                self.generation += 1
                self.halted_workers.clear()
                self.worker_requests.clear()  # Reset all request counts
                logger.info("=" * 60)
                self.condition.notify_all()
            else:
                # Wait for rotation
                while (
                    self.generation == current_gen
                    and worker_id not in self.done_workers
                    and not self.shutdown_requested
                ):
                    self.condition.wait()

            return self.generation

    def mark_done(self, worker_id):
        """Called when a worker is completely done (no more work)."""
        with self.condition:
            self.done_workers.add(worker_id)
            self.halted_workers.discard(worker_id)

            # Check if remaining workers are all halted
            active_count = self.num_workers - len(self.done_workers)
            halted_count = len(self.halted_workers)

            if (
                halted_count >= active_count
                and active_count > 0
                and not self.shutdown_requested
            ):
                # Check for bad VPN before rotating
                if self.generation > 0 and self.mark_bad_fn:
                    max_requests = (
                        max(self.worker_requests.values())
                        if self.worker_requests
                        else 0
                    )
                    if max_requests < 5:
                        logger.warning(
                            f"All workers failed immediately after rotation (max {
                                max_requests} requests)"
                        )
                        logger.warning("Marking VPN as BAD")
                        self.mark_bad_fn()

                logger.info("=" * 60)
                logger.info(
                    f"All {active_count} remaining workers halted, rotating VPN..."
                )
                self.rotate_fn()
                self.generation += 1
                self.halted_workers.clear()
                self.worker_requests.clear()
                logger.info("=" * 60)
                self.condition.notify_all()

    def all_done(self):
        """Check if all workers are done."""
        with self.lock:
            return len(self.done_workers) >= self.num_workers
