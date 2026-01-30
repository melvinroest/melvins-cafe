import subprocess
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VPN:
    def __init__(self, wg_dir="~/wireguard"):
        self.wg_dir = os.path.expanduser(wg_dir)
        self.current_config = None

    def up(self, config_name):
        path = f"{self.wg_dir}/{config_name}"
        try:
            subprocess.run(["sudo", "wg-quick", "up", path], check=True, capture_output=True)
            self.current_config = config_name
            return config_name
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to connect to {config_name}: {e.stderr.decode()}")
            return False

    def down(self):
        configs = [f for f in os.listdir(self.wg_dir) if f.endswith('.conf')]
        for conf in configs:
            try:
                result = subprocess.run(["sudo", "wg-quick", "down", f"{self.wg_dir}/{conf}"], capture_output=True)
                if result.returncode == 0:
                    self.current_config = None
                    return conf
            except subprocess.SubprocessError as e:
                logger.warning(f"Error disconnecting {conf}: {e}")
                continue
        return None

    def get_current(self):
        """Get the current VPN config name."""
        return self.current_config

    def list_configs(self):
        """List available VPN config files."""
        return [f for f in os.listdir(self.wg_dir) if f.endswith('.conf')]


# Global instance for convenience
vpn = VPN()
