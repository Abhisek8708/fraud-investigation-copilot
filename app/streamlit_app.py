"""Analyst console for the Fraud Investigation Copilot."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from copilot.agents.schemas import Decision  # noqa: E402
from copilot.config import get_settings  # noqa: E402
from copilot.db import read_engine  # noqa: E402
from copilot.service import decide, investigate  # noqa: E402
from copilot.tools import list_open_alerts  # noqa: E402

st.set_page_config(page_title="Fraud Investigation Copilot", layout="wide")
settings = get_settings()

STEP_LABEL = {
    "triage": "Triage",
    "evidence": "Evidence (MCP tools)",
    "assess": "Risk assessment",
    "write": "Case note",
    "human_review": "Waiting for review",
}
ACTION_LABEL = {"block_card": "BLOCK CARD", "monitor": "MONITOR", "close_genuine": "CLOSE AS GENUINE"}


@st.cache_resource(show_spinner="Building demo database (first start only)...")
def ensure_data() -> bool:
    if not settings.db_path.exists():
        from copilot.data.build import build

        build(settings, write_golden=False)
    return True


def q(sql: str, **params) -> pd.DataFrame:
    with read_engine(settings.db_path).connect() as conn:
        return pd.DataFrame(conn.execute(text(sql), params).mappings().all())


ensure_data()

with st.sidebar:
    st.markdown("### Fraud Investigation Copilot")
    page = st.radio("Page", ["Alert queue & investigation", "Case history", "Metrics & cost"])
    role = st.selectbox("Role", ["analyst", "supervisor"])
    user = st.text_input("User", value=f"{role}_demo")
    mode = "offline rules" if settings.llm_provider == "offline" else f"{settings.llm_provider} · {settings.llm_model}"
    st.caption(
        f"LLM: {mode}\n\nTools: {settings.tool_transport.upper()}\n\n"
        f"Supervisor needed above INR {settings.supervisor_amount_inr:,.0f}"
    )


def render_investigation(packet_state: dict) -> None:
    ev, v = packet_state["evidence"], packet_state["verdict"]
    txn, hist, links = ev["transaction"], ev["card_history"], ev["linked_entities"]
    st.markdown(
        f"**Triage:** priority {packet_state['triage']['priority'].upper()} · {packet_state['triage']['reason']}"
    )
    facts = pd.DataFrame(
        [
            (
                "Payment",
                f"INR {txn['amount_inr']:,.2f} · {txn['merchant']['category']} "
                f"({txn['merchant']['risk_tier']} risk) · {txn['ts']}",
            ),
            ("Card", f"{txn['card']['masked']} · {txn['card']['type']}"),
            ("IP / home country", f"{txn['ip_country']} / {txn['customer']['home_country']}"),
            (
                "Card history (72h)",
                f"{hist['payments_in_window']} payments, {hist['payments_last_hour']} in last hour, "
                f"INR {hist['total_inr_in_window']:,.0f}",
            ),
            (
                "Device",
                f"{txn['device_id']} · "
                + ("seen before" if hist["alerted_device_seen_before_window"] else "NEW for this customer"),
            ),
            (
                "Linked cards",
                f"{links['linked_cards_count']} linked, {links['linked_cards_with_alerts']} with alerts, "
                f"max {links['max_customers_on_one_device']} customer(s) on one device",
            ),
            ("Model reasons", "; ".join(r["reason"] for r in ev["model_reasons"]["reasons"])),
        ],
        columns=["Check", "Finding"],
    )
    st.dataframe(facts, hide_index=True, width="stretch")
    colour = {"block_card": "red", "monitor": "orange", "close_genuine": "green"}[v["action"]]
    st.markdown(
        f"### :{colour}[{ACTION_LABEL[v['action']]}] · confidence {v['confidence']:.2f}"
        + (" · fraud ring suspected" if v["ring_suspected"] else "")
    )
    st.caption(v["rationale"])
    usage = packet_state.get("usage", [])
    if usage:
        tin, tout = sum(u["input_tokens"] for u in usage), sum(u["output_tokens"] for u in usage)
        st.caption(f"Tokens: {tin} in / {tout} out · cost US${sum(u['cost_usd'] for u in usage):.5f}")
    for err in packet_state.get("errors", []):
        st.warning(err)


if page == "Alert queue & investigation":
    open_alerts = pd.DataFrame(list_open_alerts(read_engine(settings.db_path), 100))
    left, right = st.columns([1, 1.5])
    with left:
        st.subheader(f"Alert queue ({len(open_alerts)})")
        if open_alerts.empty:
            st.info("No open alerts.")
            st.stop()
        st.dataframe(
            open_alerts,
            hide_index=True,
            width="stretch",
            height=420,
            column_config={
                "score": st.column_config.NumberColumn(format="%.4f"),
                "amount_inr": st.column_config.NumberColumn("amount (INR)", format="%.2f"),
            },
        )
        alert_id = st.selectbox("Alert to investigate", open_alerts.alert_id)
        run = st.button("Investigate", type="primary")
    with right:
        st.subheader(f"Investigation · {alert_id}")
        if run:
            status = st.status("Agents working...", expanded=True)
            packet = asyncio.run(
                investigate(alert_id, settings, on_step=lambda n, _: status.write(f"done: {STEP_LABEL.get(n, n)}"))
            )
            status.update(label="Ready for review", state="complete")
            st.session_state["packet"] = {
                "thread_id": packet.thread_id,
                "state": packet.state,
                "pending": packet.pending,
            }
            st.rerun()  # reload the queue so the alert shows as in_review
        if flash := st.session_state.pop("flash", None):
            getattr(st, flash[0])(flash[1])
        packet = st.session_state.get("packet")
        if packet and packet["state"]["alert_id"] == alert_id and packet["pending"]:
            render_investigation(packet["state"])
            note = st.text_area("Case note (editable)", value=packet["state"]["note"], height=170)
            if packet["pending"]["requires_supervisor"]:
                st.caption("Amount above the analyst limit: approval needs the supervisor role.")
            c1, c2 = st.columns(2)
            reason = st.text_input("Reason (required to reject)")
            if c1.button("Approve", type="primary"):
                try:
                    out = asyncio.run(
                        decide(
                            packet["thread_id"], Decision(decision="approve", user=user, role=role, note=note), settings
                        )
                    )
                    st.session_state["flash"] = ("success", f"Case {out['case_id']} closed.")
                    del st.session_state["packet"]
                    st.rerun()
                except PermissionError as exc:
                    st.error(str(exc))
            if c2.button("Reject"):
                if not reason:
                    st.error("Add a reason to reject.")
                else:
                    out = asyncio.run(
                        decide(
                            packet["thread_id"],
                            Decision(decision="reject", user=user, role=role, note=note, reason=reason),
                            settings,
                        )
                    )
                    st.session_state["flash"] = (
                        "info",
                        f"Recommendation rejected; alert sent to manual review ({out['case_id']}).",
                    )
                    del st.session_state["packet"]
                    st.rerun()
        elif not run:
            st.caption("Pick an alert and press Investigate.")

elif page == "Case history":
    st.subheader("Closed cases")
    cases = q(
        "SELECT case_id, alert_id, action, confidence, decision, decided_by, role, mode, cost_usd, "
        "latency_s, created_ts FROM cases ORDER BY created_ts DESC"
    )
    if cases.empty:
        st.info("No cases closed yet.")
    else:
        st.dataframe(cases, hide_index=True, width="stretch")
        pick = st.selectbox("Audit trail for case", cases.case_id)
        thread = q("SELECT thread_id FROM cases WHERE case_id = :c", c=pick).thread_id[0]
        trail = q("SELECT ts, actor, event, detail FROM audit_log WHERE thread_id = :t ORDER BY id", t=thread)
        st.markdown("**Note:** " + q("SELECT note FROM cases WHERE case_id = :c", c=pick).note[0])
        st.dataframe(trail, hide_index=True, width="stretch")

else:
    st.subheader("Operations")
    cases = q("SELECT * FROM cases")
    alerts = q("SELECT status, COUNT(*) n FROM alerts GROUP BY status")
    m = st.columns(6)
    m[0].metric("Cases closed", len(cases))
    m[1].metric("Open alerts", int(alerts[alerts.status != "closed"].n.sum()) if not alerts.empty else 0)
    m[2].metric("Avg agent time / case", f"{cases.latency_s.mean():.1f} s" if len(cases) else "-")
    m[3].metric("Avg tokens / case", f"{(cases.tokens_in + cases.tokens_out).mean():,.0f}" if len(cases) else "-")
    m[4].metric("LLM cost (US$)", f"{cases.cost_usd.sum():.4f}" if len(cases) else "0")
    m[5].metric("Daily budget (US$)", f"{settings.daily_budget_usd:.2f}")
    if len(cases):
        c1, c2 = st.columns(2)
        c1.markdown("**Recommended actions**")
        c1.bar_chart(cases.action.value_counts())
        c2.markdown("**Approved vs rejected**")
        c2.bar_chart(cases.decision.value_counts())
        st.markdown("**Processing mode** (fallback = LLM error or budget cap, offline reasoner used)")
        st.dataframe(cases["mode"].value_counts().rename("cases"), width="stretch")
    report = Path(__file__).resolve().parents[1] / "reports" / "eval_report.json"
    if report.exists():
        st.markdown("**Latest golden-set evaluation**")
        summ = json.loads(report.read_text())["summary"]
        st.dataframe(
            pd.DataFrame(summ.items(), columns=["metric", "value"]).astype(str),
            hide_index=True,
            width="stretch",
        )
