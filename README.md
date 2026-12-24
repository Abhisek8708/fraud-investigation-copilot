# Fraud Investigation Copilot

[![CI](https://github.com/Abhisek8708/fraud-investigation-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhisek8708/fraud-investigation-copilot/actions/workflows/ci.yml)

**[Live demo](https://fraud-investigation-copilot-j873cqiri2mnidbyg4e3mv.streamlit.app/)** (offline mode on synthetic data; the free host sleeps when idle, so the first load can take a minute)

An agentic AI copilot that investigates card-fraud alerts. Four LangGraph agents gather evidence through an **MCP tool server**, assess the risk, draft an auditable case note and then **stop for a human decision**. Every tool call, verdict, token and rupee of LLM spend is logged.

Runs fully offline (rule-based reasoner, no API key) or with an LLM (Groq GPT-OSS 120B, an open-weight model, by default; any Groq model, OpenAI or Gemini by config).

![Investigation view](docs/images/investigation.png)

## Problem

A fraud model flags suspicious payments, but an analyst still spends 20-30 minutes per alert checking card history, looking for other cards on the same device, reading model reasons and writing a note. Queues grow, decisions vary between analysts and fraud rings are missed when alerts are reviewed one at a time.

The copilot does the evidence gathering and drafting in seconds, applies the same checklist to every case and leaves the decision to a person.

## How it works

![Architecture](docs/images/architecture.png)

| Step | What happens | LLM? |
| --- | --- | --- |
| 1. Triage | Reads the alert and payment, sets priority and whether a supervisor must approve | No |
| 2. Evidence | Calls 5 MCP tools: alert, transaction, card history, linked cards/devices, model reasons | No |
| 3. Risk assessor | Structured verdict: `block_card`, `monitor` or `close_genuine`, confidence, ring flag, key facts | Yes (or offline rules) |
| 4. Case writer | 80-140 word audit note, checked so every number exists in the evidence | Yes (or template) |
| 5. Human review | Workflow pauses (LangGraph `interrupt`); analyst or supervisor approves, edits or rejects | - |
| 6. Close | Case, decision, approver, tokens, cost and latency written; alert status updated | - |

Design choices are recorded in [docs/adr](docs/adr). Full design: [docs/architecture.md](docs/architecture.md).

## Quick start

```bash
git clone https://github.com/<your-username>/fraud-investigation-copilot.git
cd fraud-investigation-copilot
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
make setup        # pip install -e ".[dev]"
make data         # seeded database + model + alerts + golden set (about 10 seconds)
make run          # analyst console at http://localhost:8501
```

Without `make`: `pip install -e ".[dev]"`, `python -m copilot.cli data`, `streamlit run app/streamlit_app.py`.

**Docker:** `docker compose up --build`, then open http://localhost:8501.

**Use an LLM:** `cp .env.example .env`, set `LLM_PROVIDER=groq` and `GROQ_API_KEY=...` (free key at console.groq.com). Keys live only in `.env` or your host's secret store.

**CLI:**

```bash
python -m copilot.cli investigate A-0014              # run the agents, print verdict and note
python -m copilot.cli investigate A-0014 --approve    # approve as supervisor and close the case
python -m copilot.cli eval --min-accuracy 0.85        # golden-set evaluation
python -m copilot.mcp_server                          # MCP server on stdio for any MCP client
```

## Data

A seeded generator ([src/copilot/data/generate.py](src/copilot/data/generate.py)) builds one SQLite file: 400 customers, 600 cards, about 4,500 transactions over 30 days and 210 alerts. It plants patterns the agents must tell apart:

| Pattern | Label | What it looks like |
| --- | --- | --- |
| `ring` | fraud | Cards of different customers on one fresh device and (for 2 of 4 rings) a disposable email domain |
| `ato` | fraud | Account takeover: a burst of payments from a device the customer never used |
| `genuine_travel` | genuine | A customer abroad paying several times in an hour from their own phone |
| `genuine_high_value` | genuine | A large planned purchase, sometimes from a newly bought phone |
| `genuine` | genuine | Normal activity with noise: phone changes, travel, late nights, shared household devices |

Synthetic data keeps the repo shareable (the IEEE-CIS Kaggle data cannot be redistributed) and gives exact ground truth for evaluation. Labels sit in a `ground_truth` table that no agent tool reads.

The alerting model is a logistic regression on point-in-time features, so every alert reason is an exact additive contribution. On the later 10 days: PR-AUC 0.946, precision 0.72 and recall 0.98 at the 0.7 threshold ([reports/model_metrics.json](reports/model_metrics.json)). About 4 in 10 alerts are false positives, which is the work the copilot is there to sort out.

## Evaluation

Two labelled sets with known outcomes, same mix of patterns, no overlap:

- **Golden set**, 32 alerts ([eval/golden_set.json](eval/golden_set.json)): used while developing rules and prompts.
- **Holdout set**, 30 alerts ([eval/holdout_set.json](eval/holdout_set.json)): never used for tuning; checks that changes generalise.

CI evaluates the offline path on both on every push and fails below 85% (golden) or 80% (holdout) decision accuracy. The LLM path is evaluated by the manual `llm-eval` workflow (Actions → llm-eval → Run workflow), which reads the Groq key from a repository secret.

| Metric | Rules, golden | Rules, holdout | LLM v1 prompt, golden |
| --- | --- | --- | --- |
| Decision accuracy | 90.6% | 86.7% | 53.1% |
| Fraud recall (fraud sent to block) | 100% | 100% | 100% |
| False escalation (genuine blocked) | 0% | 14.3% | 25.0% |
| Genuine sent to monitor | 18.8% | 14.3% | 68.8% |
| Ring detection | 100% | 100% | 100% |
| Groundedness of case notes | 100% | 100% | 53.1%* |
| Cost for the whole set | 0 | 0 | US$0.023 |

Reports: [rules golden](reports/eval_report.md), [rules holdout](reports/eval_report_holdout.md), [LLM run 1](reports/eval_report_llm_run1_prompt_v1.md). LLM: `openai/gpt-oss-120b` on Groq, 0 fallbacks.

What the first LLM run showed, and what changed:

1. **The LLM caught every fraud case but was far too cautious with genuine customers.** It treated a foreign IP and several quick payments as risk even when `travel_pattern` showed a traveller on a known device, and treated a family's shared phone (`household_device`) as suspicious. The v2 prompt explains each derived signal and states the bank's decision policy (block / close / monitor).
2. **\*Most groundedness failures were a checker bug, not invented facts.** The model wrote "confidence 96%" where the evidence held 0.96. The check now accepts a known fraction written as a percentage; a test covers it. Notes that failed were replaced by the template note, so no unverified number reached the audit file.

Because the v2 prompt was written after seeing golden-set errors, its result must be confirmed on the holdout set before it is trusted. The first holdout run with v2 was not valid: Groq's free tier allows about 100 requests a day for this model, and 21 of 30 cases hit that limit and fell back to the rules. The evaluator now marks such runs invalid and the workflow fails on them; a clean holdout run is pending.

Why not RAGAS: RAGAS scores retrieval over documents. These agents retrieve database records through tools, so the metrics above test the decision, the evidence and the grounding instead.

## Token economics and FinOps

| | Per case (design budget) |
| --- | --- |
| LLM calls | 2 (assess, write); triage and evidence are plain code |
| Tokens | about 4,000 in and 700 out |
| Cost | about US$0.001 at roughly US$0.15 / 0.60 per million tokens (set your provider's real prices in `.env`) |

Controls: per-call output cap (`LLM_MAX_OUTPUT_TOKENS`), daily budget (`DAILY_BUDGET_USD`) that switches cases to the offline reasoner, tokens and cost stored per case and shown on the Metrics page.

## Enterprise controls

| Control | Implementation |
| --- | --- |
| Human in the loop | LangGraph `interrupt` before any write; state checkpointed in SQLite, so a paused case survives restarts |
| Role-based approval | Payments above `SUPERVISOR_AMOUNT_INR` need the supervisor role; denials are audited |
| Least privilege | Tools open SQLite with `mode=ro` and `query_only`; only the close step writes |
| Audit trail | `audit_log` row for triage, tool calls, verdict, note, denials and closure |
| PII | Card numbers masked to `**** 1234` in tools; emails and long digit runs masked before prompts |
| Prompt injection | Evidence passed as JSON inside `<evidence>` tags with an instruction to treat it as data |
| Validated outputs | Pydantic schemas via structured output; failures fall back to the offline reasoner and are flagged |
| Grounding | Numbers in LLM notes must exist in the evidence, otherwise the template note is used |
| Resilience | Timeouts, retries, provider fallback, budget fallback |

## Monitoring

The **Metrics & cost** page reads the database: cases closed, open alerts, agent time and tokens per case, LLM cost against the daily budget, approved vs rejected, fallback cases and the latest evaluation. Case history shows the full audit trail per case. On Streamlit Community Cloud, app logs cover crashes and restarts. See [docs/runbook.md](docs/runbook.md).

## Deploy (free)

1. Push the repo to GitHub.
2. On share.streamlit.io: New app, pick the repo, main file `app/streamlit_app.py`.
3. Optional: in the app's Settings, Secrets, add `LLM_PROVIDER = "groq"` and `GROQ_API_KEY = "..."`.
4. The database builds on first start. Free apps sleep when idle and take about a minute to wake.

The demo uses synthetic data only. Anyone with the link can use it; the daily budget keeps LLM spend capped.

## Project layout

```
src/copilot/
  data/generate.py, build.py   seeded data, alerts, golden set
  model/features.py, train.py  point-in-time features, logistic regression, reasons
  tools.py, mcp_server.py      read-only tools and their MCP server
  toolbox.py                   MCP (stdio) or direct transport
  agents/graph.py              LangGraph workflow with interrupt
  agents/signals.py            derived signals, offline reasoner and note
  agents/prompts.py, schemas.py
  llm.py, guardrails.py, audit.py, service.py, evaluation.py, cli.py
app/streamlit_app.py           analyst console
tests/                         13 tests: data, tools, MCP, workflow, RBAC, fallback, eval gate
eval/golden_set.json           golden cases (regenerated and diff-checked in CI)
docs/                          architecture, ADRs, runbook, interview walkthrough
```

## Limitations

Synthetic data is simpler than a bank's; demo roles are a selector, not sign-in; single instance, not load-tested. Roadmap: OAuth and PostgreSQL, live scores from a fraud model API, a policy-lookup agent with RAG (where RAGAS would apply), analyst feedback into prompts and the model.

## License

MIT
