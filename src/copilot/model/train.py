"""Train the alerting model and write scored alerts.

Logistic regression on standardised features: every alert's reasons are exact additive
contributions (coefficient x standardised value), which keeps explanations auditable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from copilot.model.features import FEATURE_LABELS, FEATURES

TRAIN_CUTOFF = "2026-11-21"


@dataclass
class TrainResult:
    model: Pipeline
    metrics: dict
    scored: pd.DataFrame


def train(feats: pd.DataFrame, labels: pd.DataFrame, threshold: float, seed: int) -> TrainResult:
    df = feats.merge(labels[["txn_id", "is_fraud"]], on="txn_id")
    train_df, test_df = df[df.ts < TRAIN_CUTOFF], df[df.ts >= TRAIN_CUTOFF]

    model = Pipeline(
        [
            ("scale", StandardScaler()),
            ("clf", LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000, random_state=seed)),
        ]
    )
    model.fit(train_df[FEATURES], train_df.is_fraud)

    p_test = model.predict_proba(test_df[FEATURES])[:, 1]
    flag = p_test >= threshold
    metrics = {
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "test_fraud_rate": round(float(test_df.is_fraud.mean()), 4),
        "pr_auc": round(float(average_precision_score(test_df.is_fraud, p_test)), 4),
        "roc_auc": round(float(roc_auc_score(test_df.is_fraud, p_test)), 4),
        "threshold": threshold,
        "precision_at_threshold": round(float(precision_score(test_df.is_fraud, flag, zero_division=0)), 4),
        "recall_at_threshold": round(float(recall_score(test_df.is_fraud, flag)), 4),
        "alert_rate": round(float(flag.mean()), 4),
    }

    scored = df.copy()
    scored["score"] = model.predict_proba(df[FEATURES])[:, 1]
    return TrainResult(model, metrics, scored)


def explain(model: Pipeline, rows: pd.DataFrame, top_k: int = 3) -> list[list[dict]]:
    scaler, clf = model.named_steps["scale"], model.named_steps["clf"]
    contrib = scaler.transform(rows[FEATURES]) * clf.coef_[0]
    out = []
    for i in range(len(rows)):
        order = np.argsort(-contrib[i])[:top_k]
        out.append(
            [
                {
                    "feature": FEATURES[j],
                    "label": FEATURE_LABELS[FEATURES[j]],
                    "value": _display_value(FEATURES[j], rows.iloc[i][FEATURES[j]]),
                    "contribution": round(float(contrib[i, j]), 3),
                }
                for j in order
                if contrib[i, j] > 0
            ]
        )
    return out


def _display_value(feature: str, v: float) -> float:
    return round(float(np.expm1(v)), 2) if feature == "log_amount" else round(float(v), 3)


def build_alerts(result: TrainResult, threshold: float) -> pd.DataFrame:
    hits = result.scored[result.scored.score >= threshold].sort_values(["ts", "txn_id"]).reset_index(drop=True)
    reasons = explain(result.model, hits)
    return pd.DataFrame(
        {
            "alert_id": [f"A-{i:04d}" for i in range(1, len(hits) + 1)],
            "txn_id": hits.txn_id,
            "score": hits.score.round(4),
            "top_reasons": [json.dumps(r) for r in reasons],
            "status": "open",
            "created_ts": hits.ts,
        }
    )


def save(model: Pipeline, metrics: dict, artifacts_dir) -> None:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, artifacts_dir / "alert_model.joblib")
    (artifacts_dir / "model_metrics.json").write_text(json.dumps(metrics, indent=2))
