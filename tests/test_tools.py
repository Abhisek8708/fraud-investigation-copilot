import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from copilot import tools
from copilot.db import read_engine
from copilot.guardrails import mask_pii, ungrounded_numbers


def test_read_engine_rejects_writes(settings):
    eng = read_engine(settings.db_path)
    with pytest.raises(OperationalError), eng.begin() as conn:
        conn.execute(text("UPDATE alerts SET status = 'closed'"))


def test_transaction_masks_card(settings):
    eng = read_engine(settings.db_path)
    alert = tools.list_open_alerts(eng, 1)[0]
    txn = tools.get_transaction(eng, tools.get_alert(eng, alert["alert_id"])["txn_id"])
    assert txn["card"]["masked"].startswith("**** ")
    assert "last4" not in txn["card"]


def test_unknown_alert_raises(settings):
    with pytest.raises(tools.ToolError):
        tools.get_alert(read_engine(settings.db_path), "A-9999")


def test_mask_pii():
    s = mask_pii("card 4111111111111111 email jane.doe@gmail.com")
    assert "4111111111111111" not in s and "jane.doe" not in s and "**** 1111" in s


def test_groundedness_flags_invented_numbers():
    ev = {"amount_inr": 25811.66, "payments": 3}
    assert ungrounded_numbers("INR 25,811.66 across 3 payments", ev) == []
    assert ungrounded_numbers("INR 99,000 lost", ev) == ["99000"]


def test_groundedness_accepts_known_fraction_as_percentage():
    ev = {"verdict": {"confidence": 0.96}}
    assert ungrounded_numbers("Block the card (confidence 96%).", ev) == []
    assert ungrounded_numbers("Block the card (confidence 87%).", ev) == ["87"]
