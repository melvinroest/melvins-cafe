from pathlib import Path
import json
import re
import html
import polars as pl
from html.parser import HTMLParser

rows = query_to_polars(
    """
    SELECT domain, job_id, job_url, title, pub_date, status_code_at_fetch, raw_html
    FROM avature_job_details
    WHERE raw_html IS NOT NULL
""",
    infer_schema_length=100000,
)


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


def find_line(s: str, idx: int) -> int:
    if idx < 0:
        return -1
    return s[:idx].count("\n") + 1  # 1-based


results = []

for row in rows.iter_rows(named=True):
    job_id = str(row["job_id"])
    title = row["title"] or ""
    raw_html = (
        (row["raw_html"] or "")
        .replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace("\\/", "/")
    )

    # body-only
    m_body = re.search(r"<body[^>]*>(.*)</body>", raw_html, re.I | re.S)
    if m_body:
        body_html = m_body.group(1)
        body_line = find_line(raw_html, m_body.start())
    else:
        body_html = re.sub(r"<head[^>]*>.*?</head>",
                           "", raw_html, flags=re.I | re.S)
        body_line = -1

    # title in body
    title_escaped = html.escape(title, quote=True)
    start_idx = body_html.find(title)
    if start_idx == -1:
        start_idx = body_html.find(title_escaped)
    if start_idx == -1:
        m = re.search(re.escape(title), body_html, re.I)
        start_idx = m.start() if m else -1

    title_line = find_line(body_html, start_idx)

    # ApplicationMethods href capture where job_id is AFTER ApplicationMethods
    end_pattern = re.compile(
        rf"""href=["']([^"']*ApplicationMethods[^"']*?{
            re.escape(job_id)}[^"']*)["']""",
        re.I,
    )
    m_end = end_pattern.search(body_html, max(start_idx, 0))
    end_idx = m_end.start() if m_end else -1
    app_href = m_end.group(1) if m_end else None

    m_end = end_pattern.search(body_html, max(start_idx, 0))
    end_idx = m_end.start() if m_end else -1
    app_href = m_end.group(1) if m_end else None

    has_title = start_idx != -1
    has_app = end_idx != -1
    both_present = has_title and has_app and end_idx > start_idx
    between_len = (end_idx - start_idx) if both_present else -1

    snippet = body_html[start_idx:end_idx] if both_present else ""
    plain_text = to_plain_text(snippet) if both_present else ""

    results.append(
        {
            "domain": row["domain"],
            "job_id": row["job_id"],
            "job_url": row["job_url"],
            "title": row["title"],
            "pub_date": row["pub_date"],
            "status_code_at_fetch": row["status_code_at_fetch"],
            # your computed fields:
            "body_line": body_line,  # line of <body> start in raw_html
            # line of title in body_html (or -1)
            "title_line": title_line,
            "has_title": has_title,
            "has_applicationmethods": has_app,
            "both_present": both_present,
            "between_len": between_len,
            "applicationmethods_href": app_href,
            "plain_text": plain_text,
        }
    )

df = pl.DataFrame(results)
print(df.head(20))

# aggregate: how many conform
conform_count = df.filter(pl.col("both_present")).height
not_conform_count = len(df) - conform_count
print("conform_count =", conform_count)
print("not_conform_count =", not_conform_count)

verified_vacs = df.filter(
    (pl.col("applicationmethods_href").is_not_null())
    & (pl.col("has_title") == True)
    & (pl.col("plain_text").is_not_null())
    & (pl.col("plain_text").str.len_chars() > 0)
)

# ------------------------------------------------------------
# ------------------------------------------------------------
# ------------------------------------------------------------


data = verified_vacs.select(
    [
        "job_id",
        "title",
        "domain",
        "pub_date",
        "plain_text",
        "applicationmethods_href",
    ]
).to_dicts()

data_json = json.dumps(data, ensure_ascii=True).replace(
    "</script>", "<\\/script>")

html_doc = r"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Melvin's Cafe</title>
<style>
:root {
    --bg: #f6f2ea;
    --ink: #1c1a17;
    --muted: #6b625b;
    --card: #fffaf2;
    --accent: #c47b45;
    --shadow: rgba(20, 18, 14, 0.18);
    --radius: 18px;
    --font-sans: "Avenir Next", "Gill Sans", "Trebuchet MS", sans-serif;
    --font-serif: "Palatino", "Book Antiqua", "Georgia", serif;
}
* { box-sizing: border-box; }
body {
    margin: 0;
    font-family: var(--font-sans);
    color: var(--ink);
    background: radial-gradient(1200px 800px at 10% -10%, #fdf4e3 0%, transparent 60%),
                radial-gradient(900px 600px at 110% 10%, #e8f1ee 0%, transparent 55%),
                var(--bg);
    min-height: 100vh;
}
.wrap { max-width: 1200px; margin: 0 auto; padding: 28px 20px 60px; }
h1 { font-family: var(--font-serif); font-size: 30px; margin: 6px 0 4px; }
h2 { font-weight: normal; color: #6b625b; margin: 0 0 16px; font-size: 14px; }
.toolbar { display: flex; gap: 12px; align-items: center; margin-bottom: 18px; }
.search {
    flex: 1; padding: 10px 12px; border-radius: 10px;
    border: 1px solid #d9d2c8; background: #fffdf7; font-size: 14px;
}
.count { font-size: 13px; color: var(--muted); }
.grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 18px; }
@media (max-width: 1100px) { .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) { .grid { grid-template-columns: 1fr; } }
.card {
    background: var(--card);
    border: 1px solid rgba(0,0,0,0.06);
    border-radius: var(--radius);
    padding: 16px 16px 14px;
    box-shadow: 0 10px 24px var(--shadow);
    cursor: pointer;
    transition: transform 160ms ease, box-shadow 160ms ease;
    min-height: 170px;
    display: flex;
    flex-direction: column;
    gap: 10px;
}
.card:hover { transform: translateY(-4px); box-shadow: 0 16px 30px rgba(20, 18, 14, 0.22); }
.card h3 { font-family: var(--font-serif); font-size: 17px; margin: 0; line-height: 1.2; }
.meta { font-size: 12px; color: var(--muted); line-height: 1.4; }
.badge { display: inline-block; font-size: 11px; padding: 4px 8px; border-radius: 999px; background: #efe4d6; color: #6f4b2a; margin-right: 6px; }
.excerpt { font-size: 13px; color: #2b2520; line-height: 1.35; flex: 1; }

.modal {
    position: fixed; inset: 0;
    background: rgba(15, 12, 10, 0.58);
    display: none; align-items: center; justify-content: center;
    padding: 24px; z-index: 999;
}
.modal.open { display: flex; animation: fadeIn 160ms ease; }
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
.modal-card {
    background: #fffdf8; max-width: 860px; width: 100%; max-height: 85vh; overflow: auto;
    border-radius: 22px; box-shadow: 0 24px 60px rgba(0,0,0,0.25);
    padding: 24px 26px 26px; position: relative;
}
.modal-card h2 { font-family: var(--font-serif); margin: 0 0 8px; }
.modal-meta { font-size: 13px; color: var(--muted); margin-bottom: 12px; }
.modal-text {
    white-space: pre-wrap; line-height: 1.45; font-size: 14px;
    color: #231f1b; border-top: 1px solid #eee0cf; padding-top: 12px;
}
.actions { display: flex; gap: 10px; margin-top: 14px; }
.btn { display: inline-block; padding: 10px 14px; border-radius: 10px; border: none; font-weight: 600; text-decoration: none; cursor: pointer; }
.btn-primary { background: var(--accent); color: white; }
.btn-ghost { background: #f1ede6; color: #4a423b; }
.close { position: absolute; top: 14px; right: 16px; border: none; background: transparent; font-size: 22px; cursor: pointer; color: #6e635b; }
</style>
</head>
<body>
<div id="root"></div>

<script id="data" type="application/json">__DATA__</script>
<script src="https://unpkg.com/react@18/umd/react.development.js" crossorigin></script>
<script src="https://unpkg.com/react-dom@18/umd/react-dom.development.js" crossorigin></script>
<script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>

<script type="text/babel">
    const data = JSON.parse(document.getElementById("data").textContent);

    const normalizeUrl = (href, domain) => {
    if (!href) return null;
    if (href.startsWith("http://") || href.startsWith("https://")) return href;
    if (href.startsWith("//")) return "https:" + href;
    if (href.startsWith("/")) return "https://" + domain + href;
    return "https://" + href;
    };

    const parseDate = (s) => {
    if (!s) return -Infinity;
    const fixed = s
        .replace(/([+-]\d{2})(\d{2})$/, "$1:$2")  // +0000 -> +00:00
        .replace(/\sGMT$/, " +00:00");
    const ts = Date.parse(fixed);
    return isNaN(ts) ? -Infinity : ts;
    };

    const escapeRegExp = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

    const tokenize = (q) => {
    const re = /"([^"]*)"|(\S+)/g;
    const tokens = [];
    let m;
    while ((m = re.exec(q)) !== null) {
        if (m[1] !== undefined) tokens.push({ text: m[1], quoted: true });
        else tokens.push({ text: m[2], quoted: false });
    }
    return tokens;
    };

    const parseQuery = (q) => {
    const tokens = tokenize(q);
    const groups = [[]];
    for (const t of tokens) {
        if (t.text.toLowerCase() === "or" || t.text === "||") {
        if (groups[groups.length - 1].length) groups.push([]);
        continue;
        }
        groups[groups.length - 1].push(t);
    }
    return groups.filter(g => g.length);
    };

    const matchesToken = (hay, tok) => {
    const text = tok.text.toLowerCase();
    if (!text) return true;

    const isWord = /^[a-z0-9_]+$/i.test(text);
    if (tok.quoted && isWord) {
        const re = new RegExp("\\b" + escapeRegExp(text) + "\\b", "i");
        return re.test(hay);
    }
    if (tok.quoted) return hay.includes(text);

    if (isWord) {
        const re = new RegExp("\\b" + escapeRegExp(text) + "\\b", "i");
        return re.test(hay);
    }
    return hay.includes(text);
    };

    const matchesQuery = (item, q) => {
    const groups = parseQuery(q);
    if (groups.length === 0) return true;

    const hay = [
        item.job_id,
        item.title,
        item.domain,
        item.pub_date,
        item.plain_text,
        item.applicationmethods_href
    ].map(v => (v ?? "").toString().toLowerCase()).join(" ");

    return groups.some(group =>
        group.every(tok => matchesToken(hay, tok))
    );
    };

    function App() {
    const [q, setQ] = React.useState("");
    const [selected, setSelected] = React.useState(null);

    const filtered = React.useMemo(() => {
        const sorted = [...data].sort((a, b) => {
        return parseDate(b.pub_date) - parseDate(a.pub_date);
        });

        const s = q.trim();
        if (!s) return sorted;
        return sorted.filter(d => matchesQuery(d, s));
    }, [q]);

    return (
        <div className="wrap">
        <h1>Melvin's Cafe</h1>
        <h2>Find vacancies, brew a coffee, start a revolution!</h2>
        <div className="toolbar">
            <input
            className="search"
            placeholder='Search everything… (AND / OR / "quoted phrase")'
            value={q}
            onChange={(e) => setQ(e.target.value)}
            />
            <div className="count">{filtered.length} results</div>
        </div>

        <div className="grid">
            {filtered.map((item) => {
            const excerpt = (item.plain_text || "").slice(0, 160);
            return (
                <div className="card" key={`${item.job_id}-${item.domain}`} onClick={() => setSelected(item)}>
                <div className="badge">{item.job_id}</div>
                <h3>{item.title || ""}</h3>
                <div className="meta">{item.domain || ""} • {item.pub_date || ""}</div>
                <div className="excerpt">{excerpt}{item.plain_text && item.plain_text.length > 160 ? "..." : ""}</div>
                </div>
            );
            })}
        </div>

        <div className={"modal " + (selected ? "open" : "")} onClick={() => setSelected(null)}>
            {selected && (
            <div className="modal-card" onClick={(e) => e.stopPropagation()}>
                <button className="close" onClick={() => setSelected(null)}>×</button>
                <h2>{selected.title || ""}</h2>
                <div className="modal-meta">
                id: {selected.job_id} | from: {selected.domain} | at: {selected.pub_date || ""}
                </div>
                <div className="modal-text">{selected.plain_text || ""}</div>
                <div className="actions">
                {normalizeUrl(selected.applicationmethods_href, selected.domain) ? (
                    <a
                    className="btn btn-primary"
                    href={normalizeUrl(selected.applicationmethods_href, selected.domain)}
                    target="_blank"
                    rel="noopener"
                    >
                    Apply
                    </a>
                ) : (
                    <span className="btn btn-ghost">No apply link</span>
                )}
                <button className="btn btn-ghost" onClick={() => setSelected(null)}>Close</button>
                </div>
            </div>
            )}
        </div>
        </div>
    );
    }

    ReactDOM.createRoot(document.getElementById("root")).render(<App />);
</script>
</body>
</html>
"""

html_doc = html_doc.replace("__DATA__", data_json)
out_path = Path("~/Desktop/vacancies.html").expanduser()
out_path.write_text(html_doc, encoding="utf-8")
print(out_path)
