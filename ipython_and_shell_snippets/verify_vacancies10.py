import re
import html
import json
import polars as pl
from pathlib import Path
from html.parser import HTMLParser

rows = query_to_polars(
    """
    SELECT domain, job_id, job_url, title, pub_date, status_code_at_fetch, plain_text, applicationmethods_href
    FROM avature_job_details
    WHERE plain_text IS NOT NULL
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
    return s[:idx].count("\n") + 1


def load_wordcloud_map(source="both"):
    df = query_to_polars(
        f"""
        SELECT domain, job_id, word, zipf_count, zipf_rank
        FROM vacancy_wordcloud_words
        WHERE zipf_source = '{source}'
        ORDER BY zipf_rank DESC
    """,
        infer_schema_length=100000,
    )

    wc = {}
    for row in df.iter_rows(named=True):
        key = (row["domain"], row["job_id"])
        lst = wc.setdefault(key, [])
        lst.append(
            {
                "word": row["word"],
                "count": row["zipf_count"],
                "rank": row["zipf_rank"],
            }
        )
    return wc


def build_data_with_wordcloud(verified_vacs, wc_map):
    rows = verified_vacs.select(
        [
            "job_id",
            "title",
            "domain",
            "pub_date",
            "plain_text",
            "applicationmethods_href",
            "job_url",
        ]
    ).to_dicts()

    for r in rows:
        r["wordcloud_words"] = wc_map.get((r["domain"], r["job_id"]), [])

    return rows


def build_results_from_plaintext(rows_df):
    out = []
    for row in rows_df.iter_rows(named=True):
        out.append(
            {
                "domain": row["domain"],
                "job_id": row["job_id"],
                "job_url": row["job_url"],
                "title": row["title"],
                "pub_date": row["pub_date"],
                "status_code_at_fetch": row["status_code_at_fetch"],
                "plain_text": row["plain_text"],
                "applicationmethods_href": row.get("applicationmethods_href"),
            }
        )
    return out


results = build_results_from_plaintext(rows)
df = pl.DataFrame(results)

verified_vacs = df.filter(
    (pl.col("plain_text").is_not_null()) & (
        pl.col("plain_text").str.len_chars() > 0)
)


wc_map = load_wordcloud_map(source="both")
data = build_data_with_wordcloud(verified_vacs, wc_map)

data_json = json.dumps(data, ensure_ascii=True).replace(
    "</script>", "<\\/script>")

# language=html
html_doc = r"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Melvin's Cafe</title>
<style>
@import url("https://fonts.googleapis.com/css2?family=Fraunces:wght@600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap");
:root {
  --bg: #f8f3ea;
  --ink: #2a221c;
  --muted: #6b5d52;
  --card: #fffaf2;
  --accent: #f4b043;
  --accent-2: #40b228;
  --accent-3: #379ce0;
  --shadow: rgba(20, 18, 14, 0.12);
  --radius: 20px;
  --font-sans: "Plus Jakarta Sans", sans-serif;
  --font-serif: "Fraunces", serif;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: var(--font-sans);
  color: var(--ink);
  background:
    radial-gradient(900px 600px at 10% -10%, #ffe9c7 0%, transparent 60%),
    radial-gradient(900px 600px at 110% 10%, #d6f4ea 0%, transparent 55%),
    var(--bg);
  min-height: 100vh;
}
.wrap { max-width: 1200px; margin: 0 auto; padding: 28px 20px 70px; }
.hero {
  position: relative;
  padding: 28px 24px 30px;
  border-radius: 26px;
  background: linear-gradient(135deg, #fff2d7 0%, #e8fbf5 100%);
  box-shadow: 0 18px 40px rgba(23, 20, 16, 0.08);
  border: 1px solid rgba(0,0,0,0.05);
  margin-bottom: 22px;
  overflow: visible;
}
h1 { font-family: var(--font-serif); font-size: 36px; margin: 0 0 6px; }
.subtitle { margin: 0 0 16px; color: var(--muted); font-size: 14.5px; }

.toolbar { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }

.search-bar {
  position: relative;
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  flex: 1;
  min-width: 260px;
  padding: 8px 10px;
  border-radius: 14px;
  border: 1px solid #e1d5c8;
  background: #fffefb;
  box-shadow: inset 0 1px 3px rgba(0,0,0,0.05);
}

.search-input {
  border: none;
  outline: none;
  background: transparent;
  font-size: 14px;
  flex: 1;
  min-width: 180px;
}

  .mincount-input {
    width: 90px;
    border: none;
    outline: none;
    background: #fff7ea;
    border-radius: 999px;
    padding: 6px 10px;
    font-size: 12px;
    border: 1px solid #e2d5c6;
  }

  .mincount-info {
    font-size: 12px;
    color: var(--muted);
    background: #fff7ea;
    padding: 6px 10px;
    border-radius: 999px;
    border: 1px solid #efdfc6;
  }

.pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border-radius: 999px;
  font-size: 12px;
  border: 1px solid transparent;
}
.pill.include { background: #e7f6f1; color: #2e6d5b; border-color: #cbece2; }
.pill.exclude { background: #ffe1dc; color: #7f2c24; border-color: #f5c1b8; }
.pill button {
  border: none;
  background: transparent;
  cursor: pointer;
  color: inherit;
  font-size: 12px;
}

.suggestions {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  background: #fffdf8;
  border: 1px solid #e6d8c7;
  border-radius: 10px;
  max-height: 180px;
  overflow: auto;
  z-index: 999;
  box-shadow: 0 8px 20px rgba(0,0,0,0.08);
}
.suggestion { padding: 8px 10px; font-size: 13px; cursor: pointer; }
.suggestion:hover { background: #f7efe3; }

.count {
  font-size: 13px;
  color: var(--muted);
  background: #fff7ea;
  padding: 6px 10px;
  border-radius: 999px;
  border: 1px solid #efdfc6;
}

.sort, .modes { display: flex; gap: 6px; align-items: center; }
.sort-btn, .mode-btn, .apply-btn {
  border: 1px solid #e2d5c6;
  background: #fff7ea;
  color: #6b5d52;
  padding: 6px 10px;
  border-radius: 999px;
  font-size: 12px;
  cursor: pointer;
}
.sort-btn.active, .mode-btn.active {
  background: #2b5c4a;
  color: white;
  border-color: #2b5c4a;
}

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
  min-height: 180px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.card:hover { transform: translateY(-5px) rotate(-0.3deg); box-shadow: 0 18px 34px rgba(20, 18, 14, 0.2); }
.title { font-family: var(--font-serif); font-size: 18px; margin: 0; line-height: 1.2; }
.tags { display: flex; flex-wrap: wrap; gap: 6px; font-size: 11px; }
.tag { padding: 4px 8px; border-radius: 999px; background: #f6e9d7; color: #6a4a2d; }
.tag.alt { background: #e7f6f1; color: #2e6d5b; }
.tag.hot { background: #ffe1dc; color: #7f2c24; }
.domain { font-size: 14px; font-weight: 600; color: #2b5c4a; }
.date { font-size: 12px; color: var(--muted); }
.excerpt { font-size: 13px; color: #2b2520; line-height: 1.35; flex: 1; }
 .wc-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .wc-pill {
    font-size: 11px;
    background: #e7f4ff;
    color: #2b5c7a;
  }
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
  padding: 26px 28px 26px; position: relative;
}
.modal-card h2 { font-family: var(--font-serif); font-size: 24px; margin: 0 0 6px; }
.modal-meta { font-size: 13px; color: var(--muted); margin-bottom: 12px; }
  .modal-links {
    font-size: 12px;
    margin-bottom: 10px;
    display: grid;
    gap: 4px;
  }
  .modal-links a {
    color: #2b5c7a;
    text-decoration: underline;
    word-break: break-all;
  }
.modal-text {
  white-space: pre-wrap; line-height: 1.5; font-size: 14px;
  color: #231f1b; border-top: 1px solid #eee0cf; padding-top: 12px;
}
.actions { display: flex; gap: 10px; margin-top: 14px; }
.btn { display: inline-block; padding: 10px 14px; border-radius: 10px; border: none; font-weight: 600; text-decoration: none; cursor: pointer; }
.btn-primary { background: var(--accent-2); color: white; }
.btn-secondary { background: var(--accent-3); color: white; }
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

const MONTHS = { Jan:0,Feb:1,Mar:2,Apr:3,May:4,Jun:5,Jul:6,Aug:7,Sep:8,Oct:9,Nov:10,Dec:11 };

const parseDate = (s) => {
  if (!s) return -Infinity;
  const m = s.match(/(?:\w{3},\s*)?(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})\s+(\d{2}):(\d{2}):(\d{2})\s+([+-]\d{4})/);
  if (m) {
    const [, dd, mon, yyyy, hh, mm, ss, tz] = m;
    const month = MONTHS[mon] ?? 0;
    const utc = Date.UTC(+yyyy, month, +dd, +hh, +mm, +ss);
    const sign = tz.startsWith("-") ? -1 : 1;
    const offH = +tz.slice(1,3);
    const offM = +tz.slice(3,5);
    const offsetMinutes = sign * (offH * 60 + offM);
    return utc - offsetMinutes * 60000;
  }
  const fixed = s.replace(/([+-]\d{2})(\d{2})$/, "$1:$2").replace(/\sGMT$/, " +00:00");
  const ts = Date.parse(fixed);
  return isNaN(ts) ? -Infinity : ts;
};

const formatDate = (s) => {
  const ts = parseDate(s);
  if (!isFinite(ts)) return s || "";
  return new Date(ts).toLocaleDateString("en-GB", { day:"2-digit", month:"short", year:"numeric" });
};

const displayDomain = (d) => (d || "").replace(/\.avature\.net$/i, "");
const normalizeCompany = (d) => displayDomain(d).toLowerCase();

const allCompanies = Array.from(new Set(
  data.map(d => normalizeCompany(d.domain)).filter(Boolean)
)).sort();

const escapeRegExp = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  const tokenize = (q) => {
    const re = /(-?)"([^"]*)"|(\S+)/g;
    const tokens = [];
    let m;

    while ((m = re.exec(q)) !== null) {
      if (m[2] !== undefined) {
        const neg = m[1] === "-";
        const text = (neg ? "-" : "") + m[2];
        tokens.push({ text, quoted: true });
      } else if (m[3] !== undefined) {
        tokens.push({ text: m[3], quoted: false });
      }
    }

    return tokens;
  };

  const parseQuery = (q) => {
    const tokens = tokenize(q);
    const groups = [{ pos: [], neg: [] }];

    for (const t of tokens) {
      const raw = t.text;

      if (raw.toLowerCase() === "or" || raw === "||") {
        if (groups[groups.length - 1].pos.length || groups[groups.length - 1].neg.length) {
          groups.push({ pos: [], neg: [] });
        }
        continue;
      }

      let neg = false;
      let text = raw;
      if (text.startsWith("-") && text.length > 1) {
        neg = true;
        text = text.slice(1);
      }

      if (!text) continue;

      const tok = { text, quoted: t.quoted };
      if (neg) groups[groups.length - 1].neg.push(tok);
      else groups[groups.length - 1].pos.push(tok);
    }

    return groups.filter(g => g.pos.length || g.neg.length);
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

  const matchesQuery = (hay, q) => {
    const groups = parseQuery(q);
    if (groups.length === 0) return true;

    return groups.some(group =>
      group.pos.every(tok => matchesToken(hay, tok)) &&
      group.neg.every(tok => !matchesToken(hay, tok))
    );
  };

  const Cards = React.memo(function Cards({ items, onSelect, minCount }) {
  return (
    <div className="grid">
      {items.map((item) => {
        const excerpt = (item.plain_text || "").slice(0, 160);

        const rawWords = Array.isArray(item.wordcloud_words) ? item.wordcloud_words : [];
        const words = rawWords
          .map(w => (typeof w === "string" ? { word: w, count: 1, rank: 0 } : w))
          .filter(w => (w.count ?? 0) >= minCount)
          .sort((a, b) => (b.rank ?? 0) - (a.rank ?? 0))  // rarer first
          .slice(0, 5);

        return (
          <div className="card" key={`${item.job_id}-${item.domain}`} onClick={() => onSelect(item)}>
            <div className="tags">
              <span className="tag hot">ID {item.job_id}</span>
              <span className="tag alt">{displayDomain(item.domain)}</span>
            </div>
            <h3 className="title">{item.title || ""}</h3>
            <div className="domain">{displayDomain(item.domain)}</div>
            <div className="date">{formatDate(item.pub_date)}</div>

            {words.length > 0 && (
              <div className="wc-pills">
                {words.map((w, i) => (
                  <span className="wc-pill" key={`${w.word}-${i}`}>{w.word}</span>
                ))}
              </div>
            )}

            <div className="excerpt">
              {excerpt}{item.plain_text && item.plain_text.length > 160 ? "..." : ""}
            </div>
          </div>
        );
      })}
    </div>
  );
});

  function App() {
    const initialParams = React.useMemo(() => {
      const params = new URLSearchParams(window.location.search);
      const q = params.get("q") || "";
      const m = params.get("m") || "1";
      return { q, m };
    }, []);

    const initialMin = (() => {
      const n = parseInt(initialParams.m, 10);
      return Number.isFinite(n) && n > 0 ? n : 1;
    })();

    const [qInput, setQInput] = React.useState(initialParams.q);
    const [qApplied, setQApplied] = React.useState(initialParams.q);
    const [selected, setSelected] = React.useState(null);
    const [sortDir, setSortDir] = React.useState("desc");
    const [mode, setMode] = React.useState("all");

    const [minCountInput, setMinCountInput] = React.useState(String(initialMin));
    const [minCountApplied, setMinCountApplied] = React.useState(initialMin);

    const [includeCompanies, setIncludeCompanies] = React.useState([]);
    const [excludeCompanies, setExcludeCompanies] = React.useState([]);

    const updateUrl = (q, min) => {
      const params = new URLSearchParams(window.location.search);
      if (q) params.set("q", q); else params.delete("q");
      if (min) params.set("m", String(min)); else params.delete("m");
      const query = params.toString();
      const newUrl = window.location.pathname + (query ? "?" + query : "");
      window.history.replaceState({}, "", newUrl);
    };

    const lastToken = (() => {
      const m = qInput.match(/(\S+)$/);
      return m ? m[1] : "";
    })();

    const isExcludeToken = lastToken.startsWith("-");
    const tokenValue = isExcludeToken ? lastToken.slice(1) : lastToken;

    const suggestions = React.useMemo(() => {
      const t = tokenValue.trim().toLowerCase();
      if (!t) return [];
      return allCompanies.filter(c =>
        c.includes(t) &&
        !includeCompanies.includes(c) &&
        !excludeCompanies.includes(c)
      ).slice(0, 8);
    }, [tokenValue, includeCompanies, excludeCompanies]);

    const removeLastToken = (text) => {
      const parts = text.split(/\s+/);
      parts.pop();
      const base = parts.join(" ").trim();
      return base ? base + " " : "";
    };

    const addCompany = (name, isExclude) => {
      const n = name.toLowerCase().trim();
      if (!n) return;
      if (isExclude) {
        setIncludeCompanies(prev => prev.filter(x => x !== n));
        setExcludeCompanies(prev => prev.includes(n) ? prev : [...prev, n]);
      } else {
        setExcludeCompanies(prev => prev.filter(x => x !== n));
        setIncludeCompanies(prev => prev.includes(n) ? prev : [...prev, n]);
      }
      setQInput(removeLastToken(qInput));
    };

    const removeCompany = (name, isExclude) => {
      if (isExclude) {
        setExcludeCompanies(prev => prev.filter(x => x !== name));
      } else {
        setIncludeCompanies(prev => prev.filter(x => x !== name));
      }
    };

    const applySearch = () => {
      const q = qInput.trim();
      const n = parseInt(minCountInput, 10);
      const min = Number.isFinite(n) && n > 0 ? n : 1;
      setQApplied(q);
      setMinCountApplied(min);
      updateUrl(q, min);
    };

    const handleKey = (e) => {
      if (e.key !== "Enter") return;
      if (suggestions.length > 0) {
        addCompany(suggestions[0], isExcludeToken);
        e.preventDefault();
        return;
      }
      applySearch();
      e.preventDefault();
    };

    const filtered = React.useMemo(() => {
      const sorted = [...data].sort((a, b) => {
        const diff = parseDate(b.pub_date) - parseDate(a.pub_date);
        return sortDir === "desc" ? diff : -diff;
      });

      const searchText = qApplied.trim();

      return sorted.filter((item) => {
        const company = normalizeCompany(item.domain);

        if (includeCompanies.length > 0 && !includeCompanies.includes(company)) return false;
        if (excludeCompanies.includes(company)) return false;

        if (!searchText) return true;

        let hay;
        if (mode === "title") {
          hay = (item.title || "").toLowerCase();
        } else if (mode === "text") {
          hay = (item.plain_text || "").toLowerCase();
        } else {
          hay = [
            item.job_id,
            item.title,
            item.domain,
            item.pub_date,
            item.plain_text,
            item.applicationmethods_href
          ].map(v => (v ?? "").toString().toLowerCase()).join(" ");
        }

        return matchesQuery(hay, searchText.toLowerCase());
      });
    }, [qApplied, sortDir, mode, includeCompanies, excludeCompanies]);

    const wordCountAbove = React.useMemo(() => {
      const set = new Set();
      filtered.forEach(item => {
        const rawWords = Array.isArray(item.wordcloud_words) ? item.wordcloud_words : [];
        rawWords.forEach(w => {
          const word = typeof w === "string" ? w : w.word;
          const count = typeof w === "string" ? 1 : (w.count ?? 0);
          if (word && count >= minCountApplied) {
            set.add(word);
          }
        });
      });
      return set.size;
    }, [filtered, minCountApplied]);

    const vacancyUrl = selected ? normalizeUrl(selected.job_url, selected.domain) : null;
    const applyUrl = selected ? normalizeUrl(selected.applicationmethods_href, selected.domain) : null;

    return (
      <div className="wrap">
        <div className="hero">
          <h1>Melvin's Cafe</h1>
          <div className="subtitle">Find vacancies, brew a coffee, start a revolution ☕</div>

          <div className="toolbar">
            <div className="search-bar">
              {includeCompanies.map(c => (
                <span className="pill include" key={"i-" + c}>
                  + {c}
                  <button onClick={() => removeCompany(c, false)}>×</button>
                </span>
              ))}
              {excludeCompanies.map(c => (
                <span className="pill exclude" key={"e-" + c}>
                  - {c}
                  <button onClick={() => removeCompany(c, true)}>×</button>
                </span>
              ))}

              <input
                className="search-input"
                placeholder='Search… (AND / OR / "quoted phrase"). Type company or "-company"'
                value={qInput}
                onChange={(e) => setQInput(e.target.value)}
                onKeyDown={handleKey}
              />

              {suggestions.length > 0 && (
                <div className="suggestions">
                  {suggestions.map(s => (
                    <div className="suggestion" key={s} onClick={() => addCompany(s, isExcludeToken)}>
                      {s}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <input
              className="mincount-input"
              type="number"
              min="1"
              step="1"
              value={minCountInput}
              onChange={(e) => setMinCountInput(e.target.value)}
              title="Minimum global frequency for wordcloud words"
            />

            <div className="mincount-info">{wordCountAbove} words ≥ {minCountApplied}</div>

            <button className="apply-btn" onClick={applySearch}>Apply</button>

            <div className="modes">
              <button className={"mode-btn " + (mode === "all" ? "active" : "")} onClick={() => setMode("all")}>All</button>
              <button className={"mode-btn " + (mode === "title" ? "active" : "")} onClick={() => setMode("title")}>Title</button>
              <button className={"mode-btn " + (mode === "text" ? "active" : "")} onClick={() => setMode("text")}>Text</button>
            </div>

            <div className="sort">
              <button className={"sort-btn " + (sortDir === "desc" ? "active" : "")} onClick={() => setSortDir("desc")}>
                Newest
              </button>
              <button className={"sort-btn " + (sortDir === "asc" ? "active" : "")} onClick={() => setSortDir("asc")}>
                Oldest
              </button>
            </div>

            <div className="count">{filtered.length} results</div>
          </div>
        </div>

        <Cards items={filtered} onSelect={setSelected} minCount={minCountApplied} />

        <div className={"modal " + (selected ? "open" : "")} onClick={() => setSelected(null)}>
          {selected && (
            <div className="modal-card" onClick={(e) => e.stopPropagation()}>
              <button className="close" onClick={() => setSelected(null)}>×</button>
              <h2>{selected.title || ""}</h2>
              <div className="modal-meta">
                id: {selected.job_id} | from: {selected.domain} | at: {selected.pub_date || ""}
              </div>
              <div className="modal-links">
                {vacancyUrl && <a href={vacancyUrl} target="_blank" rel="noopener">{vacancyUrl}</a>}
                {applyUrl && <a href={applyUrl} target="_blank" rel="noopener">{applyUrl}</a>}
              </div>
              <div className="modal-text">{selected.plain_text || ""}</div>
              <div className="actions">
                {vacancyUrl ? (
                  <a className="btn btn-secondary" href={vacancyUrl} target="_blank" rel="noopener">Vacancy</a>
                ) : (
                  <span className="btn btn-ghost">No vacancy link</span>
                )}
                {applyUrl ? (
                  <a className="btn btn-primary" href={applyUrl} target="_blank" rel="noopener">Apply</a>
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
print(data[0]["job_url"], data[0]["applicationmethods_href"])
