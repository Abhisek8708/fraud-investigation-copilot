"""Export every table of the demo database to data/csv/ for inspection or sharing."""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

root = Path(__file__).resolve().parents[1]
db = root / "data" / "copilot.db"
if not db.exists():
    sys.exit("data/copilot.db not found: run `make data` first")
out = root / "data" / "csv"
out.mkdir(exist_ok=True)
con = sqlite3.connect(db)
for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
    pd.read_sql(f"SELECT * FROM {name}", con).to_csv(out / f"{name}.csv", index=False)
    print("wrote", out / f"{name}.csv")
