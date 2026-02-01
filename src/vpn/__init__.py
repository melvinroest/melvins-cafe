"""VPN management package for handling WireGuard VPN rotation and cooldown tracking."""

from .vpn import VPNClient, vpn_client
from .vpn_cooldown import (
    VPNCooldownTracker,
    cooldown_tracker,
    COOLDOWN_SECONDS,
    BURN_COOLDOWN_SECONDS,
)
from .rotation_coordinator import VPNRotationCoordinator, VPN_ROTATION_THRESHOLD
from .vpn_rotator import VPNRotator
from .vpn_runner import run_with_vpn_rotation

__all__ = [
    "VPNClient",
    "vpn_client",
    "VPNCooldownTracker",
    "cooldown_tracker",
    "COOLDOWN_SECONDS",
    "BURN_COOLDOWN_SECONDS",
    "VPNRotationCoordinator",
    "VPN_ROTATION_THRESHOLD",
    "VPNRotator",
    "run_with_vpn_rotation",
]
