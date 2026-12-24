"""Point-in-time features: each row only sees transactions that happened before it."""

from __future__ import annotations

import numpy as np
import pandas as pd

from copilot.data.generate import DISPOSABLE_DOMAINS

FEATURES = [
    "log_amount",
    "amount_vs_card_avg",
    "card_txns_last_1h",
    "new_device_for_card",
    "cards_on_device",
    "disposable_email",
    "high_risk_merchant",
    "foreign_ip",
    "night_hour",
]

FEATURE_LABELS = {
    "log_amount": "transaction amount",
    "amount_vs_card_avg": "amount vs the card's usual spend",
    "card_txns_last_1h": "payments on this card in the last hour",
    "new_device_for_card": "device never seen before on this card",
    "cards_on_device": "number of cards seen on this device",
    "disposable_email": "disposable email domain",
    "high_risk_merchant": "high-risk merchant category",
    "foreign_ip": "IP country differs from the customer's home country",
    "night_hour": "payment between midnight and 5 am",
}


def build_features(
    txns: pd.DataFrame, cards: pd.DataFrame, customers: pd.DataFrame, merchants: pd.DataFrame
) -> pd.DataFrame:
    df = txns.copy()
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.sort_values(["ts", "txn_id"]).reset_index(drop=True)
    home = cards.merge(customers, on="customer_id").set_index("card_id")["home_country"]
    tier = merchants.set_index("merchant_id")["risk_tier"]

    df["log_amount"] = np.log1p(df["amount"])
    prev_mean = df.groupby("card_id")["amount"].transform(lambda s: s.shift().expanding().mean())
    df["amount_vs_card_avg"] = (df["amount"] / prev_mean).fillna(1.0).clip(upper=50)

    # payments on the same card in the preceding 60 minutes
    counts = np.zeros(len(df))
    for _, idx in df.groupby("card_id").groups.items():
        t = df.loc[idx, "ts"].values.astype("datetime64[s]").astype(np.int64)
        left = np.searchsorted(t, t - 3600, side="left")
        counts[idx] = np.arange(len(t)) - left
    df["card_txns_last_1h"] = counts

    seen_pair = df.groupby(["card_id", "device_id"]).cumcount()
    first_card_txn = df.groupby("card_id").cumcount() == 0
    df["new_device_for_card"] = ((seen_pair == 0) & ~first_card_txn).astype(int)

    # distinct cards observed on the device up to and including this row
    first_on_device = ~df.duplicated(["device_id", "card_id"])
    df["cards_on_device"] = first_on_device.astype(int).groupby(df["device_id"]).cumsum()

    df["disposable_email"] = df["email_domain"].isin(DISPOSABLE_DOMAINS).astype(int)
    df["high_risk_merchant"] = (df["merchant_id"].map(tier) == "high").astype(int)
    df["foreign_ip"] = (df["ip_country"] != df["card_id"].map(home)).astype(int)
    df["night_hour"] = (df["ts"].dt.hour < 5).astype(int)
    df["ts"] = df["ts"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    return df
