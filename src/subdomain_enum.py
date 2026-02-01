"""
Subdomain Enumeration Script
Combines multiple tools and APIs for comprehensive subdomain discovery

API Keys: Set these environment variables for additional sources:
  - VIRUSTOTAL_API_KEY
  - SECURITYTRAILS_API_KEY
  - SHODAN_API_KEY
  - CHAOS_API_KEY
"""

import subprocess
import requests
import argparse
import sys
import re
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

# ============================================================
# API KEYS (from environment variables)
# ============================================================
API_KEYS = {
    "virustotal": os.environ.get("VIRUSTOTAL_API_KEY"),
    "securitytrails": os.environ.get("SECURITYTRAILS_API_KEY"),
    "shodan": os.environ.get("SHODAN_API_KEY"),
    "chaos": os.environ.get("CHAOS_API_KEY"),
}


# ============================================================
# TOOL RUNNERS (external binaries)
# ============================================================


def run_subfinder(domain):
    """Run subfinder and return results"""
    print("[*] Running subfinder...")
    try:
        result = subprocess.run(
            ["subfinder", "-d", domain, "-silent"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        subs = set(result.stdout.strip().split("\n"))
        subs.discard("")
        return {"status": "ok", "tool": "subfinder", "results": subs}
    except FileNotFoundError:
        return {
            "status": "error",
            "tool": "subfinder",
            "error": "not installed",
            "results": set(),
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "tool": "subfinder",
            "error": "timed out",
            "results": set(),
        }


def run_assetfinder(domain):
    """Run assetfinder and return results"""
    print("[*] Running assetfinder...")
    try:
        result = subprocess.run(
            ["assetfinder", "-subs-only", domain],
            capture_output=True,
            text=True,
            timeout=300,
        )
        subs = set(result.stdout.strip().split("\n"))
        subs = {s for s in subs if s.endswith(domain)}
        subs.discard("")
        return {"status": "ok", "tool": "assetfinder", "results": subs}
    except FileNotFoundError:
        return {
            "status": "error",
            "tool": "assetfinder",
            "error": "not installed",
            "results": set(),
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "tool": "assetfinder",
            "error": "timed out",
            "results": set(),
        }


# ============================================================
# API SOURCES (no install needed)
# ============================================================


def run_crtsh(domain):
    """Query crt.sh certificate transparency logs"""
    print("[*] Querying crt.sh...")
    try:
        url = f"https://crt.sh/?q=%25.{domain}&output=json"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for entry in data:
                name = entry.get("name_value", "")
                for sub in name.split("\n"):
                    sub = sub.strip().lstrip("*.")
                    if sub.endswith(domain):
                        subs.add(sub)
            subs.discard("")
            return {"status": "ok", "tool": "crt.sh", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "crt.sh",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {"status": "error", "tool": "crt.sh", "error": str(e), "results": set()}
    except ValueError:
        return {
            "status": "error",
            "tool": "crt.sh",
            "error": "invalid JSON",
            "results": set(),
        }


def run_alienvault(domain):
    """Query AlienVault OTX - free, no API key needed"""
    print("[*] Querying AlienVault OTX...")
    try:
        url = f"https://otx.alienvault.com/api/v1/indicators/domain/{
            domain}/passive_dns"
        headers = {"Accept": "application/json"}
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for entry in data.get("passive_dns", []):
                hostname = entry.get("hostname", "")
                if hostname.endswith(domain):
                    subs.add(hostname)
            subs.discard("")
            return {"status": "ok", "tool": "alienvault", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "alienvault",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "alienvault",
            "error": str(e),
            "results": set(),
        }
    except ValueError:
        return {
            "status": "error",
            "tool": "alienvault",
            "error": "invalid JSON",
            "results": set(),
        }


def run_hackertarget(domain):
    """Query HackerTarget - free tier, no key"""
    print("[*] Querying HackerTarget...")
    try:
        url = f"https://api.hackertarget.com/hostsearch/?q={domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            subs = set()
            for line in response.text.strip().split("\n"):
                if "," in line:
                    hostname = line.split(",")[0].strip()
                    if hostname.endswith(domain):
                        subs.add(hostname)
            # Check for error messages
            if "error" in response.text.lower() or "api count" in response.text.lower():
                return {
                    "status": "error",
                    "tool": "hackertarget",
                    "error": "rate limited",
                    "results": set(),
                }
            subs.discard("")
            return {"status": "ok", "tool": "hackertarget", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "hackertarget",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "hackertarget",
            "error": str(e),
            "results": set(),
        }


def run_threatcrowd(domain):
    """Query ThreatCrowd - free, no key"""
    print("[*] Querying ThreatCrowd...")
    try:
        url = f"https://www.threatcrowd.org/searchApi/v2/domain/report/?domain={
            domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for sub in data.get("subdomains", []):
                if sub.endswith(domain):
                    subs.add(sub)
            subs.discard("")
            return {"status": "ok", "tool": "threatcrowd", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "threatcrowd",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "threatcrowd",
            "error": str(e),
            "results": set(),
        }
    except ValueError:
        return {
            "status": "error",
            "tool": "threatcrowd",
            "error": "invalid JSON",
            "results": set(),
        }


def run_urlscan(domain):
    """Query URLScan.io - free tier"""
    print("[*] Querying URLScan.io...")
    try:
        url = f"https://urlscan.io/api/v1/search/?q=domain:{domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for result in data.get("results", []):
                page = result.get("page", {})
                hostname = page.get("domain", "")
                if hostname.endswith(domain):
                    subs.add(hostname)
            subs.discard("")
            return {"status": "ok", "tool": "urlscan", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "urlscan",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {"status": "error", "tool": "urlscan", "error": str(e), "results": set()}
    except ValueError:
        return {
            "status": "error",
            "tool": "urlscan",
            "error": "invalid JSON",
            "results": set(),
        }


def run_wayback(domain):
    """Query Wayback Machine for historical subdomains"""
    print("[*] Querying Wayback Machine...")
    try:
        url = f"http://web.archive.org/cdx/search/cdx?url=*.{
            domain}/*&output=json&fl=original&collapse=urlkey"
        response = requests.get(url, timeout=60)
        if response.status_code == 200:
            subs = set()
            try:
                data = response.json()
                for entry in data[1:]:  # Skip header row
                    if entry:
                        url_str = entry[0]
                        # Extract hostname from URL
                        match = re.search(r"https?://([^/]+)", url_str)
                        if match:
                            hostname = match.group(1).split(":")[
                                0]  # Remove port
                            if hostname.endswith(domain):
                                subs.add(hostname)
            except (ValueError, IndexError):
                pass
            subs.discard("")
            return {"status": "ok", "tool": "wayback", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "wayback",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {"status": "error", "tool": "wayback", "error": str(e), "results": set()}


def run_rapiddns(domain):
    """Query RapidDNS - free, no key"""
    print("[*] Querying RapidDNS...")
    try:
        url = f"https://rapiddns.io/subdomain/{domain}?full=1"
        headers = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 200:
            subs = set()
            # Parse HTML for subdomains
            pattern = r"<td>([a-zA-Z0-9\-\.]+\." + \
                re.escape(domain) + r")</td>"
            matches = re.findall(pattern, response.text)
            for match in matches:
                if match.endswith(domain):
                    subs.add(match)
            subs.discard("")
            return {"status": "ok", "tool": "rapiddns", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "rapiddns",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "rapiddns",
            "error": str(e),
            "results": set(),
        }


def run_certspotter(domain):
    """Query CertSpotter - free tier"""
    print("[*] Querying CertSpotter...")
    try:
        url = f"https://api.certspotter.com/v1/issuances?domain={
            domain}&include_subdomains=true&expand=dns_names"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for cert in data:
                for name in cert.get("dns_names", []):
                    name = name.lstrip("*.")
                    if name.endswith(domain):
                        subs.add(name)
            subs.discard("")
            return {"status": "ok", "tool": "certspotter", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "certspotter",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "certspotter",
            "error": str(e),
            "results": set(),
        }
    except ValueError:
        return {
            "status": "error",
            "tool": "certspotter",
            "error": "invalid JSON",
            "results": set(),
        }


def run_bufferover(domain):
    """Query BufferOver.run - free, no key"""
    print("[*] Querying BufferOver...")
    try:
        url = f"https://tls.bufferover.run/dns?q=.{domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for item in data.get("Results", []):
                # Format is "ip,hostname" or just hostname
                parts = item.split(",")
                for part in parts:
                    part = part.strip()
                    if part.endswith(domain) and not part[0].isdigit():
                        subs.add(part)
            subs.discard("")
            return {"status": "ok", "tool": "bufferover", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "bufferover",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "bufferover",
            "error": str(e),
            "results": set(),
        }
    except ValueError:
        return {
            "status": "error",
            "tool": "bufferover",
            "error": "invalid JSON",
            "results": set(),
        }


def run_anubis(domain):
    """Query Anubis-DB - free, no key"""
    print("[*] Querying Anubis...")
    try:
        url = f"https://jldc.me/anubis/subdomains/{domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for sub in data:
                if sub.endswith(domain):
                    subs.add(sub)
            subs.discard("")
            return {"status": "ok", "tool": "anubis", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "anubis",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {"status": "error", "tool": "anubis", "error": str(e), "results": set()}
    except ValueError:
        return {
            "status": "error",
            "tool": "anubis",
            "error": "invalid JSON",
            "results": set(),
        }


def run_hackertarget_api(domain):
    """Query HackerTarget API for zone transfer simulation"""
    print("[*] Querying HackerTarget Zone...")
    try:
        url = f"https://api.hackertarget.com/zonetransfer/?q={domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            subs = set()
            for line in response.text.strip().split("\n"):
                # Parse zone transfer format
                parts = line.split()
                if parts:
                    hostname = parts[0].rstrip(".")
                    if hostname.endswith(domain):
                        subs.add(hostname)
            if "error" in response.text.lower() or "api count" in response.text.lower():
                return {
                    "status": "error",
                    "tool": "hackertarget_zone",
                    "error": "rate limited",
                    "results": set(),
                }
            subs.discard("")
            return {"status": "ok", "tool": "hackertarget_zone", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "hackertarget_zone",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "hackertarget_zone",
            "error": str(e),
            "results": set(),
        }


def run_dnsdumpster(domain):
    """Query DNSDumpster - uses JWT token from page"""
    print("[*] Querying DNSDumpster...")
    try:
        session = requests.Session()

        # Get the page first to obtain JWT token
        url = "https://dnsdumpster.com/"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
        }
        response = session.get(url, headers=headers, timeout=30)

        if response.status_code != 200:
            return {
                "status": "error",
                "tool": "dnsdumpster",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }

        # Extract JWT token from hx-headers attribute
        jwt_match = re.search(
            r'hx-headers=\'\{"Authorization":\s*"([^"]+)"\}\'', response.text
        )
        if not jwt_match:
            return {
                "status": "error",
                "tool": "dnsdumpster",
                "error": "no JWT token found",
                "results": set(),
            }

        jwt_token = jwt_match.group(1)

        # Make the API request
        api_url = "https://api.dnsdumpster.com/htmld/"
        api_headers = {
            "Authorization": jwt_token,
            "User-Agent": headers["User-Agent"],
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://dnsdumpster.com",
            "Referer": "https://dnsdumpster.com/",
        }

        response = session.post(
            api_url, data={"target": domain}, headers=api_headers, timeout=30
        )

        if response.status_code == 200:
            subs = set()
            # Parse HTML response for subdomains
            pattern = r"([a-zA-Z0-9\-\.]+\." + re.escape(domain) + r")"
            matches = re.findall(pattern, response.text)
            for match in matches:
                if match.endswith(domain) and not match.startswith("."):
                    subs.add(match)
            subs.discard("")
            subs.discard(domain)  # Remove the base domain itself
            return {"status": "ok", "tool": "dnsdumpster", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "dnsdumpster",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "dnsdumpster",
            "error": str(e),
            "results": set(),
        }


# ============================================================
# API KEY SOURCES (require keys set in environment)
# ============================================================


def run_virustotal(domain):
    """Query VirusTotal - requires VIRUSTOTAL_API_KEY
    Free tier: 4 requests/min, 500/day, 15.5K/month
    """
    api_key = API_KEYS.get("virustotal")
    if not api_key:
        return {
            "status": "error",
            "tool": "virustotal",
            "error": "no API key (set VIRUSTOTAL_API_KEY)",
            "results": set(),
        }

    print("[*] Querying VirusTotal...")
    try:
        url = f"https://www.virustotal.com/vtapi/v2/domain/report?apikey={
            api_key}&domain={domain}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for sub in data.get("subdomains", []):
                if sub.endswith(domain):
                    subs.add(sub)
            subs.discard("")
            return {"status": "ok", "tool": "virustotal", "results": subs}
        elif response.status_code == 204:
            return {
                "status": "error",
                "tool": "virustotal",
                "error": "rate limited (4/min, 500/day)",
                "results": set(),
            }
        elif response.status_code == 403:
            return {
                "status": "error",
                "tool": "virustotal",
                "error": "invalid API key",
                "results": set(),
            }
        else:
            return {
                "status": "error",
                "tool": "virustotal",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "virustotal",
            "error": str(e),
            "results": set(),
        }
    except ValueError:
        return {
            "status": "error",
            "tool": "virustotal",
            "error": "invalid JSON",
            "results": set(),
        }


def run_securitytrails(domain):
    """Query SecurityTrails - requires SECURITYTRAILS_API_KEY"""
    api_key = API_KEYS.get("securitytrails")
    if not api_key:
        return {
            "status": "error",
            "tool": "securitytrails",
            "error": "no API key (set SECURITYTRAILS_API_KEY)",
            "results": set(),
        }

    print("[*] Querying SecurityTrails...")
    try:
        url = f"https://api.securitytrails.com/v1/domain/{domain}/subdomains"
        headers = {"APIKEY": api_key}
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for sub in data.get("subdomains", []):
                full_sub = f"{sub}.{domain}"
                subs.add(full_sub)
            subs.discard("")
            return {"status": "ok", "tool": "securitytrails", "results": subs}
        else:
            return {
                "status": "error",
                "tool": "securitytrails",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "tool": "securitytrails",
            "error": str(e),
            "results": set(),
        }
    except ValueError:
        return {
            "status": "error",
            "tool": "securitytrails",
            "error": "invalid JSON",
            "results": set(),
        }


def run_shodan(domain):
    """Query Shodan - requires SHODAN_API_KEY
    Free tier: 1 query credit/search, limited monthly credits
    DNS domain lookup uses 1 credit per request
    """
    api_key = API_KEYS.get("shodan")
    if not api_key:
        return {
            "status": "error",
            "tool": "shodan",
            "error": "no API key (set SHODAN_API_KEY)",
            "results": set(),
        }

    print("[*] Querying Shodan...")
    try:
        url = f"https://api.shodan.io/dns/domain/{domain}?key={api_key}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for record in data.get("data", []):
                sub = record.get("subdomain", "")
                if sub:
                    full_sub = f"{sub}.{domain}"
                    subs.add(full_sub)
                else:
                    subs.add(domain)
            subs.discard("")
            subs.discard(domain)
            return {"status": "ok", "tool": "shodan", "results": subs}
        elif response.status_code == 401:
            return {
                "status": "error",
                "tool": "shodan",
                "error": "invalid API key",
                "results": set(),
            }
        elif response.status_code == 402:
            return {
                "status": "error",
                "tool": "shodan",
                "error": "out of query credits",
                "results": set(),
            }
        elif response.status_code == 429:
            return {
                "status": "error",
                "tool": "shodan",
                "error": "rate limited",
                "results": set(),
            }
        else:
            return {
                "status": "error",
                "tool": "shodan",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {"status": "error", "tool": "shodan", "error": str(e), "results": set()}
    except ValueError:
        return {
            "status": "error",
            "tool": "shodan",
            "error": "invalid JSON",
            "results": set(),
        }


def run_chaos(domain):
    """Query Chaos (ProjectDiscovery) - requires CHAOS_API_KEY
    Free tier: Unlimited queries, just need to register for key
    https://chaos.projectdiscovery.io/
    """
    api_key = API_KEYS.get("chaos")
    if not api_key:
        return {
            "status": "error",
            "tool": "chaos",
            "error": "no API key (set CHAOS_API_KEY)",
            "results": set(),
        }

    print("[*] Querying Chaos...")
    try:
        url = f"https://dns.projectdiscovery.io/dns/{domain}/subdomains"
        headers = {"Authorization": api_key}
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 200:
            data = response.json()
            subs = set()
            for sub in data.get("subdomains", []):
                full_sub = f"{sub}.{domain}"
                subs.add(full_sub)
            subs.discard("")
            return {"status": "ok", "tool": "chaos", "results": subs}
        elif response.status_code == 401:
            return {
                "status": "error",
                "tool": "chaos",
                "error": "invalid API key",
                "results": set(),
            }
        elif response.status_code == 404:
            # Domain not in Chaos database (not an error, just no data)
            return {"status": "ok", "tool": "chaos", "results": set()}
        elif response.status_code == 429:
            return {
                "status": "error",
                "tool": "chaos",
                "error": "rate limited",
                "results": set(),
            }
        else:
            return {
                "status": "error",
                "tool": "chaos",
                "error": f"HTTP {response.status_code}",
                "results": set(),
            }
    except requests.exceptions.RequestException as e:
        return {"status": "error", "tool": "chaos", "error": str(e), "results": set()}
    except ValueError:
        return {
            "status": "error",
            "tool": "chaos",
            "error": "invalid JSON",
            "results": set(),
        }


# ============================================================
# VALIDATION
# ============================================================


def run_dnsx(subdomains):
    """Validate subdomains with dnsx"""
    print("[*] Validating with dnsx...")
    if not subdomains:
        return set()

    try:
        input_data = "\n".join(subdomains)
        result = subprocess.run(
            ["dnsx", "-silent"],
            input=input_data,
            capture_output=True,
            text=True,
            timeout=300,
        )
        live = set(result.stdout.strip().split("\n"))
        live.discard("")
        print(f"    ✓ {len(live)} subdomains are live")
        return live
    except FileNotFoundError:
        print("    ✗ dnsx not installed, skipping validation")
        return subdomains
    except subprocess.TimeoutExpired:
        print("    ✗ dnsx timed out")
        return subdomains


# ============================================================
# REPORTING
# ============================================================


def print_report(tool_results):
    """Print a summary report of all tools"""
    print("\n" + "=" * 60)
    print("TOOL REPORT")
    print("=" * 60)

    ok_tools = []
    failed_tools = []

    for result in tool_results:
        tool = result["tool"]
        status = result["status"]
        count = len(result["results"])

        if status == "ok":
            ok_tools.append((tool, count))
        else:
            error = result.get("error", "unknown error")
            failed_tools.append((tool, error))

    # Print successful tools sorted by results
    for tool, count in sorted(ok_tools, key=lambda x: -x[1]):
        print(f"  ✓ {tool:<15} found {count} subdomains")

    # Print failed tools
    for tool, error in failed_tools:
        print(f"  ✗ {tool:<15} FAILED ({error})")

    print("=" * 60)


def print_unique_per_tool(tool_results):
    """Show which subdomains are unique to each tool"""
    print("\nUNIQUE FINDINGS PER TOOL:")
    print("-" * 60)

    all_results = {r["tool"]: r["results"]
                   for r in tool_results if r["status"] == "ok"}

    unique_counts = []
    for tool, subs in all_results.items():
        other_subs = set()
        for other_tool, other_results in all_results.items():
            if other_tool != tool:
                other_subs.update(other_results)
        unique = subs - other_subs
        unique_counts.append((tool, unique))

    # Sort by unique count descending
    for tool, unique in sorted(unique_counts, key=lambda x: -len(x[1])):
        if unique:
            examples = sorted(unique)[:3]
            print(f"\n  {tool} found {len(unique)} unique subdomain(s):")
            for sub in examples:
                print(f"    - {sub}")
        else:
            print(f"\n  {tool}: no unique findings")


# ============================================================
# MAIN
# ============================================================

# Map of tool names to functions
TOOLS = {
    "subfinder": run_subfinder,
    "assetfinder": run_assetfinder,
    "crtsh": run_crtsh,
    "hackertarget": run_hackertarget,
    "urlscan": run_urlscan,
    "wayback": run_wayback,
    "rapiddns": run_rapiddns,
    "certspotter": run_certspotter,
    "dnsdumpster": run_dnsdumpster,
    # API key sources (set env vars to enable)
    "virustotal": run_virustotal,
    "shodan": run_shodan,
    "chaos": run_chaos,
    # "securitytrails": run_securitytrails,  # Requires business email / manual approval
}


def main():
    parser = argparse.ArgumentParser(
        description="Subdomain enumeration using multiple tools and APIs"
    )
    parser.add_argument("-d", "--domain", help="Target domain")
    parser.add_argument(
        "-o", "--output", help="Output file (default: domain_subs.txt)")
    parser.add_argument(
        "--no-validate", action="store_true", help="Skip DNS validation"
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Show all subdomains"
    )
    parser.add_argument(
        "--show-unique", action="store_true", help="Show unique findings per tool"
    )
    parser.add_argument(
        "-t", "--threads", type=int, default=12, help="Number of threads (default: 12)"
    )
    parser.add_argument(
        "--only",
        nargs="+",
        help=f"Run only specific tools. Options: {', '.join(TOOLS.keys())}",
    )
    parser.add_argument(
        "--list-tools", action="store_true", help="List available tools and exit"
    )
    args = parser.parse_args()

    # List tools and exit
    if args.list_tools:
        print("Available tools:")
        for name in TOOLS.keys():
            print(f"  - {name}")
        return 0

    # Domain is required for everything else
    if not args.domain:
        parser.error("the following arguments are required: -d/--domain")

    domain = args.domain
    output_file = args.output or f"{domain.replace('.', '_')}_subs.txt"

    # Filter sources if --only specified
    if args.only:
        invalid = [t for t in args.only if t not in TOOLS]
        if invalid:
            print(f"Unknown tools: {', '.join(invalid)}")
            print(f"Available: {', '.join(TOOLS.keys())}")
            return 1
        sources = [(TOOLS[name], domain) for name in args.only]
        print(f"\n[+] Target: {domain}")
        print(f"[+] Running only: {', '.join(args.only)}\n")
    else:
        sources = [(func, domain) for func in TOOLS.values()]
        print(f"\n[+] Target: {domain}")
        print(f"[+] Using {args.threads} threads\n")

    # Run all sources in parallel
    tool_results = []
    with ThreadPoolExecutor(max_workers=args.threads) as executor:
        futures = {executor.submit(
            func, arg): func.__name__ for func, arg in sources}
        for future in as_completed(futures):
            try:
                result = future.result()
                tool_results.append(result)
            except Exception as e:
                func_name = futures[future]
                tool_results.append(
                    {
                        "status": "error",
                        "tool": func_name.replace("run_", ""),
                        "error": str(e),
                        "results": set(),
                    }
                )

    # Print report
    print_report(tool_results)

    # Combine all results
    all_subs = set()
    for result in tool_results:
        all_subs.update(result["results"])

    print(f"\n[+] Total unique subdomains: {len(all_subs)}")

    # Show unique per tool if requested
    if args.show_unique:
        print_unique_per_tool(tool_results)

    # Validate with dnsx
    if not args.no_validate and all_subs:
        live_subs = run_dnsx(all_subs)
    else:
        live_subs = all_subs

    # Sort and save
    sorted_subs = sorted(live_subs)

    with open(output_file, "w") as f:
        f.write("\n".join(sorted_subs))

    print(f"\n[+] Results saved to: {output_file}")

    if args.verbose:
        print("\n[+] All subdomains found:")
        for sub in sorted_subs:
            print(f"    {sub}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
