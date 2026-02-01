import re
from bs4 import BeautifulSoup
import pyperclip

raw_html = (
    query_to_polars("SELECT * FROM avature_job_details",
                    infer_schema_length=100000)
    .filter(pl.col("raw_html").is_not_null())
    .select("raw_html")
    .to_series()[1]
)

# Convert literal backslash-n/tab to real characters
raw_html = raw_html.replace("\\n", "\n").replace("\\t", "\t")

# HTML -> text
soup = BeautifulSoup(raw_html, "lxml")
for tag in soup(["script", "style", "noscript"]):
    tag.decompose()

text = soup.get_text(separator="\n")

# Clean up whitespace
text = re.sub(r"[ \t]+", " ", text)
text = re.sub(r"\n{3,}", "\n\n", text).strip()

pyperclip.copy(text)
