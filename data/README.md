# Data

`make data` creates `copilot.db` here (git-ignored). It is rebuilt identically from `COPILOT_SEED` (default 42).

| Table | Rows (seed 42) |
| --- | --- |
| customers | 400 |
| cards | 600 |
| transactions | about 4,500 |
| alerts | 210 |
| ground_truth | one label per transaction (used only for training and evaluation) |

`data/sample/` holds small CSV extracts (300 transactions, 50 alerts, all merchants) for browsing on GitHub.

To share a snapshot of the data as CSV: `python scripts/export_csv.py` writes every table to `data/csv/`.
