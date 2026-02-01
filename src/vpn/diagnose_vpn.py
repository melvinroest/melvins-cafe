"""
VPN Diagnostics Script
Tests each VPN config for connectivity and DNS resolution.

Run from project root: python src/vpn/test_vpn.py
"""

from vpn import vpn_client
import requests
import sys
import time
import logging
from pathlib import Path

# Add src/ to path so imports work when running this script directly
sys.path.insert(0, str(Path(__file__).parent.parent))


logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

TEST_DOMAINS = [
    "lenovo.avature.net",
    "bloomberg.avature.net",
    "google.com",
]

TIMEOUT = 10


def test_config(config):
    """Test a single VPN config. Returns dict with results."""
    results = {"config": config, "connected": False, "domains": {}}

    # Try to connect
    vpn_client.down()
    time.sleep(1)

    connected = vpn_client.up(config)
    if not connected:
        logger.error(f"  Failed to connect")
        return results

    results["connected"] = True
    time.sleep(2)  # Let connection stabilize

    # Test each domain
    for domain in TEST_DOMAINS:
        url = (
            f"https://{domain}/careers" if "avature" in domain else f"https://{domain}"
        )
        try:
            r = requests.get(url, timeout=TIMEOUT)
            results["domains"][domain] = {
                "status": r.status_code, "error": None}
            logger.info(f"  {domain}: {r.status_code}")
        except requests.exceptions.SSLError as e:
            results["domains"][domain] = {"status": None, "error": "SSL_ERROR"}
            logger.info(f"  {domain}: SSL_ERROR")
        except requests.exceptions.ConnectionError as e:
            if "NameResolutionError" in str(e) or "nodename" in str(e):
                results["domains"][domain] = {
                    "status": None, "error": "DNS_FAILED"}
                logger.info(f"  {domain}: DNS_FAILED")
            else:
                results["domains"][domain] = {
                    "status": None,
                    "error": "CONNECTION_ERROR",
                }
                logger.info(f"  {domain}: CONNECTION_ERROR")
        except requests.exceptions.Timeout:
            results["domains"][domain] = {"status": None, "error": "TIMEOUT"}
            logger.info(f"  {domain}: TIMEOUT")
        except Exception as e:
            results["domains"][domain] = {
                "status": None,
                "error": str(type(e).__name__),
            }
            logger.info(f"  {domain}: {type(e).__name__}")

    return results


def diagnose_results(all_results):
    """Analyze results and print diagnosis."""
    logger.info("\n" + "=" * 60)
    logger.info("DIAGNOSIS")
    logger.info("=" * 60)

    good_configs = []
    bad_configs = []

    for result in all_results:
        config = result["config"]
        if not result["connected"]:
            bad_configs.append((config, "Failed to connect"))
            continue

        # Check if all domains worked
        errors = [d for d, r in result["domains"].items() if r["error"]]
        if not errors:
            good_configs.append(config)
        elif len(errors) == len(result["domains"]):
            # All domains failed
            error_types = set(r["error"] for r in result["domains"].values())
            if error_types == {"DNS_FAILED"}:
                bad_configs.append((config, "DNS broken"))
            elif error_types == {"SSL_ERROR"}:
                bad_configs.append((config, "SSL errors (connectivity issue)"))
            elif error_types == {"TIMEOUT"}:
                bad_configs.append((config, "All timeouts (slow/broken)"))
            else:
                bad_configs.append((config, f"All failed: {error_types}"))
        else:
            # Partial failures - might be geo-blocking
            good_configs.append(config)  # Still usable

    logger.info(f"\nGood configs ({len(good_configs)}):")
    for config in good_configs:
        logger.info(f"  ✓ {config}")

    logger.info(f"\nBad configs ({len(bad_configs)}):")
    for config, reason in bad_configs:
        logger.info(f"  ✗ {config} - {reason}")

    return good_configs, bad_configs


def main():
    configs = vpn_client.list_configs()
    logger.info(f"Found {len(configs)} VPN configs\n")

    # Check for specific config argument
    if len(sys.argv) > 1:
        target = sys.argv[1]
        matching = [c for c in configs if target in c]
        if not matching:
            logger.error(f"No config matching '{target}'")
            return 1
        configs = matching
        logger.info(f"Testing {len(configs)} matching config(s)\n")

    all_results = []

    for i, config in enumerate(configs):
        logger.info(f"[{i+1}/{len(configs)}] Testing {config}...")
        result = test_config(config)
        all_results.append(result)
        logger.info("")

    vpn_client.down()

    good, bad = diagnose_results(all_results)

    logger.info(
        f"\nSummary: {len(good)} good, {
            len(bad)} bad out of {len(configs)} tested"
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
