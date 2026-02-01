# prev: zipf's law.py
# next: verfiy_vacancies9.py
import re
from collections import Counter
from src.db.client import connection, query_to_polars

# --- tokenization (same as zipf) ---
url_re = re.compile(r"https?://\S+|www\.\S+", re.I)


def tokenize(text: str):
    text = url_re.sub(" ", text or "").lower()
    return re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text, flags=re.UNICODE)


# --- load zipf_both_words into dict ---
zipf_df = query_to_polars(
    """
    SELECT id, word, count, rank
    FROM zipf_both_words
"""
)
zipf_map = {
    row["word"]: (row["id"], row["count"], row["rank"])
    for row in zipf_df.iter_rows(named=True)
}

# --- load vacancy text ---
rows = query_to_polars(
    """
    SELECT domain, job_id, title, plain_text
    FROM avature_job_details
    WHERE plain_text IS NOT NULL
""",
    infer_schema_length=100000,
)

inserts = []

for row in rows.iter_rows(named=True):
    domain = row["domain"]
    job_id = row["job_id"]
    title = row["title"] or ""
    body = row["plain_text"] or ""

    tokens = set(tokenize(f"{title} {body}"))
    candidates = []

    for w in tokens:
        if w in zipf_map:
            zid, zcount, zrank = zipf_map[w]
            candidates.append((zrank, w, zid, zcount))

    # pick 5 rarest (highest rank)
    candidates.sort(key=lambda x: x[0], reverse=True)
    # top5 = candidates[:5]

    for zrank, w, zid, zcount in candidates:  # dump it all in
        inserts.append((domain, job_id, "both", w, zid, zcount, zrank))

# --- write to DB ---
with connection() as conn:
    conn.execute(
        "DELETE FROM vacancy_wordcloud_words WHERE zipf_source = 'both'")
    conn.executemany(
        """
        INSERT OR REPLACE INTO vacancy_wordcloud_words
        (domain, job_id, zipf_source, word, zipf_word_id, zipf_count, zipf_rank)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        inserts,
    )
    conn.commit()

# example queries

# 1) Show 10 wordcloud rows
df = query_to_polars(
    """
    SELECT domain, job_id, word, zipf_rank, zipf_count
    FROM vacancy_wordcloud_words
    ORDER BY zipf_rank DESC
    LIMIT 10
"""
)
df

# 2) Words for one vacancy
df = query_to_polars(
    """
    SELECT word, zipf_rank, zipf_count
    FROM vacancy_wordcloud_words
    WHERE domain = 'example.avature.net' AND job_id = 12345
    ORDER BY zipf_rank DESC
"""
)
df

# 3) Count how many words per vacancy (should be 5)
df = query_to_polars(
    """
    SELECT domain, job_id, COUNT(*) AS n
    FROM vacancy_wordcloud_words
    WHERE zipf_source = 'both'
    GROUP BY domain, job_id
    ORDER BY n DESC
    LIMIT 10
"""
)
df

# 4) Most common “rare” words across all vacancies
df = query_to_polars(
    """
    SELECT word, COUNT(*) AS uses
    FROM vacancy_wordcloud_words
    WHERE zipf_source = 'both'
    GROUP BY word
    ORDER BY uses DESC
    LIMIT 20
"""
)
df

# 5) Join with job titles
df = query_to_polars(
    """
    SELECT w.domain, w.job_id, d.title, w.word, w.zipf_rank
    FROM vacancy_wordcloud_words w
    JOIN avature_job_details d
    ON d.domain = w.domain AND d.job_id = w.job_id
    WHERE w.zipf_source = 'both'
    ORDER BY w.zipf_rank DESC
    LIMIT 20
"""
)
df
