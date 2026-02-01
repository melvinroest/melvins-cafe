# Next up zipfs_law.py

import re
import html
from html.parser import HTMLParser
from src.db.client import connection, query_to_polars


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"br"}:
            self.parts.append("\n")
        if tag in {
            "p",
            "div",
            "li",
            "section",
            "article",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "tr",
        }:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"p", "div", "li", "section", "article", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if data:
            self.parts.append(data)


def to_plain_text(snippet: str) -> str:
    parser = TextOnly()
    parser.feed(snippet)
    text = html.unescape("".join(parser.parts))
    text = text.replace("\r\n", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_plain_text(title: str, job_id: str, raw_html: str) -> str:
    raw_html = (
        (raw_html or "").replace("\\n", "\n").replace(
            "\\t", "\t").replace("\\/", "/")
    )

    m_body = re.search(r"<body[^>]*>(.*)</body>", raw_html, re.I | re.S)
    if m_body:
        body_html = m_body.group(1)
    else:
        body_html = re.sub(r"<head[^>]*>.*?</head>",
                           "", raw_html, flags=re.I | re.S)

    title_escaped = html.escape(title or "", quote=True)
    start_idx = body_html.find(title or "")
    if start_idx == -1:
        start_idx = body_html.find(title_escaped)
    if start_idx == -1:
        m = re.search(re.escape(title or ""), body_html, re.I)
        start_idx = m.start() if m else -1

    if start_idx == -1:
        return ""

    end_pattern = re.compile(
        rf"""href=["']([^"']*ApplicationMethods[^"']*?{
            re.escape(str(job_id))}[^"']*)["']""",
        re.I,
    )
    m_end = end_pattern.search(body_html, max(start_idx, 0))
    end_idx = m_end.start() if m_end else -1

    if end_idx == -1 or end_idx <= start_idx:
        return ""

    snippet = body_html[start_idx:end_idx]
    return to_plain_text(snippet)


# --- Fetch rows that need plain_text ---
rows = query_to_polars(
    """
    SELECT domain, job_id, title, raw_html
    FROM avature_job_details
    WHERE raw_html IS NOT NULL
    AND (plain_text IS NULL OR plain_text = '')
""",
    infer_schema_length=100000,
)

updates = []
for row in rows.iter_rows(named=True):
    text = extract_plain_text(row["title"], row["job_id"], row["raw_html"])
    updates.append((text, row["domain"], row["job_id"]))

# --- Write back ---
with connection() as conn:
    conn.executemany(
        """
        UPDATE avature_job_details
        SET plain_text = ?
        WHERE domain = ? AND job_id = ?
    """,
        updates,
    )
    conn.commit()

print(f"Updated {len(updates)} rows.")
