# prev: put_html_into_plaintext_in_table.py
# next: create_wordclouds_for_vacancies.py

import re
from collections import Counter
from src.db.client import connection, query_to_polars

 # --- tokenization ---
 url_re = re.compile(r'https?://\S+|www\.\S+', re.I)
  token_re = re.compile(r"[A-Za-z][A-Za-z']+")

   def tokenize(text: str):
        text = url_re.sub(" ", text or "").lower()
        return token_re.findall(text)

    def counter_to_rows(counter: Counter):
        return [(word, count, i + 1) for i, (word, count) in enumerate(counter.most_common())]

    def populate_zipf_tables():
        rows = query_to_polars("""
          SELECT title, plain_text
          FROM avature_job_details
          WHERE plain_text IS NOT NULL
      """, infer_schema_length=100000)

        title_ctr = Counter()
        body_ctr = Counter()
        both_ctr = Counter()

        for row in rows.iter_rows(named=True):
            title = row["title"] or ""
            body_text = row["plain_text"] or ""

            if title:
                title_ctr.update(tokenize(title))
            if body_text:
                body_ctr.update(tokenize(body_text))
            if title or body_text:
                both_ctr.update(tokenize(f"{title} {body_text}"))

        title_rows = counter_to_rows(title_ctr)
        body_rows = counter_to_rows(body_ctr)
        both_rows = counter_to_rows(both_ctr)

        with connection() as conn:
            conn.execute("DELETE FROM zipf_title_words")
            conn.execute("DELETE FROM zipf_body_words")
            conn.execute("DELETE FROM zipf_both_words")

            conn.executemany(
                "INSERT INTO zipf_title_words (word, count, rank) VALUES (?, ?, ?)",
                title_rows
            )
            conn.executemany(
                "INSERT INTO zipf_body_words (word, count, rank) VALUES (?, ?, ?)",
                body_rows
            )
            conn.executemany(
                "INSERT INTO zipf_both_words (word, count, rank) VALUES (?, ?, ?)",
                both_rows
            )
            conn.commit()

        print("Zipf tables populated.")
        print(f"title words: {len(title_rows)}")
        print(f"body words:  {len(body_rows)}")
        print(f"both words:  {len(both_rows)}")

    # Run it
    populate_zipf_tables()

# Test it

# Top 20 words in body zipf
df = query_to_polars("""
    SELECT word, count, rank
    FROM zipf_body_words
    ORDER BY rank ASC
    LIMIT 20
""")
df

# Rare words (highest rank) in title zipf
df = query_to_polars("""
    SELECT word, count, rank
    FROM zipf_title_words
    ORDER BY rank DESC
    LIMIT 20
""")
df

# Compare counts for a specific word across tables
df = query_to_polars("""
    SELECT 'title' AS source, count, rank FROM zipf_title_words WHERE word = 'engineer'
    UNION ALL
    SELECT 'body'  AS source, count, rank FROM zipf_body_words  WHERE word = 'engineer'
    UNION ALL
    SELECT 'both'  AS source, count, rank FROM zipf_both_words  WHERE word = 'engineer'
""")
df

# Words that appear only once in body
df = query_to_polars("""
    SELECT word, count, rank
    FROM zipf_body_words
    WHERE count = 1
    ORDER BY rank ASC
    LIMIT 50
""")
df

# top 20 both words
df = query_to_polars("""
    SELECT word, count, rank
    FROM zipf_both_words
    ORDER BY rank ASC
    LIMIT 20
""")
df
