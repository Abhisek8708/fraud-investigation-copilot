"""Application service used by the UI, CLI and evaluation."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from sqlalchemy import text

from copilot import audit
from copilot.agents.graph import build_graph
from copilot.agents.schemas import Decision
from copilot.config import Settings, get_settings
from copilot.db import write_engine
from copilot.toolbox import open_toolbox


@dataclass
class ReviewPacket:
    thread_id: str
    state: dict
    pending: dict | None  # interrupt payload awaiting a human decision


@asynccontextmanager
async def _graph(settings: Settings):
    settings.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_path)) as saver:
        yield build_graph().compile(checkpointer=saver)


async def investigate(
    alert_id: str, settings: Settings | None = None, on_step: Callable[[str, dict], None] | None = None
) -> ReviewPacket:
    s = settings or get_settings()
    eng = write_engine(s.db_path)
    thread_id = f"{alert_id}-{uuid.uuid4().hex[:6]}"
    with eng.begin() as conn:
        conn.execute(
            text("UPDATE alerts SET status = 'in_review' WHERE alert_id = :a AND status = 'open'"), {"a": alert_id}
        )
    async with open_toolbox(s) as tb, _graph(s) as graph:
        cfg = {"configurable": {"thread_id": thread_id, "settings": s, "toolbox": tb, "write_engine": eng}}
        async for update in graph.astream({"alert_id": alert_id, "thread_id": thread_id}, cfg, stream_mode="updates"):
            for node, delta in update.items():
                if on_step and node != "__interrupt__":
                    on_step(node, delta or {})
        snap = await graph.aget_state(cfg)
    pending = snap.tasks[0].interrupts[0].value if snap.tasks and snap.tasks[0].interrupts else None
    return ReviewPacket(thread_id, dict(snap.values), pending)


async def decide(thread_id: str, decision: Decision, settings: Settings | None = None) -> dict:
    s = settings or get_settings()
    eng = write_engine(s.db_path)
    async with _graph(s) as graph:
        cfg = {"configurable": {"thread_id": thread_id, "settings": s, "toolbox": None, "write_engine": eng}}
        snap = await graph.aget_state(cfg)
        if not snap.next or snap.next[0] != "human_review":
            raise ValueError(f"case {thread_id} is not waiting for review")
        needs_sup = snap.values["triage"]["requires_supervisor"]
        if decision.decision == "approve" and needs_sup and decision.role != "supervisor":
            audit.log(
                eng,
                thread_id,
                snap.values["alert_id"],
                f"human:{decision.user}",
                "approval_denied",
                {"reason": "supervisor approval required", "role": decision.role},
            )
            raise PermissionError("Amount above the analyst limit: supervisor approval required.")
        final = await graph.ainvoke(Command(resume=decision.model_dump()), cfg)
    return dict(final)
