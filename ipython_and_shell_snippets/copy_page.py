import re
from IPython.display import display
import pyperclip  # pip install pyperclip if needed

raw_html = (
    query_to_polars("SELECT * FROM avature_job_details",
                    infer_schema_length=100000)
    .filter(pl.col("raw_html").is_not_null())
    .select("raw_html")
    .to_series()[1]
)

# Convert literal backslash-n/tab to real characters
raw_html = raw_html.replace("\\n", "\n").replace("\\t", "\t")

pyperclip.copy(raw_html)
