# Interview walkthrough

Use this to learn the project before you put it on your CV. Run it yourself first: `make setup && make data && make run`, then `make eval`.

## Two-minute pitch
Fraud models flag far more payments than analysts can investigate, and about 4 in 10 alerts here are false positives. I built a copilot where four LangGraph agents gather evidence through an MCP tool server, decide block, monitor or close with a confidence score, and draft an audit note. The workflow pauses for a human; above a value threshold only a supervisor can approve. Every tool call, verdict, token and cost is logged. On a golden set of 32 alerts it reaches 91% decision accuracy with 100% fraud recall and no genuine customer blocked, and CI fails the build if accuracy drops below 85%.

## Walk the code in this order
1. `agents/graph.py`: the six nodes, the state, `interrupt()` in `human_review`.
2. `tools.py` and `mcp_server.py`: read-only engine, masking, how linked cards are found.
3. `agents/signals.py`: the signals both modes use; the offline reasoner.
4. `llm.py` and `guardrails.py`: structured output, token cost, groundedness check, fallback.
5. `service.py`: start, resume, supervisor rule.
6. `evaluation.py` and `tests/`.

## Likely questions
**Why LangGraph and not a single agent with tools?** A fixed graph gives the same checks on every case, explainable paths, checkpoints and a built-in human interrupt. See ADR 0001.

**Why MCP?** One tool server, one access policy, reusable by other agents and clients. The agent works over stdio MCP by default; direct calls give identical results for tests. ADR 0003.

**How do you stop hallucinated numbers?** Evidence goes in as JSON; outputs are Pydantic-validated; any number in the note that is not in the evidence triggers the template note and a flag.

**How do you control cost?** Only two LLM calls per case, capped output tokens, cost logged per case, and a daily budget that switches to the offline reasoner.

**Why not RAGAS?** RAGAS measures retrieval over documents. Here the agents query records through tools, so I measure decision accuracy, recall, false escalations, evidence completeness and groundedness. RAGAS would fit a future policy-lookup agent.

**How do you know it works?** Seeded synthetic data with planted rings, account takeovers and genuine look-alikes gives exact ground truth. The golden set runs in CI. The misses are new-phone high-value purchases sent to monitor, a cautious error.

**What would change for production?** PostgreSQL, OAuth, the MCP server as an HTTP service, Langfuse tracing, live scores from the fraud model API, real labelled cases for evaluation.

**What was hard?** Making the data realistic enough that the model produces false positives, and defining a "new device" correctly: per customer and before the 72-hour window, so a fraudster's own earlier payments don't make their device look familiar.
