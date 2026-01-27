Here's a prompt for Claude Code:

---

## Context

I'm building a job scraper for Avature-based career sites. Avature is a SaaS platform that companies use for their job portals, typically hosted at `<company>.avature.net`.

### Project Structure

```
├── db.py                    # SQLite database connection and schema
├── xml_parser.py            # Parse Avature RSS/XML feeds
├── jobdetails_discovery.py  # Discover job URLs from XML feeds
├── jobdetails_scraper.py    # Scrape raw HTML from job detail pages
├── vpn.py                   # WireGuard VPN rotation for rate limiting
├── hc_analysis.py           # Marimo notebook for analysis
├── find_career_sites.py     # Find Avature domains
├── subdomain_enum.py        # Enumerate subdomains
├── career_checks.db         # SQLite database
├── datalake/                # Raw data storage
└── notes/                   # Documentation
```

### Database Schema

**avature_domains_xml_stats** - Metadata about each Avature domain's job feed:
- `domain` (PK), `is_complete`, `est_min_id`, `est_max_id`, `highest_pub_date`, `address_space`, `density`, `feed_url`, `created_at`
- `is_complete=1` means the domain has <20 jobs (fits in one XML page)
- `is_complete=0` means the domain has 20+ jobs (needs pagination/probing)

**avature_job_details** - Individual job listings:
- `domain`, `job_id` (composite PK), `job_url`, `title`, `description`, `pub_date`, `raw_html`, `discovered_at`, `fetched_at`
- `discovered_at` = when we found the URL from the feed
- `fetched_at` = when we scraped the job detail page (NULL if not yet scraped)

### Workflow

1. **Discovery**: Fetch XML feeds from `https://<domain>/careers/SearchJobs/feed/` and extract job URLs
2. **Scraping**: Fetch each job detail page and store raw HTML

### Current State

- 123 Avature domains discovered
- 30 domains are "complete" (single XML page with all jobs)
- 93 domains are "incomplete" (need to probe date ranges to find all job IDs)
- VPN rotation is set up to avoid rate limiting (WireGuard configs in `~/wireguard/`)

### Key Technical Details

- Some domains require session cookies (hit `/careers` first to get cookies)
- Some domains redirect (e.g., `opptly.avature.net` → `jobs.opptly.com`)
- Job IDs are extracted from URLs like `https://domain/careers/JobDetail/slug/12345`
- Rate limiting is per-IP-region (domains on same IP share rate limits)

---