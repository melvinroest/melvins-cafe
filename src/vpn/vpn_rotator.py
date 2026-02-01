import time
import logging
from datetime import datetime

from .vpn import vpn_client
from .vpn_cooldown import cooldown_tracker
from http_client import RequestTracker

logger = logging.getLogger(__name__)


class VPNRotator:
    """
    Handles VPN rotation logic: down → wait_and_get → up → record → reset.

    Holds the batch-specific state (IPs, configs, current config) that was
    previously captured in closures.
    """

    def __init__(self, batch_ips, vpn_configs, request_tracker: RequestTracker):
        """
        Args:
            batch_ips: List of IPs being scraped in this batch (for cooldown tracking)
            vpn_configs: List of VPN config filenames to cycle through
        """
        self.batch_ips = batch_ips
        self.vpn_configs = vpn_configs
        self.current_config = None
        self.request_tracker = request_tracker

    def rotate(self):
        """
        Rotate to next available VPN config.

        Disconnects current VPN, waits for an available config (respecting cooldowns),
        connects to it, records usage, and resets request stats.
        """
        vpn_client.down()

        # Get next available config (waits if all on cooldown)
        config = cooldown_tracker.wait_and_get(
            self.vpn_configs, self.batch_ips)

        # Check when this config was last used (for logging)
        last_ts, seconds_ago = cooldown_tracker.get_last_used(
            config, self.batch_ips)

        vpn_client.up(config)

        # Record that this config was used for these IPs
        cooldown_tracker.record_usage(config, self.batch_ips)

        self.current_config = config
        self.request_tracker.reset()

        # Log rotation
        now_str = datetime.now().strftime("%H:%M:%S")
        if last_ts is None:
            logger.info(
                f"[{now_str}] VPN rotated to: {
                    config} (first use this session)"
            )
        else:
            mins_ago = int(seconds_ago // 60)
            secs_ago = int(seconds_ago % 60)
            logger.info(
                f"[{now_str}] VPN rotated to: {
                    config} (last used {mins_ago}m {secs_ago}s ago)"
            )

        # Small delay to let VPN connection stabilize
        time.sleep(2)

    def mark_bad(self):
        """Mark current VPN as bad (SSL errors, etc). Won't be used again this session."""
        if self.current_config:
            cooldown_tracker.mark_bad(self.current_config)

    def mark_burned(self):
        """Mark current VPN as burned (406 error). Longer cooldown but can recover."""
        if self.current_config:
            cooldown_tracker.mark_burned(self.current_config, self.batch_ips)

    def get_current_config(self):
        """Get the current VPN config name."""
        return self.current_config
