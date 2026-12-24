# Evaluation

`golden_set.json` holds 32 alerts with known outcomes (9 ring, 7 account takeover, 16 genuine), sampled with the seed when `make data` runs. CI regenerates it and fails if it changes unexpectedly.

`make eval` runs the copilot on each case against a temporary copy of the database and writes `reports/eval_report.json` and `reports/eval_report.md`. Set `LLM_PROVIDER` in `.env` to score the LLM path instead of the offline reasoner.
