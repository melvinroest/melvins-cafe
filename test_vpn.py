#!/usr/bin/env python3
"""
VPN Diagnostics Script
Tests each VPN config for connectivity and DNS resolution.
"""

import sys
import time
import requests
from vpn import vpn

TEST_DOMAINS = [
    "lenovo.avature.net",
    "bloomberg.avature.net",
    "google.com",
]

TIMEOUT = 10


def test_config(config):
    """Test a single VPN config. Returns dict with results."""
    results = {
        "config": config,
        "connected": False,
        "domains": {}
    }

    # Try to connect
    vpn.down()
    time.sleep(1)

    connected = vpn.up(config)
    if not connected:
        print(f"  Failed to connect")
        return results

    results["connected"] = True
    time.sleep(2)  # Let connection stabilize

    # Test each domain
    for domain in TEST_DOMAINS:
        url = f"https://{domain}/careers" if "avature" in domain else f"https://{domain}"
        try:
            r = requests.get(url, timeout=TIMEOUT)
            results["domains"][domain] = {"status": r.status_code, "error": None}
            print(f"  {domain}: {r.status_code}")
        except requests.exceptions.SSLError as e:
            results["domains"][domain] = {"status": None, "error": "SSL_ERROR"}
            print(f"  {domain}: SSL_ERROR")
        except requests.exceptions.ConnectionError as e:
            if "NameResolutionError" in str(e) or "nodename" in str(e):
                results["domains"][domain] = {"status": None, "error": "DNS_FAILED"}
                print(f"  {domain}: DNS_FAILED")
            else:
                results["domains"][domain] = {"status": None, "error": "CONNECTION_ERROR"}
                print(f"  {domain}: CONNECTION_ERROR")
        except requests.exceptions.Timeout:
            results["domains"][domain] = {"status": None, "error": "TIMEOUT"}
            print(f"  {domain}: TIMEOUT")
        except Exception as e:
            results["domains"][domain] = {"status": None, "error": str(type(e).__name__)}
            print(f"  {domain}: {type(e).__name__}")

    return results


def diagnose_results(all_results):
    """Analyze results and print diagnosis."""
    print("\n" + "=" * 60)
    print("DIAGNOSIS")
    print("=" * 60)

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

    print(f"\nGood configs ({len(good_configs)}):")
    for config in good_configs:
        print(f"  ✓ {config}")

    print(f"\nBad configs ({len(bad_configs)}):")
    for config, reason in bad_configs:
        print(f"  ✗ {config} - {reason}")

    return good_configs, bad_configs


def main():
    configs = vpn.list_configs()
    print(f"Found {len(configs)} VPN configs\n")

    # Check for specific config argument
    if len(sys.argv) > 1:
        target = sys.argv[1]
        matching = [c for c in configs if target in c]
        if not matching:
            print(f"No config matching '{target}'")
            return 1
        configs = matching
        print(f"Testing {len(configs)} matching config(s)\n")

    all_results = []

    for i, config in enumerate(configs):
        print(f"[{i+1}/{len(configs)}] Testing {config}...")
        result = test_config(config)
        all_results.append(result)
        print()

    vpn.down()

    good, bad = diagnose_results(all_results)

    print(f"\nSummary: {len(good)} good, {len(bad)} bad out of {len(configs)} tested")

    return 0


if __name__ == "__main__":
    sys.exit(main())
