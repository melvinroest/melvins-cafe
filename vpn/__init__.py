"""VPN management package for handling WireGuard VPN rotation and cooldown tracking."""

from vpn.vpn import VPNClient, vpn_client
from vpn.vpn_cooldown import VPNCooldownTracker, cooldown_tracker, COOLDOWN_SECONDS, BURN_COOLDOWN_SECONDS
from vpn.rotation_coordinator import RotationCoordinator, VPN_ROTATION_THRESHOLD

__all__ = [
    'VPNClient',
    'vpn_client',
    'VPNCooldownTracker',
    'cooldown_tracker',
    'COOLDOWN_SECONDS',
    'BURN_COOLDOWN_SECONDS',
    'RotationCoordinator',
    'VPN_ROTATION_THRESHOLD',
]
