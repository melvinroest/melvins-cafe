from src.db.client import query_to_polars

df = query_to_polars("""
    SELECT domain, job_id, job_url, title, pub_date, status_code_at_fetch, plain_text, applicationmethods_href
    FROM avature_job_details
""", infer_schema_length=100000)

df.write_parquet("vacancies.parquet")
