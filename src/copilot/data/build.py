"""`make data`: generate the database, train the model, write alerts and the golden evaluation set."""

from __future__ import annotations

import json
import logging

import pandas as pd

from copilot.config import ROOT, Settings, get_settings
from copilot.data.generate import generate
from copilot.db import create_schema, write_engine
from copilot.model.features import build_features
from copilot.model.train import build_alerts, save, train

log = logging.getLogger(__name__)

GOLDEN_PATH = ROOT / "eval" / "golden_set.json"
EXPECTED_ACTION = {"ring": "block_card", "ato": "block_card"}


def golden_set(alerts: pd.DataFrame, labels: pd.DataFrame, seed: int) -> list[dict]:
    df = alerts.merge(labels, on="txn_id")
    picks = []
    for pattern, n in (("ring", 9), ("ato", 7), ("genuine_high_value", 5), ("genuine_travel", 5), ("genuine", 6)):
        sub = df[df.pattern == pattern]
        picks.append(sub.sample(min(n, len(sub)), random_state=seed))
    gold = pd.concat(picks).sort_values("alert_id")
    return [
        {
            "alert_id": r.alert_id,
            "pattern": r.pattern,
            "expected_action": EXPECTED_ACTION.get(r.pattern, "close_genuine"),
            "is_fraud": bool(r.is_fraud),
        }
        for r in gold.itertuples()
    ]


def build(settings: Settings | None = None, write_golden: bool = True) -> dict:
    s = settings or get_settings()
    if s.db_path.exists():
        s.db_path.unlink()
    tables = generate(seed=s.seed)
    eng = write_engine(s.db_path)
    create_schema(eng)
    for name in ("customers", "cards", "devices", "merchants", "transactions", "ground_truth"):
        tables[name].to_sql(name, eng, if_exists="append", index=False)

    feats = build_features(tables["transactions"], tables["cards"], tables["customers"], tables["merchants"])
    result = train(feats, tables["ground_truth"], s.alert_threshold, s.seed)
    alerts = build_alerts(result, s.alert_threshold)
    alerts.to_sql("alerts", eng, if_exists="append", index=False)
    save(result.model, result.metrics, s.artifacts_dir)

    gold = golden_set(alerts, tables["ground_truth"], s.seed)
    if write_golden:
        GOLDEN_PATH.parent.mkdir(exist_ok=True)
        GOLDEN_PATH.write_text(json.dumps(gold, indent=2) + "\n")

    summary = {
        "transactions": len(tables["transactions"]),
        "fraud_transactions": int(tables["ground_truth"].is_fraud.sum()),
        "alerts": len(alerts),
        "golden_cases": len(gold),
        "model": result.metrics,
    }
    log.info("built %s", summary)
    return summary
