import random
from pathlib import Path
from html.parser import HTMLParser
import re


class MetaBodyParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.in_body = False
        self.metas = []
        self.body_text = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        elif tag == "body":
            self.in_body = True
        elif tag == "meta" and self.in_head:
            self.metas.append({k.lower(): v for k, v in attrs})

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "body":
            self.in_body = False

    def handle_data(self, data):
        if self.in_body and data.strip():
            self.body_text.append(data)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


root = Path("/Users/melvinroest/Desktop/jobpages_200")
files = list(root.rglob("*.html"))

counts = {
    "og_description": 0,
    "meta_description": 0,
    "desc_in_body": 0,  # og or meta description found in body text
    "application_methods": 0,
}

for path in files:
    html = path.read_text(encoding="utf-8", errors="ignore")
    parser = MetaBodyParser()
    parser.feed(html)

    og_desc = None
    meta_desc = None
    for meta in parser.metas:
        if meta.get("property", "").lower() == "og:description" and meta.get("content"):
            og_desc = meta["content"]
        if meta.get("name", "").lower() == "description" and meta.get("content"):
            meta_desc = meta["content"]

    body_text = norm(" ".join(parser.body_text))

    if og_desc:
        counts["og_description"] += 1
    if meta_desc:
        counts["meta_description"] += 1

    desc = og_desc or meta_desc
    if desc and norm(desc) in body_text:
        counts["desc_in_body"] += 1

    if "/ApplicationMethods" in html:
        counts["application_methods"] += 1

print(f"Total HTML files: {len(files)}")
for k, v in counts.items():
    print(f"{k}: {v}")


og_description: 1157
meta_description: 1446
desc_in_body: 75
application_methods: 1061


class MetaBodyParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.in_body = False
        self.metas = []
        self.body_text = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        elif tag == "body":
            self.in_body = True
        elif tag == "meta" and self.in_head:
            self.metas.append({k.lower(): v for k, v in attrs})

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "body":
            self.in_body = False

    def handle_data(self, data):
        if self.in_body and data.strip():
            self.body_text.append(data)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


root = Path("/Users/melvinroest/Desktop/jobpages_200")

files = list(root.rglob("*.html"))
bad = []

for path in files:
    html = path.read_text(encoding="utf-8", errors="ignore")
    html = html.replace("\\/", "/")  # handle escaped slashes

    parser = MetaBodyParser()
    parser.feed(html)

    og_desc = None
    meta_desc = None
    for meta in parser.metas:
        if meta.get("property", "").lower() == "og:description" and meta.get("content"):
            og_desc = meta["content"]
        if meta.get("name", "").lower() == "description" and meta.get("content"):
            meta_desc = meta["content"]

    body_text = norm(" ".join(parser.body_text))

    has_og = og_desc is not None
    has_meta = meta_desc is not None
    desc = og_desc or meta_desc
    has_desc_in_body = bool(desc) and norm(desc) in body_text
    has_application_methods = re.search(
        r"/ApplicationMethods", html, re.I) is not None

    if not (has_og or has_meta or has_desc_in_body or has_application_methods):
        bad.append(path)

# first 5
print("First 5:")
for p in bad[:5]:
    print(p)

# or random 5 (uncomment)
# print("Random 5:")
# for p in random.sample(bad, min(5, len(bad))):
#     print(p)
