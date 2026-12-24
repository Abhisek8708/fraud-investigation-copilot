# ADR 0002: SQLite, synthetic data, no vector database

**Status:** accepted

## Context
The project must run from one command for anyone cloning it, without servers or licensed data. Agents answer questions about structured records: counts, amounts, shared devices.

## Decision
One SQLite file built by a seeded generator. SQLAlchemy engines so moving to PostgreSQL is a URL change. Agent tools use a read-only engine (`mode=ro`, `query_only`). No vector database, because there are no documents to search.

## Consequences
Fully reproducible builds and exact ground truth for evaluation. Synthetic patterns are simpler than real bank data. A vector store becomes relevant only if a policy-lookup agent is added (roadmap).
