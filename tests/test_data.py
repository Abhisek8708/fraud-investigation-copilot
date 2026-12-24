import json

import pandas as pd

from copilot.config import ROOT
from copilot.data.build import golden_set
from copilot.data.generate import generate


def test_generator_is_deterministic():
    a, b = generate(seed=7), generate(seed=7)
    pd.testing.assert_frame_equal(a["transactions"], b["transactions"])


def test_planted_patterns_present():
    t = generate(seed=42)
    counts = t["ground_truth"].pattern.value_counts()
    for p in ("ring", "ato", "genuine_high_value", "genuine_travel", "genuine"):
        assert counts.get(p, 0) > 0
    assert t["ground_truth"].txn_id.is_unique


def test_committed_golden_set_matches_build(settings):
    from sqlalchemy import create_engine

    eng = create_engine(f"sqlite:///{settings.db_path}")
    alerts = pd.read_sql("SELECT * FROM alerts", eng)
    labels = pd.read_sql("SELECT * FROM ground_truth", eng)
    committed = json.loads((ROOT / "eval" / "golden_set.json").read_text())
    assert golden_set(alerts, labels, settings.seed) == committed
