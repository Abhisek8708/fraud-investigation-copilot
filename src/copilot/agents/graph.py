"""LangGraph workflow: triage -> evidence -> assess -> write -> human_review (interrupt) -> close."""

from __future__ import annotations

import time
import uuid
from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import text

from copilot import audit
from copilot.agents.prompts import ASSESSOR_SYSTEM, WRITER_SYSTEM
from copilot.agents.schemas import CaseNote, RiskVerdict
from copilot.agents.signals import derive_signals, offline_note, offline_verdict
from copilot.guardrails import as_data_block, ungrounded_numbers
from copilot.llm import structured_call


class CaseState(TypedDict, total=False):
    alert_id: str
    thread_id: str
    mode: str  # offline | llm | fallback
    started: float
    triage: dict
    evidence: dict
    signals: dict
    verdict: dict
    note: str
    ungrounded: list[str]
    tools_called: list[str]
    usage: list[dict]
    errors: list[str]
    decision: dict
    agent_latency_s: float
    case_id: str


def _ctx(config: RunnableConfig) -> dict[str, Any]:
    return config["configurable"]


async def triage(state: CaseState, config: RunnableConfig) -> CaseState:
    c = _ctx(config)
    s, tb = c["settings"], c["toolbox"]
    alert = await tb.call("get_alert", alert_id=state["alert_id"])
    txn = await tb.call("get_transaction", txn_id=alert["txn_id"])
    amount, score = txn["amount_inr"], alert["score"]
    priority = "high" if score >= 0.95 or amount >= 50_000 else "medium" if score >= 0.85 else "low"
    errors = []
    mode = "offline" if s.llm_provider == "offline" else "llm"
    if mode == "llm" and audit.spent_today_usd(c["write_engine"]) >= s.daily_budget_usd:
        mode, errors = "fallback", ["daily LLM budget reached; offline reasoner used"]
    tri = {
        "priority": priority,
        "requires_supervisor": amount >= s.supervisor_amount_inr,
        "reason": f"score {score}, amount INR {amount:,.2f}",
    }
    audit.log(
        c["write_engine"], state["thread_id"], state["alert_id"], "agent:triage", "triaged", {**tri, "mode": mode}
    )
    return {
        "triage": tri,
        "mode": mode,
        "errors": errors,
        "usage": [],
        "started": time.time(),
        "evidence": {"alert": alert, "transaction": txn},
    }


async def gather_evidence(state: CaseState, config: RunnableConfig) -> CaseState:
    c = _ctx(config)
    tb = c["toolbox"]
    ev = dict(state["evidence"])
    txn = ev["transaction"]
    ev["card_history"] = await tb.call("get_card_history", card_id=txn["card"]["card_id"], as_of=txn["ts"])
    ev["linked_entities"] = await tb.call("get_linked_entities", card_id=txn["card"]["card_id"])
    ev["model_reasons"] = await tb.call("get_model_reasons", alert_id=state["alert_id"])
    sig = derive_signals(ev)
    audit.log(
        c["write_engine"],
        state["thread_id"],
        state["alert_id"],
        "agent:evidence",
        "evidence_gathered",
        {"tool_calls": tb.calls, "signals": sig},
    )
    return {"evidence": ev, "signals": sig, "tools_called": [x["tool"] for x in tb.calls]}


async def assess(state: CaseState, config: RunnableConfig) -> CaseState:
    c = _ctx(config)
    s = c["settings"]
    usage, errors, mode = list(state.get("usage", [])), list(state.get("errors", [])), state["mode"]
    verdict = None
    if mode == "llm":
        user = (
            as_data_block({"evidence": state["evidence"], "derived_signals": state["signals"]})
            + "\nDecide the action for this alert."
        )
        try:
            verdict, u = structured_call(s, "assess", RiskVerdict, ASSESSOR_SYSTEM, user)
            usage.append(u.as_dict())
        except Exception as exc:  # provider error, timeout or invalid output
            errors.append(f"assess: {type(exc).__name__}: {exc}"[:300])
            mode = "fallback"
    if verdict is None:
        verdict = offline_verdict(state["signals"])
    audit.log(
        c["write_engine"], state["thread_id"], state["alert_id"], "agent:assessor", "verdict", verdict.model_dump()
    )
    return {"verdict": verdict.model_dump(), "usage": usage, "errors": errors, "mode": mode}


async def write_note(state: CaseState, config: RunnableConfig) -> CaseState:
    c = _ctx(config)
    s = c["settings"]
    usage, errors = list(state.get("usage", [])), list(state.get("errors", []))
    verdict = RiskVerdict(**state["verdict"])
    note, bad = None, []
    if state["mode"] == "llm":
        user = as_data_block({"evidence": state["evidence"], "verdict": state["verdict"]}) + "\nWrite the case note."
        try:
            out, u = structured_call(s, "write", CaseNote, WRITER_SYSTEM, user)
            usage.append(u.as_dict())
            bad = ungrounded_numbers(out.summary, {"evidence": state["evidence"], "verdict": state["verdict"]})
            if bad:
                errors.append(f"write: note had numbers not in evidence {bad}; template note used")
            else:
                note = out.summary
        except Exception as exc:
            errors.append(f"write: {type(exc).__name__}: {exc}"[:300])
    if note is None:
        note = offline_note(state["evidence"], state["signals"], verdict)
    audit.log(
        c["write_engine"],
        state["thread_id"],
        state["alert_id"],
        "agent:writer",
        "note_drafted",
        {"ungrounded": bad, "chars": len(note)},
    )
    return {
        "note": note,
        "ungrounded": bad,
        "usage": usage,
        "errors": errors,
        "agent_latency_s": round(time.time() - state["started"], 2),
    }


async def human_review(state: CaseState, config: RunnableConfig) -> CaseState:
    decision = interrupt(
        {
            "alert_id": state["alert_id"],
            "verdict": state["verdict"],
            "note": state["note"],
            "requires_supervisor": state["triage"]["requires_supervisor"],
        }
    )
    return {"decision": decision}


async def close_case(state: CaseState, config: RunnableConfig) -> CaseState:
    c = _ctx(config)
    eng = c["write_engine"]
    d, v = state["decision"], state["verdict"]
    usage = state.get("usage", [])
    case_id = f"CASE-{uuid.uuid4().hex[:8].upper()}"
    approved = d["decision"] == "approve"
    with eng.begin() as conn:
        conn.execute(
            text("""
            INSERT INTO cases (case_id, alert_id, thread_id, action, confidence, ring_suspected, note, decision,
                               decided_by, role, mode, tokens_in, tokens_out, cost_usd, latency_s, created_ts)
            VALUES (:case_id, :alert_id, :thread_id, :action, :confidence, :ring, :note, :decision, :user,
                    :role, :mode, :tin, :tout, :cost, :lat, :ts)"""),
            {
                "case_id": case_id,
                "alert_id": state["alert_id"],
                "thread_id": state["thread_id"],
                "action": v["action"],
                "confidence": v["confidence"],
                "ring": int(v["ring_suspected"]),
                "note": d.get("note") or state["note"],
                "decision": "approved" if approved else "rejected",
                "user": d["user"],
                "role": d["role"],
                "mode": state["mode"],
                "tin": sum(u["input_tokens"] for u in usage),
                "tout": sum(u["output_tokens"] for u in usage),
                "cost": round(sum(u["cost_usd"] for u in usage), 6),
                "lat": state.get("agent_latency_s"),
                "ts": audit.now(),
            },
        )
        conn.execute(
            text("UPDATE alerts SET status = :s WHERE alert_id = :a"),
            {"s": "closed" if approved else "manual_review", "a": state["alert_id"]},
        )
    audit.log(
        eng,
        state["thread_id"],
        state["alert_id"],
        f"human:{d['user']}",
        "case_closed",
        {"case_id": case_id, "decision": d["decision"], "role": d["role"], "reason": d.get("reason")},
    )
    return {"case_id": case_id}


def build_graph() -> StateGraph:
    g = StateGraph(CaseState)
    g.add_node("triage", triage)
    g.add_node("evidence", gather_evidence)
    g.add_node("assess", assess)
    g.add_node("write", write_note)
    g.add_node("human_review", human_review)
    g.add_node("close", close_case)
    g.add_edge(START, "triage")
    g.add_edge("triage", "evidence")
    g.add_edge("evidence", "assess")
    g.add_edge("assess", "write")
    g.add_edge("write", "human_review")
    g.add_edge("human_review", "close")
    g.add_edge("close", END)
    return g
