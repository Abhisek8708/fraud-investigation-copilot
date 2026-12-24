"""Deterministic risk signals derived from tool evidence, plus the offline (no-LLM) reasoner and note writer.

The signals are passed to the LLM as well, so both modes reason over the same facts.
"""

from __future__ import annotations

from copilot.agents.schemas import RiskVerdict


def derive_signals(ev: dict) -> dict:
    txn, hist, links = ev["transaction"], ev["card_history"], ev["linked_entities"]
    prior_avg = hist["prior_avg_amount_inr"]
    foreign = txn["ip_country"] != txn["customer"]["home_country"]
    new_device = not hist["alerted_device_seen_before_window"]
    return {
        "ring_pattern": links["max_customers_on_one_device"] >= 3 or links["cards_sharing_disposable_email"] >= 2,
        "velocity": hist["payments_last_hour"] >= 2,
        "new_device": new_device,
        "foreign_ip": foreign,
        "high_risk_merchant": txn["merchant"]["risk_tier"] == "high",
        "disposable_email": txn["email_domain_disposable"],
        "night": int(txn["ts"][11:13]) < 5,
        "amount_vs_usual": round(txn["amount_inr"] / prior_avg, 1) if prior_avg else None,
        "household_device": links["max_customers_on_one_device"] == 2,
        "travel_pattern": foreign and not new_device and txn["merchant"]["risk_tier"] != "high",
    }


def offline_verdict(sig: dict) -> RiskVerdict:
    facts = [k.replace("_", " ") for k, v in sig.items() if v is True]
    if sig["ring_pattern"]:
        return RiskVerdict(
            action="block_card",
            confidence=0.9,
            ring_suspected=True,
            key_evidence=facts,
            rationale="Card shares a device or disposable email with several other customers' "
            "cards, the signature of a coordinated fraud ring.",
        )
    if sig["new_device"] and (sig["velocity"] or sig["foreign_ip"] or sig["night"]):
        return RiskVerdict(
            action="block_card",
            confidence=0.85,
            ring_suspected=False,
            key_evidence=facts,
            rationale="Payment from a device the customer has never used, combined with a burst "
            "of payments, a foreign IP or night-time use: consistent with account takeover.",
        )
    if sig["new_device"] and sig["high_risk_merchant"] and (sig["amount_vs_usual"] or 0) >= 3:
        return RiskVerdict(
            action="monitor",
            confidence=0.6,
            ring_suspected=False,
            key_evidence=facts,
            rationale="New device and an unusually large high-risk payment, but no burst, foreign "
            "IP or links to other cards; keep the card under watch rather than block it.",
        )
    return RiskVerdict(
        action="close_genuine",
        confidence=0.7,
        ring_suspected=False,
        key_evidence=facts,
        rationale="Payment fits the customer's own devices and history with no links to other "
        "suspicious cards; consistent with genuine travel or a planned purchase.",
    )


ACTION_TEXT = {"block_card": "block the card", "monitor": "monitor the card", "close_genuine": "close as genuine"}


def _n(k: int, word: str) -> str:
    return f"{k} {word}" + ("" if k == 1 else "s")


def offline_note(ev: dict, sig: dict, verdict: RiskVerdict) -> str:
    t, h, lk = ev["transaction"], ev["card_history"], ev["linked_entities"]
    parts = [
        f"Alert {ev['alert']['alert_id']} (score {ev['alert']['score']}) on card {t['card']['masked']}: "
        f"INR {t['amount_inr']:,.2f} at a {t['merchant']['risk_tier']}-risk {t['merchant']['category']} "
        f"merchant on {t['ts'][:10]}, IP country {t['ip_country']} (home {t['customer']['home_country']}).",
        f"The card made {_n(h['payments_in_window'], 'payment')} in the previous {h['window_hours']} hours, "
        f"{h['payments_last_hour']} of them in the last hour.",
    ]
    if sig["new_device"]:
        parts.append(f"Device {t['device_id']} is new for this card.")
    if lk["linked_cards_count"]:
        parts.append(
            f"{lk['linked_cards_count']} other cards are linked through shared devices or email, "
            f"{lk['linked_cards_with_alerts']} of them with alerts."
        )
    parts.append(
        f"Recommendation: {ACTION_TEXT[verdict.action]} (confidence {verdict.confidence:.2f}). {verdict.rationale}"
    )
    return " ".join(parts)
