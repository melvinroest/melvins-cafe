import re
import html
 from html.parser import HTMLParser
  from src.db.client import connection, query_to_polars

   def extract_apply_href(title: str, job_id: str, raw_html: str) -> str | None:
        raw_html = (raw_html or "").replace(
            "\\n", "\n").replace("\\t", "\t").replace("\\/", "/")

        m_body = re.search(r"<body[^>]*>(.*)</body>", raw_html, re.I | re.S)
        if m_body:
            body_html = m_body.group(1)
        else:
            body_html = re.sub(
                r"<head[^>]*>.*?</head>", "", raw_html, flags=re.I | re.S)

        title_escaped = html.escape(title or "", quote=True)
        start_idx = body_html.find(title or "")
        if start_idx == -1:
            start_idx = body_html.find(title_escaped)
        if start_idx == -1:
            m = re.search(re.escape(title or ""), body_html, re.I)
            start_idx = m.start() if m else -1

        if start_idx == -1:
            return None

        end_pattern = re.compile(
            rf'''href=["']([^"']*ApplicationMethods[^"']*?{
                re.escape(str(job_id))}[^"']*)["']''',
            re.I
        )
        m_end = end_pattern.search(body_html, max(start_idx, 0))
        return m_end.group(1) if m_end else None

    rows = query_to_polars("""
      SELECT domain, job_id, title, raw_html
      FROM avature_job_details
      WHERE raw_html IS NOT NULL
        AND (applicationmethods_href IS NULL OR applicationmethods_href = '')
  """, infer_schema_length=100000)

    updates = []
    for row in rows.iter_rows(named=True):
        href = extract_apply_href(row["title"], row["job_id"], row["raw_html"])
        if href:
            updates.append((href, row["domain"], row["job_id"]))

    with connection() as conn:
        conn.executemany("""
          UPDATE avature_job_details
          SET applicationmethods_href = ?
          WHERE domain = ? AND job_id = ?
      """, updates)
        conn.commit()

    print(f"Updated {len(updates)} rows with applicationmethods_href.")
