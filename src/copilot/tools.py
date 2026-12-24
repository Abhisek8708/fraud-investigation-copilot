"""Investigation tools. Read-only queries; card numbers and emails are masked before leaving this module.

The same functions are served over MCP (copilot.mcp_server) and can be called in-process for tests.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy import Engine, text

from copilot.data.generate import DISPOSABLE_DOMAINS


class ToolError(ValueError):
    pass


def _rows(eng: Engine, sql: str, **params) -> list[dict]:
    with eng.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(sql), params)]


def _one(eng: Engine, sql: str, what: str, **params) -> dict:
    rows = _rows(eng, sql, **params)
    if not rows:
        raise ToolError(f"{what} not found")
    return rows[0]


def mask_card(last4: str) -> str:
    return f"**** {last4}"


def get_alert(eng: Engine, alert_id: str) -> dict:
    a = _one(
        eng,
        "SELECT alert_id, txn_id, score, status, top_reasons, created_ts FROM alerts WHERE alert_id = :a",
        f"alert {alert_id}",
        a=alert_id,
    )
    a["top_reasons"] = json.loads(a["top_reasons"])
    return a


def get_transaction(eng: Engine, txn_id: str) -> dict:
    t = _one(
        eng,
        """
        SELECT t.txn_id, t.ts, t.amount, t.channel, t.email_domain, t.ip_country, t.device_id,
               t.card_id, c.card_type, c.last4, c.customer_id, cu.home_country, cu.signup_date,
               m.merchant_id, m.category, m.country AS merchant_country, m.risk_tier
        FROM transactions t JOIN cards c USING (card_id) JOIN customers cu USING (customer_id)
        JOIN merchants m USING (merchant_id) WHERE t.txn_id = :t""",
        f"transaction {txn_id}",
        t=txn_id,
    )
    return {
        "txn_id": t["txn_id"],
        "ts": t["ts"],
        "amount_inr": t["amount"],
        "channel": t["channel"],
        "card": {"card_id": t["card_id"], "masked": mask_card(t["last4"]), "type": t["card_type"]},
        "customer": {
            "customer_id": t["customer_id"],
            "home_country": t["home_country"],
            "customer_since": t["signup_date"],
        },
        "merchant": {
            "merchant_id": t["merchant_id"],
            "category": t["category"],
            "country": t["merchant_country"],
            "risk_tier": t["risk_tier"],
        },
        "device_id": t["device_id"],
        "email_domain": t["email_domain"],
        "email_domain_disposable": t["email_domain"] in DISPOSABLE_DOMAINS,
        "ip_country": t["ip_country"],
    }


def get_card_history(eng: Engine, card_id: str, as_of: str, hours: int = 72) -> dict:
    """Card activity in the window before (and including) the alerted payment."""
    end = datetime.fromisoformat(as_of)
    start = (end - timedelta(hours=hours)).isoformat(timespec="seconds")
    rows = _rows(
        eng,
        """
        SELECT t.txn_id, t.ts, t.amount, t.device_id, t.ip_country, m.category, m.risk_tier
        FROM transactions t JOIN merchants m USING (merchant_id)
        WHERE t.card_id = :c AND t.ts BETWEEN :s AND :e ORDER BY t.ts""",
        c=card_id,
        s=start,
        e=as_of,
    )
    last_hour = (end - timedelta(hours=1)).isoformat(timespec="seconds")
    known = _rows(eng, "SELECT DISTINCT device_id FROM transactions WHERE card_id = :c AND ts < :s", c=card_id, s=start)
    known_devices = {r["device_id"] for r in known}
    customer_devices = _rows(
        eng,
        """
        SELECT DISTINCT t.device_id FROM transactions t JOIN cards c USING (card_id)
        WHERE c.customer_id = (SELECT customer_id FROM cards WHERE card_id = :c) AND t.ts < :s""",
        c=card_id,
        s=start,
    )
    alerted = _rows(eng, "SELECT device_id FROM transactions WHERE card_id = :c AND ts = :e", c=card_id, e=as_of)
    alerted_device = alerted[0]["device_id"] if alerted else None
    lifetime = _one(
        eng,
        "SELECT COUNT(*) n, AVG(amount) avg_amount FROM transactions WHERE card_id = :c AND ts < :e",
        "card",
        c=card_id,
        e=as_of,
    )
    return {
        "card_id": card_id,
        "window_hours": hours,
        "payments_in_window": len(rows),
        "payments_last_hour": sum(r["ts"] >= last_hour for r in rows),
        "total_inr_in_window": round(sum(r["amount"] for r in rows), 2),
        "high_risk_merchant_payments": sum(r["risk_tier"] == "high" for r in rows),
        "ip_countries": sorted({r["ip_country"] for r in rows}),
        "devices_in_window": sorted({r["device_id"] for r in rows}),
        "new_devices_in_window": sorted({r["device_id"] for r in rows} - known_devices),
        "alerted_device_seen_before_window": alerted_device in {r["device_id"] for r in customer_devices},
        "prior_payments": lifetime["n"],
        "prior_avg_amount_inr": round(lifetime["avg_amount"] or 0.0, 2),
        "recent": [
            {
                "txn_id": r["txn_id"],
                "ts": r["ts"],
                "amount_inr": r["amount"],
                "category": r["category"],
                "ip_country": r["ip_country"],
            }
            for r in rows[-8:]
        ],
    }


def get_linked_entities(eng: Engine, card_id: str) -> dict:
    """Other cards that share a device or a disposable email domain with this card."""
    devices = _rows(
        eng,
        """
        SELECT t.device_id, COUNT(DISTINCT t2.card_id) AS cards,
               COUNT(DISTINCT c2.customer_id) AS customers
        FROM (SELECT DISTINCT device_id FROM transactions WHERE card_id = :c) t
        JOIN transactions t2 ON t2.device_id = t.device_id
        JOIN cards c2 ON c2.card_id = t2.card_id
        GROUP BY t.device_id""",
        c=card_id,
    )
    shared = [d for d in devices if d["cards"] > 1]
    linked = _rows(
        eng,
        """
        SELECT DISTINCT t2.card_id FROM transactions t
        JOIN transactions t2 ON t2.device_id = t.device_id AND t2.card_id != t.card_id
        WHERE t.card_id = :c""",
        c=card_id,
    )
    domains = _rows(eng, "SELECT DISTINCT email_domain FROM transactions WHERE card_id = :c", c=card_id)
    disposable = [d["email_domain"] for d in domains if d["email_domain"] in DISPOSABLE_DOMAINS]
    by_email = []
    if disposable:
        by_email = _rows(
            eng,
            f"""
            SELECT DISTINCT card_id FROM transactions
            WHERE email_domain IN ({",".join(f":d{i}" for i in range(len(disposable)))}) AND card_id != :c""",
            c=card_id,
            **{f"d{i}": d for i, d in enumerate(disposable)},
        )
    linked_ids = sorted({r["card_id"] for r in linked} | {r["card_id"] for r in by_email})
    with_alerts = []
    if linked_ids:
        ph = ",".join(f":k{i}" for i in range(len(linked_ids)))
        with_alerts = _rows(
            eng,
            f"""
            SELECT DISTINCT t.card_id FROM alerts a JOIN transactions t USING (txn_id)
            WHERE t.card_id IN ({ph})""",
            **{f"k{i}": k for i, k in enumerate(linked_ids)},
        )
    return {
        "card_id": card_id,
        "linked_cards_count": len(linked_ids),
        "linked_cards": linked_ids[:15],
        "shared_devices": [
            {"device_id": d["device_id"], "cards": d["cards"], "customers": d["customers"]} for d in shared
        ],
        "max_customers_on_one_device": max((d["customers"] for d in devices), default=1),
        "disposable_email_domains": disposable,
        "cards_sharing_disposable_email": len(by_email),
        "linked_cards_with_alerts": len(with_alerts),
    }


def get_model_reasons(eng: Engine, alert_id: str) -> dict:
    a = get_alert(eng, alert_id)
    return {
        "alert_id": alert_id,
        "score": a["score"],
        "reasons": [{"reason": r["label"], "value": r["value"], "weight": r["contribution"]} for r in a["top_reasons"]],
    }


def list_open_alerts(eng: Engine, limit: int = 50) -> list[dict]:
    return _rows(
        eng,
        """
        SELECT a.alert_id, a.score, a.status, a.created_ts, t.amount AS amount_inr, t.channel, m.category
        FROM alerts a JOIN transactions t USING (txn_id) JOIN merchants m USING (merchant_id)
        WHERE a.status != 'closed' ORDER BY a.score DESC, t.amount DESC LIMIT :n""",
        n=limit,
    )


TOOL_NAMES = ("get_alert", "get_transaction", "get_card_history", "get_linked_entities", "get_model_reasons")
