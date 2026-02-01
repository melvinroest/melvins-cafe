from pathlib import Path
import re
import polars as pl

out_dir = Path("~/Desktop/jobpages_200").expanduser()
out_dir.mkdir(parents=True, exist_ok=True)

rows = query_to_polars(
    """
    SELECT domain, job_id, job_url, raw_html
    FROM avature_job_details
    WHERE raw_html IS NOT NULL
""",
    infer_schema_length=100000,
)


def safe_name(s: str) -> str:
    s = s or "unknown"
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", s)
    return s.strip("._-") or "unknown"


for i, row in enumerate(rows.iter_rows(named=True), 1):
    domain = safe_name(row["domain"])
    job_id = safe_name(str(row["job_id"]))
    filename = f"{domain}__{job_id}.html"

    html = row["raw_html"]
    html = html.replace("\\n", "\n").replace("\\t", "\t")

    (out_dir / filename).write_text(html, encoding="utf-8")
