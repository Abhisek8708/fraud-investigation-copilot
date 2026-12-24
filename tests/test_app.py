"""End-to-end UI test: investigate an alert, then check the supervisor approval rule."""

import os

from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(__file__), "..", "app", "streamlit_app.py")


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_investigate_and_supervisor_rule(settings, monkeypatch):
    monkeypatch.setenv("COPILOT_DB", str(settings.db_path))
    monkeypatch.setenv("COPILOT_CHECKPOINTS", str(settings.checkpoint_path))
    monkeypatch.setenv("TOOL_TRANSPORT", "direct")
    monkeypatch.setenv("LLM_PROVIDER", "offline")

    at = AppTest.from_file(APP, default_timeout=120).run()
    alert_id = next(s for s in at.selectbox if s.label == "Alert to investigate").value

    _button(at, "Investigate").click().run()
    queue = at.dataframe[0].value
    assert queue.loc[queue.alert_id == alert_id, "status"].item() == "in_review"

    _button(at, "Approve").click().run()  # analyst, above the limit
    assert any("supervisor" in e.value for e in at.error)

    at.sidebar.selectbox[0].set_value("supervisor").run()
    _button(at, "Approve").click().run()
    assert any("closed" in s.value for s in at.success)
    assert alert_id not in at.dataframe[0].value.alert_id.tolist()
    assert not at.exception
