import time
import threading

COOLDOWN_SECONDS = 301  # 5 minutes + 1 second


class VPNCooldownTracker:
    """
    Tracks VPN config usage per IP to enforce cooldown periods.

    Ensures a VPN config isn't reused for the same IP within COOLDOWN_SECONDS.
    """

    def __init__(self, cooldown_seconds=COOLDOWN_SECONDS):
        self.cooldown_seconds = cooldown_seconds
        self.lock = threading.Lock()
        # {(config, ip): last_used_timestamp}
        self.usage = {}

    def record_usage(self, config, ips):
        """Record that a config was used for a set of IPs."""
        now = time.time()
        with self.lock:
            for ip in ips:
                if ip:  # Skip None IPs
                    self.usage[(config, ip)] = now

    def get_cooldown_remaining(self, config, ips):
        """
        Get seconds remaining before this config can be used for these IPs.
        Returns 0 if config is available immediately.
        """
        now = time.time()
        max_wait = 0

        with self.lock:
            for ip in ips:
                if ip:
                    key = (config, ip)
                    if key in self.usage:
                        elapsed = now - self.usage[key]
                        remaining = self.cooldown_seconds - elapsed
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
        """
        best_config = None
        min_wait = float('inf')

        for config in configs:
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
            print(f"[All VPN configs on cooldown for current IPs]")
            print(f"[Waiting {wait:.0f}s for {config} to be available...]")
            time.sleep(wait)

        return config


# Global instance
cooldown_tracker = VPNCooldownTracker()
