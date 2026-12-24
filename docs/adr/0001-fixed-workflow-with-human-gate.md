# ADR 0001: Fixed LangGraph workflow with a human approval gate

**Status:** accepted

## Context
Fraud decisions block customers' cards and are reviewed by auditors. A free-roaming ReAct agent picks its own tools and order, which makes cost, latency and the audit trail unpredictable.

## Decision
Use a fixed `StateGraph`: triage, evidence, assess, write, human_review, close. Tools are called by code in a set order; the LLM reasons and writes only inside the assess and write steps. `human_review` uses `interrupt()` with a SQLite checkpointer, and nothing is written to `cases` before a person approves or rejects.

## Consequences
Every case runs the same checklist and the path is explainable. Adding a new check means adding a node or tool call, not prompt changes. The agent cannot discover an unplanned investigation path; that is intended.
