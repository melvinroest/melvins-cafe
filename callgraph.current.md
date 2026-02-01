Generated: 45:09:21 2026-02-01 Sunday

# Call Graph

Functions and what they call (only showing project-internal calls).


## src/datatypes/__init__.py


## src/datatypes/job_page.py


### class JobPage


### class JobPageRef


## src/datatypes/scrape_summary.py


### class ScrapeSummary


## src/datatypes/xml.py


## src/db/__init__.py


## src/db/client.py

**Module-level:** `_init_db`

- **_init_db()** (start 9, end 10) → `create_schema`
- **create_schema()** (start 12, end 144) → `execute`
- **get_connection(db_path: str) -> sqlite3.Connection** (start 146, end 148) → (none)
- **connection(db_path: str)** (start 151, end 157) → (none)
- **execute(query, params)** (start 159, end 163) → `connection`
- **query_to_polars(query, **kwargs) -> pl.DataFrame** (start 165, end 167) → `connection`

## src/db/domains.py

- **mark_discovery_complete(domain)** (start 6, end 12) → `execute`
- **get_last_probed_id(domain)** (start 15, end 22) → `connection`
- **update_last_probed_id(domain, last_id)** (start 25, end 29) → `execute`
- **mark_domain_incomplete(domain)** (start 32, end 38) → `execute`
- **get_domain_ip(domain)** (start 41, end 48) → `connection`
- **fetch_for_remaining_work_df() -> pl.DataFrame** (start 51, end 67) → `query_to_polars`

## src/db/jobs.py

- **save_jobs(jobs, source_url)** (start 8, end 47) → `connection`
- **refs_per_ip_df(limit, domain) -> pl.DataFrame** (start 50, end 56) → `query_to_polars`
- **refs_ips_evenly_spaced() -> pl.DataFrame** (start 59, end 89) → `query_to_polars`
- **refs_domains_evenly_spaced() -> pl.DataFrame** (start 93, end 122) → `query_to_polars`
- **mark_status_for_url(status_code: str, job_url: str)** (start 124, end 130) → `execute`
- **save_job_html(job_url: str, html: str)** (start 132, end 138) → `execute`

## src/db/migrations.py

- **migration_001_add_skip_columns()** (start 12, end 53) → `connection`
- **migration_002_add_jobs_discovery_completed_at()** (start 56, end 73) → `connection`
- **migration_003_add_discovered_via()** (start 76, end 94) → `connection`
- **migration_004_add_last_probed_id()** (start 97, end 114) → `connection`
- **migration_005_add_domain_ips()** (start 117, end 135) → `connection`
- **migration_006_add_ips_table()** (start 138, end 195) → `connection`
- **migration_007_rename_description_column()** (start 198, end 221) → `connection`
- **migration_008_add_scrape_sessions()** (start 224, end 247) → `connection`
- **migration_009_fix_requests_made_zeros()** (start 250, end 265) → `connection`
- **migration_010_make_scrape_sessions_domain_nullable()** (start 267, end 298) → `connection`
- **migration_011_add_status_code_to_job_details_fetch()** (start 300, end 308) → `connection`, `execute`
- **migration_012_add_plain_text_column_to_avature_job_details()** (start 311, end 319) → `connection`, `execute`
- **migration_013_add_apply_link_to_avature_job_details()** (start 321, end 329) → `connection`, `execute`

## src/db/scrape_sessions.py

- **save(*, domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome)** (start 4, end 9) → `execute`
- **get_latest_session_times()** (start 11, end 21) → `connection`

## src/db/status.py

- **jobref_summary_stats() -> pl.DataFrame** (start 6, end 17) → `query_to_polars`
- **jobref_remaining_ids_per_domain() -> pl.DataFrame** (start 20, end 33) → `query_to_polars`
- **job_summary_stats() -> pl.DataFrame** (start 36, end 44) → `query_to_polars`

## src/hc_analysis.py

- **_(mo)** (start 568, end 575) → (none)

## src/http_client.py


### class RequestTracker

- **__init__(self)** (start 19, end 23) → (none)
- **log_request(self)** (start 25, end 31) → (none)
- **get_stats(self)** (start 33, end 40) → (none)
- **get_count(self)** (start 42, end 45) → (none)
- **get_total_count(self)** (start 47, end 50) → (none)
- **reset(self)** (start 52, end 56) → (none)

### class TrackedSession

- **__init__(self, tracker: RequestTracker, domain: str)** (start 65, end 77) → `TrackedSession._warm_up`
- **_warm_up(self, domain: str)** (start 79, end 84) → `TrackedSession.get`
- **get(self, url, track, **kwargs)** (start 86, end 97) → `TrackedSession.get`

## src/jobpage_cli.py

**Module-level:** `main`

- **get_scrape_infos(jobrefs: pl.DataFrame, limit: int) -> pl.DataFrame** (start 27, end 29) → (none)
- **process_single_ip(scrape_info, coordinator, worker_id, rotator)** (start 32, end 57) → (none)
- **scrape_jobpages_with_vpn_rotation()** (start 60, end 93) → `get_scrape_infos`, `run_with_vpn_rotation`
- **build_parser()** (start 95, end 101) → (none)
- **main()** (start 104, end 114) → `build_parser`, `scrape_jobpages_with_vpn_rotation`, `setup_logging`

## src/jobpage_scrape_engine.py

- **_extract_domain_from_url(url: str) -> str** (start 16, end 18) → (none)
- **fetch_job_page(session, job_url, timeout)** (start 21, end 34) → (none)
- **_shutdown_result(ip, jobs_fetched)** (start 37, end 40) → (none)
- **scrape_ip_for_jobpages(ip, job_urls, coordinator, worker_id, rotator)** (start 43, end 117) → `_extract_domain_from_url`, `_shutdown_result`, `fetch_job_page`

## src/jobpageref_cli.py

**Module-level:** `main`

- **polars_full_display()** (start 29, end 32) → (none)
- **build_batch_stats_df(scrape_infos: pl.DataFrame)** (start 34, end 70) → (none)
- **print_batch_stats(scrape_infos: pl.DataFrame, title, verbose)** (start 73, end 84) → `build_batch_stats_df`, `polars_full_display`
- **get_scrape_infos(domains_df: pl.DataFrame, limit: int) -> pl.DataFrame** (start 87, end 92) → (none)
- **process_single_domain(scrape_info, coordinator, worker_id, rotator)** (start 94, end 115) → (none)
- **scrape_jobrefs_with_vpn_rotation()** (start 117, end 147) → `get_scrape_infos`, `print_batch_stats`, `run_with_vpn_rotation`
- **build_parser()** (start 150, end 157) → (none)
- **main(argv)** (start 159, end 201) → `build_parser`, `get_scrape_infos`, `print_batch_stats`, `scrape_jobrefs_with_vpn_rotation`, `setup_logging`

## src/jobpageref_scrape_engine.py

- **compute_resume_state(last_probed, search_min, search_max, batch_size)** (start 17, end 34) → (none)
- **print_progress(batches_done, total_batches, total_found)** (start 37, end 41) → (none)
- **fetch_default_feed(session, domain, feed_url)** (start 44, end 58) → `parse_jobs_from_response`
- **calculate_search_range(est_min_id, est_max_id)** (start 61, end 68) → (none)
- **generate_id_batches(search_min, search_max, batch_size)** (start 71, end 75) → (none)
- **build_batch_url(domain, id_batch)** (start 78, end 81) → (none)
- **_shutdown_result(domain, total_found)** (start 84, end 87) → (none)
- **probe_id_batch(session, domain, id_batch)** (start 90, end 112) → `build_batch_url`, `parse_jobs_from_response`
- **save_for_small_domain(domain, feed_url, jobs, worker_id, coordinator)** (start 114, end 118) → (none)
- **scrape_domain_for_jobrefs(domain, feed_url, est_min_id, est_max_id, coordinator, worker_id, rotator)** (start 120, end 218) → `_shutdown_result`, `build_batch_url`, `calculate_search_range`, `compute_resume_state`, `fetch_default_feed`, `generate_id_batches`, `print_progress`, `probe_id_batch`, `save_for_small_domain`

## src/logging_utils.py

- **setup_logging(prefix)** (start 25, end 34) → (none)

### class TeeWriter

- **__init__(self, log_file)** (start 8, end 10) → (none)
- **write(self, message)** (start 12, end 15) → `TeeWriter.flush`, `TeeWriter.write`
- **flush(self)** (start 17, end 19) → `TeeWriter.flush`
- **close(self)** (start 21, end 22) → `TeeWriter.close`

## src/subdomain_enum.py

**Module-level:** `main`

- **run_subfinder(domain)** (start 35, end 51) → (none)
- **run_assetfinder(domain)** (start 54, end 71) → (none)
- **run_crtsh(domain)** (start 78, end 100) → (none)
- **run_alienvault(domain)** (start 103, end 124) → (none)
- **run_hackertarget(domain)** (start 127, end 148) → (none)
- **run_threatcrowd(domain)** (start 151, end 170) → (none)
- **run_urlscan(domain)** (start 173, end 194) → (none)
- **run_wayback(domain)** (start 197, end 223) → (none)
- **run_rapiddns(domain)** (start 226, end 246) → (none)
- **run_certspotter(domain)** (start 249, end 270) → (none)
- **run_bufferover(domain)** (start 273, end 296) → (none)
- **run_anubis(domain)** (start 299, end 318) → (none)
- **run_hackertarget_api(domain)** (start 321, end 343) → (none)
- **run_dnsdumpster(domain)** (start 346, end 395) → (none)
- **run_virustotal(domain)** (start 402, end 431) → (none)
- **run_securitytrails(domain)** (start 434, end 458) → (none)
- **run_shodan(domain)** (start 461, end 498) → (none)
- **run_chaos(domain)** (start 501, end 535) → (none)
- **run_dnsx(subdomains)** (start 542, end 566) → (none)
- **print_report(tool_results)** (start 573, end 601) → (none)
- **print_unique_per_tool(tool_results)** (start 604, end 628) → (none)
- **main()** (start 653, end 744) → `print_report`, `print_unique_per_tool`, `run_dnsx`

## src/tests/xml_parser_test.py


### class TestXmlParser

- **setUp(self)** (start 44, end 46) → (none)
- **test_parse_xml_feed(self)** (start 48, end 55) → (none)
- **test_parse_job_from_item(self)** (start 57, end 66) → (none)
- **test_parse_jobs_from_response(self)** (start 68, end 88) → (none)
- **test_helpers(self)** (start 90, end 101) → (none)

## src/vpn/__init__.py


## src/vpn/diagnose_vpn.py

**Module-level:** `main`

- **test_config(config)** (start 31, end 75) → (none)
- **diagnose_results(all_results)** (start 78, end 120) → (none)
- **main()** (start 123, end 151) → `diagnose_results`, `test_config`

## src/vpn/rotation_coordinator.py


### class VPNRotationCoordinator

- **__init__(self, num_workers, rotate_fn, mark_bad_fn)** (start 16, end 26) → (none)
- **log_request(self, worker_id)** (start 28, end 32) → (none)
- **get_request_count(self, worker_id)** (start 34, end 37) → (none)
- **should_halt(self, worker_id)** (start 39, end 42) → (none)
- **request_shutdown(self)** (start 44, end 48) → (none)
- **is_shutdown_requested(self)** (start 50, end 53) → (none)
- **halt_and_wait(self, worker_id, reason)** (start 55, end 100) → (none)
- **mark_done(self, worker_id)** (start 102, end 128) → (none)
- **all_done(self)** (start 130, end 133) → (none)

## src/vpn/vpn.py


### class VPNClient

- **__new__(cls, wg_dir)** (start 19, end 24) → (none)
- **__init__(self, wg_dir)** (start 26, end 32) → (none)
- **_get_active_interfaces(self)** (start 34, end 45) → (none)
- **_check_interface_state(self, context)** (start 47, end 57) → `VPNClient._get_active_interfaces`
- **up(self, config_name)** (start 59, end 78) → `VPNClient._check_interface_state`
- **down(self)** (start 80, end 93) → `VPNClient._check_interface_state`
- **get_current(self)** (start 95, end 97) → (none)
- **list_configs(self)** (start 99, end 101) → (none)

## src/vpn/vpn_cooldown.py


### class VPNCooldownTracker

- **__init__(self, cooldown_seconds)** (start 19, end 28) → (none)
- **record_usage(self, config, ips)** (start 30, end 36) → (none)
- **mark_bad(self, config)** (start 38, end 42) → (none)
- **mark_burned(self, config, ips)** (start 44, end 50) → (none)
- **is_bad(self, config)** (start 52, end 55) → (none)
- **get_bad_vpns(self)** (start 57, end 60) → (none)
- **get_cooldown_remaining(self, config, ips)** (start 62, end 95) → (none)
- **is_available(self, config, ips)** (start 97, end 99) → `VPNCooldownTracker.get_cooldown_remaining`
- **get_next_available(self, configs, ips)** (start 101, end 128) → `VPNCooldownTracker.get_cooldown_remaining`, `VPNCooldownTracker.is_bad`
- **get_last_used(self, config, ips)** (start 130, end 149) → (none)
- **wait_and_get(self, configs, ips)** (start 151, end 164) → `VPNCooldownTracker.get_next_available`

## src/vpn/vpn_rotator.py


### class VPNRotator

- **__init__(self, batch_ips, vpn_configs, request_tracker: RequestTracker)** (start 20, end 29) → (none)
- **rotate(self)** (start 31, end 64) → (none)
- **mark_bad(self)** (start 66, end 69) → (none)
- **mark_burned(self)** (start 71, end 74) → (none)
- **get_current_config(self)** (start 76, end 78) → (none)

## src/vpn/vpn_runner.py

- **run_with_vpn_rotation(rows, process_row, vpn_configs, request_tracker: RequestTracker, max_workers, get_row_label)** (start 16, end 118) → (none)

## src/xml_parser.py

- **parse_xml_feed(xml_str: str) -> RSSData** (start 9, end 20) → (none)
- **get_job_detail_urls(items: list[JobPageRef]) -> list[JobDetailUrl]** (start 22, end 29) → (none)
- **get_job_id(url: str) -> JobId** (start 31, end 32) → (none)
- **get_vacancy_ids_from_xml_items(items: list[JobPageRef]) -> list[JobId]** (start 35, end 42) → (none)
- **parse_job_from_item(domain, item) -> JobPageRef | None** (start 44, end 60) → `get_job_id`
- **parse_jobs_from_response(domain, text) -> list[JobPageRef]** (start 62, end 76) → `parse_job_from_item`, `parse_xml_feed`
