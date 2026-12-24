# Runbook

| Situation | Check | Action |
| --- | --- | --- |
| LLM spend rising | Metrics page: LLM cost vs daily budget | Lower `DAILY_BUDGET_USD` or switch low-risk alerts to a smaller `LLM_MODEL` |
| Many `fallback` cases | Metrics page: processing mode; case audit trail errors | Check provider status and API key; cases still complete offline |
| Evaluation fails in CI | `reports/eval_report.md` misclassified table | Review the cases, fix signals or prompts, re-run `make eval` |
| Supervisor approvals piling up | Alert queue status `in_review` | Adjust `SUPERVISOR_AMOUNT_INR` with the fraud policy owner |
| Demo data messy after many clicks | Case history | `make data` rebuilds the seeded database |
| App down on Streamlit Cloud | App logs in the Streamlit Cloud dashboard | Reboot the app; the database rebuilds on start |
| Golden set check fails in CI | `git diff eval/golden_set.json` | Generator or model changed: review, then commit the new golden set deliberately |

## Key metrics

Cases closed per day, open alerts, agent time per case, tokens and cost per case, approval and rejection rates, fallback rate, golden-set decision accuracy and fraud recall.

## Releasing

Work on `feature/*` branches, open a pull request into `develop`, CI must pass (lint, tests, evaluation gate, Docker build). Merge `develop` into `main` to release; tag `vX.Y.Z` and update `CHANGELOG.md`.
