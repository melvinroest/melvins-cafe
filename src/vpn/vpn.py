import subprocess
import os
import logging
import threading

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# NOTE: This should be its own service since it affects my computer


class VPNClient:
    """
    Handles basic config and starting/shutting down the VPN.
    Singleton: repeated instantiation returns the same instance.
    """

    _instance = None
    _lock = threading.Lock()
    _initialized = False

    def __new__(cls, wg_dir="~/wireguard"):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, wg_dir="~/wireguard"):
        if self.__class__._initialized:
            return
        self.wg_dir = os.path.expanduser(wg_dir)
        self.current_config = None
        self._op_lock = threading.Lock()
        self.__class__._initialized = True

    def _get_active_interfaces(self):
        result = subprocess.run(
            ["sudo", "wg", "show", "interfaces"],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            logger.critical(
                f"wg show interfaces failed: {
                    result.stderr.strip()}"
            )
            os._exit(1)

        raw = result.stdout.strip()
        return [name for name in raw.split() if name]

    def _check_interface_state(self, context=""):
        interfaces = self._get_active_interfaces()

        if len(interfaces) > 1:
            msg = f"Multiple WireGuard interfaces up ({
                interfaces}), clean it up manually"
            if context:
                msg = f"{msg} during {context}"
            logger.critical(msg)
            os._exit(1)

        return interfaces

    def up(self, config_name):
        with self._op_lock:
            interfaces = self._check_interface_state(context="before up")
            if interfaces:
                msg = f"WireGuard interface already up ({
                    interfaces}), clean it up manually"
                logger.critical(f"{msg} during before up")
                os._exit(1)

            path = f"{self.wg_dir}/{config_name}"
            try:
                subprocess.run(
                    ["sudo", "wg-quick", "up", path], check=True, capture_output=True
                )
                interfaces = self._check_interface_state(context="after up")
                if len(interfaces) != 1:
                    logger.critical(
                        f"Unexpected WireGuard interface state ({
                            interfaces}) during after up"
                    )
                    os._exit(1)
                self.current_config = config_name
                return config_name
            except subprocess.CalledProcessError as e:
                logger.error(
                    f"Failed to connect to {
                        config_name}: {e.stderr.decode()}"
                )
                return False

    def down(self):
        with self._op_lock:
            self._check_interface_state(context="before down")
            configs = [f for f in os.listdir(
                self.wg_dir) if f.endswith(".conf")]
            for conf in configs:
                try:
                    result = subprocess.run(
                        ["sudo", "wg-quick", "down", f"{self.wg_dir}/{conf}"],
                        capture_output=True,
                    )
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
        return [f for f in os.listdir(self.wg_dir) if f.endswith(".conf")]


# Global singleton instance for convenience
vpn_client = VPNClient()
