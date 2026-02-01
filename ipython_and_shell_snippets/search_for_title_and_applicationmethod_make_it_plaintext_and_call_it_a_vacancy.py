import re
import html
from html.parser import HTMLParser
from pathlib import Path

row = query_to_polars(
    """
    SELECT title, job_id, raw_html
    FROM avature_job_details
    WHERE job_id = 1356
""",
    infer_schema_length=100000,
).row(0, named=True)

title = row["title"]
job_id = str(row["job_id"])
raw_html = row["raw_html"] or ""
raw_html = raw_html.replace("\\n", "\n").replace(
    "\\t", "\t").replace("\\/", "/")

# --- body-only HTML ---
m_body = re.search(r"<body[^>]*>(.*)</body>", raw_html, re.I | re.S)
if m_body:
    body_html = m_body.group(1)
else:
    # fallback: remove head block if body is missing
    body_html = re.sub(r"<head[^>]*>.*?</head>", "",
                       raw_html, flags=re.I | re.S)

# --- find title start in body HTML ---
title_escaped = html.escape(title, quote=True)

start_idx = body_html.find(title)
if start_idx == -1:
    start_idx = body_html.find(title_escaped)
if start_idx == -1:
    m = re.search(re.escape(title), body_html, re.I)
    start_idx = m.start() if m else -1

# --- find end at ApplicationMethods + jobId in body HTML ---
end_pattern = re.compile(
    rf"ApplicationMethods[^\"'>]*jobId={re.escape(job_id)}", re.I)
m_end = end_pattern.search(body_html, max(start_idx, 0))
end_idx = m_end.start() if m_end else -1

if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
    raise RuntimeError(
        f"Could not find bounds in body. start={
            start_idx}, end={end_idx}"
    )

snippet = body_html[start_idx:end_idx]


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


parser = TextOnly()
parser.feed(snippet)

text = html.unescape("".join(parser.parts))
text = text.replace("\r\n", "\n")

# collapse spaces/tabs inside lines, keep newlines
text = re.sub(r"[ \t]+", " ", text)
text = "\n".join(line.strip() for line in text.splitlines())
text = re.sub(r"\n{3,}", "\n\n", text).strip()

print(text)
Path("~/Desktop/snippet.txt").expanduser().write_text(text, encoding="utf-8")
