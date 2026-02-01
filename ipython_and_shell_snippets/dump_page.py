from pathlib import Path

# raw_html = (
#     query_to_polars("SELECT * FROM avature_job_details", infer_schema_length=100000)
#     .filter(pl.col("raw_html").is_not_null())
#     .select("raw_html")
#     .to_series()[1]
# )

raw_html = query_to_polars(
    """
SELECT domain, title, raw_html, fetched_at, status_code_at_fetch
FROM avature_job_details
WHERE job_url LIKE '%https://apply.deloitte.com/careers/JobDetail/Cyber-Oracle-Cloud-Security-Senior-Consultant/300662%'
""",
    infer_schema_length=100000,
)[0].select("raw_html")["raw_html"][0]

# Convert literal backslash-n/tab to real characters
raw_html = raw_html.replace("\\n", "\n").replace("\\t", "\t")

Path("~/Desktop/test.html").expanduser().write_text(raw_html, encoding="utf-8")
