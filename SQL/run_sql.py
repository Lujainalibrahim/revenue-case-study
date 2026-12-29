"""Run the five SQL questions and print the answers. Run: python run_sql.py"""
from pathlib import Path

import duckdb

folder = Path(__file__).resolve().parent
con = duckdb.connect(str(folder.parent / "Clean data" / "wallet.duckdb"), read_only=True)
sql = (folder / "analysis.sql").read_text(encoding="utf-8")
for number, query in enumerate(duckdb.extract_statements(sql), start=1):
    print(f"\nQuestion {number}")
    print(con.execute(query).df().to_string(index=False))
