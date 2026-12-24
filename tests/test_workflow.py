from dataclasses import replace

import pytest
from sqlalchemy import create_engine, text

from copilot.agents.schemas import Decision
from copilot.service import decide, investigate


def _db(settings):
    return create_engine(f"sqlite:///{settings.db_path}")


async def test_investigation_pauses_for_review(settings):
    packet = await investigate("A-0014", settings)
    assert packet.pending is not None
    assert packet.state["verdict"]["action"] in {"block_card", "monitor", "close_genuine"}
    assert set(packet.state["tools_called"]) >= {"get_alert", "get_linked_entities"}
    with _db(settings).connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM cases")).scalar() == 0  # nothing written before approval


async def test_supervisor_rule_and_close(settings):
    s = replace(settings, supervisor_amount_inr=0)  # every case needs a supervisor
    packet = await investigate("A-0014", s)
    with pytest.raises(PermissionError):
        await decide(packet.thread_id, Decision(decision="approve", user="ana", role="analyst"), s)
    out = await decide(packet.thread_id, Decision(decision="approve", user="sup", role="supervisor"), s)
    with _db(s).connect() as c:
        row = c.execute(text("SELECT decision, decided_by FROM cases WHERE case_id = :c"), {"c": out["case_id"]}).one()
        events = [
            e for (e,) in c.execute(text("SELECT event FROM audit_log WHERE thread_id = :t"), {"t": packet.thread_id})
        ]
    assert row == ("approved", "sup")
    assert {"triaged", "evidence_gathered", "verdict", "note_drafted", "approval_denied", "case_closed"} <= set(events)


async def test_llm_failure_falls_back_to_offline(settings):
    s = replace(settings, llm_provider="groq", llm_model="no-such-model", daily_budget_usd=100)
    packet = await investigate("A-0014", s)
    assert packet.state["mode"] == "fallback"
    assert packet.state["errors"]
    assert packet.state["note"]
