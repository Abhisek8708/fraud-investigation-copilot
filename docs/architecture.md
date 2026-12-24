# Architecture

![Architecture](images/architecture.png)

## Components

| Component | Module | Responsibility |
| --- | --- | --- |
| Analyst console | `app/streamlit_app.py` | Alert queue, live investigation, approve/edit/reject, case history, metrics |
| Service | `copilot/service.py` | Starts and resumes workflows, enforces the supervisor rule |
| Workflow | `copilot/agents/graph.py` | LangGraph `StateGraph`: triage, evidence, assess, write, human_review, close |
| Checkpointer | `langgraph-checkpoint-sqlite` | Persists each case's state so a paused review survives restarts |
| Tool server | `copilot/mcp_server.py` | FastMCP server over stdio exposing 5 read-only tools |
| Toolbox | `copilot/toolbox.py` | MCP client session per investigation, or direct calls for speed |
| Tools | `copilot/tools.py` | SQL over a read-only engine; masks card numbers |
| LLM | `copilot/llm.py` | Provider factory, structured output, token and cost accounting |
| Guardrails | `copilot/guardrails.py` | PII masking, evidence as data block, groundedness check |
| Offline reasoner | `copilot/agents/signals.py` | Deterministic signals, verdict and note when no LLM is used |
| Audit | `copilot/audit.py` | Append-only audit rows, daily spend |
| Data | `copilot/data`, `copilot/model` | Generator, features, model, alerts, golden set |

## Request flow

1. Analyst picks an alert; `service.investigate` marks it `in_review` and opens an MCP session.
2. The graph streams node updates to the UI. Triage and evidence only call tools.
3. Assess and write call the LLM with evidence wrapped as data; outputs are Pydantic-validated.
4. At `human_review` the graph calls `interrupt()` and the checkpoint is saved. Nothing is written to `cases` yet.
5. `service.decide` checks the role rule, then resumes with `Command(resume=decision)`.
6. `close` writes the case and audit rows and updates the alert status.

## State

`CaseState` carries the alert id, triage, evidence, derived signals, verdict, note, tool calls, usage records, errors, mode (`offline`, `llm`, `fallback`) and the decision.

## Data model

`customers`, `cards`, `devices`, `merchants`, `transactions`, `ground_truth` (labels, never read by tools), `alerts`, `cases`, `audit_log`. Schema in `copilot/db.py`.

## Failure handling

| Failure | Behaviour |
| --- | --- |
| LLM error, timeout or invalid output | Offline verdict or note used, `mode=fallback`, error recorded |
| Note contains numbers not in evidence | Template note used, flagged in errors |
| Daily budget reached | Case runs offline from triage onward |
| Approval without the required role | `PermissionError`, `approval_denied` audit row, case stays open |
| Unknown alert or record | Tool raises `ToolError`, surfaced to the caller |

## Production path

Same container on Azure Container Apps or AWS ECS; PostgreSQL instead of SQLite (SQLAlchemy engine, no query changes beyond the URL); keys in Key Vault or Secrets Manager; OAuth in front of the console; MCP server as its own service over streamable HTTP.
