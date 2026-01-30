import time
import threading
import logging

logger = logging.getLogger(__name__)

COOLDOWN_SECONDS = 301  # 5 minutes + 1 second
BURN_COOLDOWN_SECONDS = 1801  # 30 minutes + 1 second for the 406 status code burns


class VPNCooldownTracker:
    """
    Tracks VPN config usage per IP to enforce cooldown periods.

    Ensures a VPN config isn't reused for the same IP within COOLDOWN_SECONDS.
    Also tracks "burned" VPNs (406 errors) and "bad" VPNs (SSL/connection failures).
    """

    def __init__(self, cooldown_seconds=COOLDOWN_SECONDS):
        self.cooldown_seconds = cooldown_seconds
        self.burn_cooldown_seconds = BURN_COOLDOWN_SECONDS
        self.lock = threading.Lock()
        # {(config, ip): last_used_timestamp}
        self.usage = {}
        # {(config, ip): burn_timestamp} - for 406 errors
        self.burned = {}
        # {config: True} - VPNs that are completely broken (SSL errors, etc)
        self.bad_vpns = set()

    @classmethod
    def get_latest_session_times(cls, db_path=None):
        """
        Return latest started_at and ended_at timestamps per VPN config.

        Uses scrape_sessions table in avature_jobs.db.
        Returns: {vpn_config: {"last_started_at": str | None, "last_ended_at": str | None}}
        """
        try:
            from db import get_connection
        except Exception as e:
            logger.warning(f"Could not import db.get_connection: {e}")
            return {}

        conn = get_connection(db_path) if db_path else get_connection()
        try:
            cursor = conn.execute("""
                SELECT
                    vpn_config,
                    MAX(started_at) AS last_started_at,
                    MAX(ended_at) AS last_ended_at
                FROM scrape_sessions
                WHERE vpn_config IS NOT NULL
                GROUP BY vpn_config
            """)
            rows = cursor.fetchall()
        finally:
            conn.close()

        return {
            row[0]: {"last_started_at": row[1], "last_ended_at": row[2]}
            for row in rows
            if row[0]
        }

    def record_usage(self, config, ips):
        """Record that a config was used for a set of IPs."""
        now = time.time()
        with self.lock:
            for ip in ips:
                if ip:  # Skip None IPs
                    self.usage[(config, ip)] = now

    def mark_bad(self, config):
        """Mark a VPN as completely broken (SSL errors, etc). Won't be used again this session."""
        with self.lock:
            self.bad_vpns.add(config)
            logger.warning(f"VPN {config} marked as BAD - will be skipped")

    def mark_burned(self, config, ips):
        """Mark a VPN as burned (406 error) for specific IPs. Has longer cooldown."""
        now = time.time()
        with self.lock:
            for ip in ips:
                if ip:
                    self.burned[(config, ip)] = now

    def is_bad(self, config):
        """Check if a VPN is marked as bad."""
        with self.lock:
            return config in self.bad_vpns

    def get_bad_vpns(self):
        """Get list of bad VPNs."""
        with self.lock:
            return list(self.bad_vpns)

    def get_cooldown_remaining(self, config, ips):
        """
        Get seconds remaining before this config can be used for these IPs.
        Returns 0 if config is available immediately.
        Returns float('inf') if config is marked as bad.
        Checks both normal usage cooldown and burn cooldown (whichever is longer).
        """
        with self.lock:
            # Bad VPNs are never available
            if config in self.bad_vpns:
                return float('inf')

            now = time.time()
            max_wait = 0

            for ip in ips:
                if ip:
                    key = (config, ip)

                    # Check normal usage cooldown
                    if key in self.usage:
                        elapsed = now - self.usage[key]
                        remaining = self.cooldown_seconds - elapsed
                        if remaining > max_wait:
                            max_wait = remaining

                    # Check burn cooldown (longer)
                    if key in self.burned:
                        elapsed = now - self.burned[key]
                        remaining = self.burn_cooldown_seconds - elapsed
                        if remaining > max_wait:
                            max_wait = remaining

            return max(0, max_wait)

    def is_available(self, config, ips):
        """Check if a config is available for these IPs (no cooldown)."""
        return self.get_cooldown_remaining(config, ips) == 0

    def get_next_available(self, configs, ips):
        """
        Get the next available config for these IPs.

        Returns (config, wait_seconds) where:
        - config: the best config to use
        - wait_seconds: how long to wait before using it (0 if ready now)

        Prefers configs with no cooldown. If all are on cooldown,
        returns the one that will be available soonest.
        Skips configs marked as bad.
        """
        best_config = None
        min_wait = float('inf')

        for config in configs:
            # Skip bad VPNs
            if self.is_bad(config):
                continue

            wait = self.get_cooldown_remaining(config, ips)
            if wait == 0:
                return config, 0
            if wait < min_wait:
                min_wait = wait
                best_config = config

        return best_config, min_wait

    def get_last_used(self, config, ips):
        """
        Get the most recent usage timestamp for this config with these IPs.
        Returns (timestamp, seconds_ago) or (None, None) if never used.
        """
        now = time.time()
        most_recent = None

        with self.lock:
            for ip in ips:
                if ip:
                    key = (config, ip)
                    if key in self.usage:
                        if most_recent is None or self.usage[key] > most_recent:
                            most_recent = self.usage[key]

        if most_recent is None:
            return None, None

        return most_recent, now - most_recent

    def wait_and_get(self, configs, ips):
        """
        Get an available config, waiting if necessary.

        Returns the config to use (after waiting if needed).
        """
        config, wait = self.get_next_available(configs, ips)

        if wait > 0:
            logger.info(f"All VPN configs on cooldown for current IPs")
            logger.info(f"Waiting {wait:.0f}s for {config} to be available...")
            time.sleep(wait) # NOTE: potential race condition here. Fine for now.

        return config


# Global instance
cooldown_tracker = VPNCooldownTracker()
