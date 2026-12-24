from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import Engine, text


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def log(eng: Engine, thread_id: str, alert_id: str, actor: str, event: str, detail: dict | None = None) -> None:
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO audit_log (ts, thread_id, alert_id, actor, event, detail) "
                "VALUES (:ts, :t, :a, :actor, :e, :d)"
            ),
            {
                "ts": now(),
                "t": thread_id,
                "a": alert_id,
                "actor": actor,
                "e": event,
                "d": json.dumps(detail or {}, default=str),
            },
        )


def spent_today_usd(eng: Engine) -> float:
    with eng.connect() as conn:
        v = conn.execute(
            text("SELECT COALESCE(SUM(cost_usd), 0) FROM cases WHERE substr(created_ts, 1, 10) = :d"), {"d": now()[:10]}
        ).scalar()
    return float(v or 0.0)
