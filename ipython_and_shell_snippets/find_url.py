query_to_polars("""
SELECT domain, title, raw_html, fetched_at, status_code_at_fetch
FROM avature_job_details
WHERE job_url LIKE '%https://apply.deloitte.com/careers/JobDetail/Cyber-Oracle-Cloud-Security-Senior-Consultant/300662%'
""", infer_schema_length=100000)[0]

https: // apply.deloitte.com/careers/JobDetail/Cyber-Oracle-Cloud-Security-Senior-Consultant/300662

query_to_polars("""
SELECT domain, title, raw_html, fetched_at, status_code_at_fetch
FROM avature_job_details
WHERE raw_html IS NOT NULL
""", infer_schema_length=100000)
