"""Seeded synthetic payments data with planted fraud patterns.

Patterns:
  ring                cards from different customers sharing one fresh device and a disposable email
                      domain, bursting at high-risk merchants over two days
  ato                 account takeover: a card suddenly used from a new device and foreign IP,
                      several high-value payments inside an hour
  genuine_high_value  legitimate large purchases, sometimes from a newly bought phone (false-positive bait)
  genuine_travel      a customer abroad making several payments in a short time (false-positive bait)

Genuine activity also carries noise on purpose (phone changes, travel, late-night spend, shared
household devices) so the alerting model produces false positives the agents must resolve.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

START = datetime(2026, 11, 1)
DAYS = 30
COMMON_DOMAINS = ["gmail.com", "yahoo.co.in", "outlook.com", "rediffmail.com", "hotmail.com"]
DISPOSABLE_DOMAINS = ["mailinator.net", "tempinbox.io", "throwmail.co", "quickdrop.email"]
CATEGORIES = {
    # category: (risk_tier, lognormal mu, sigma) in INR
    "grocery": ("low", 6.6, 0.6),
    "fuel": ("low", 7.4, 0.4),
    "restaurants": ("low", 6.9, 0.6),
    "ecommerce": ("medium", 7.4, 0.9),
    "electronics": ("medium", 9.2, 0.8),
    "travel": ("medium", 9.0, 0.8),
    "gaming": ("high", 7.2, 0.9),
    "gift_cards": ("high", 8.2, 0.7),
    "crypto_exchange": ("high", 9.4, 0.7),
}


def _ids(prefix: str, n: int, width: int) -> list[str]:
    return [f"{prefix}{i:0{width}d}" for i in range(1, n + 1)]


def generate(seed: int = 42, n_customers: int = 400) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    customers = pd.DataFrame(
        {
            "customer_id": _ids("C", n_customers, 4),
            "signup_date": [
                (START - timedelta(days=int(d))).date().isoformat() for d in rng.integers(60, 2000, n_customers)
            ],
            "home_country": rng.choice(["IN", "AE", "SG", "GB"], n_customers, p=[0.88, 0.05, 0.04, 0.03]),
            "email_domain": rng.choice(COMMON_DOMAINS, n_customers, p=[0.55, 0.15, 0.15, 0.08, 0.07]),
        }
    )

    n_cards = int(n_customers * 1.5)
    cards = pd.DataFrame(
        {
            "card_id": _ids("K", n_cards, 5),
            "customer_id": np.concatenate(
                [customers.customer_id.values, rng.choice(customers.customer_id.values, n_cards - n_customers)]
            ),
            "card_type": rng.choice(["debit", "credit"], n_cards, p=[0.6, 0.4]),
            "last4": [f"{x:04d}" for x in rng.integers(0, 10_000, n_cards)],
            "issued_date": [
                (START - timedelta(days=int(d))).date().isoformat() for d in rng.integers(30, 1500, n_cards)
            ],
        }
    )

    merchants = []
    for i, cat in enumerate(np.tile(list(CATEGORIES), 7)[:60], start=1):
        merchants.append(
            {
                "merchant_id": f"M{i:03d}",
                "category": cat,
                "country": "IN" if rng.random() < 0.8 else rng.choice(["US", "SG", "AE", "GB"]),
                "risk_tier": CATEGORIES[cat][0],
            }
        )
    merchants = pd.DataFrame(merchants)
    m_by_tier = {t: merchants[merchants.risk_tier == t] for t in ("low", "medium", "high")}

    # every customer owns 1-2 devices; cards inherit their owner's devices
    dev_rows, owner_devices = [], {}
    d = 0
    for cid in customers.customer_id:
        owner_devices[cid] = []
        for _ in range(rng.integers(1, 3)):
            d += 1
            did = f"D{d:04d}"
            dev_rows.append(
                {
                    "device_id": did,
                    "device_type": rng.choice(["mobile", "desktop"], p=[0.75, 0.25]),
                    "os": rng.choice(["android", "ios", "windows", "macos"]),
                }
            )
            owner_devices[cid].append(did)

    def new_device() -> str:
        nonlocal d
        d += 1
        did = f"D{d:04d}"
        dev_rows.append({"device_id": did, "device_type": "mobile", "os": rng.choice(["android", "ios"])})
        return did

    # households: pairs of customers sharing one device
    ids = list(customers.customer_id)
    for a, b in rng.choice(ids, (40, 2), replace=False):
        owner_devices[b].append(owner_devices[a][0])

    cust = customers.set_index("customer_id")
    txns, labels = [], []

    def add(ts, card, device, merchant, amount, channel, domain, ip, fraud, pattern):
        tid = f"T{len(txns) + 1:06d}"
        txns.append(
            {
                "txn_id": tid,
                "ts": ts.isoformat(timespec="seconds"),
                "card_id": card,
                "device_id": device,
                "merchant_id": merchant,
                "amount": round(float(amount), 2),
                "channel": channel,
                "email_domain": domain,
                "ip_country": ip,
            }
        )
        labels.append({"txn_id": tid, "is_fraud": int(fraud), "pattern": pattern})

    def amount_for(cat):
        _, mu, sigma = CATEGORIES[cat]
        return max(49.0, rng.lognormal(mu, sigma))

    # genuine activity
    for card in cards.itertuples():
        owner = cust.loc[card.customer_id]
        for _ in range(rng.poisson(7)):
            tier = rng.choice(["low", "medium", "high"], p=[0.62, 0.33, 0.05])
            m = m_by_tier[tier].sample(1, random_state=int(rng.integers(1e9))).iloc[0]
            ts = START + timedelta(days=float(rng.uniform(0, DAYS)))
            hour = int(rng.choice(range(0, 5))) if rng.random() < 0.04 else int(rng.choice(range(7, 23)))
            ts = ts.replace(hour=hour)
            if rng.random() < 0.03:  # new phone
                owner_devices[card.customer_id].append(new_device())
                device = owner_devices[card.customer_id][-1]
            else:
                device = rng.choice(owner_devices[card.customer_id])
            ip = rng.choice(["US", "GB", "SG", "AE", "TH"]) if rng.random() < 0.02 else owner.home_country
            add(
                ts,
                card.card_id,
                device,
                m.merchant_id,
                amount_for(m.category),
                rng.choice(["card_online", "card_pos", "upi"], p=[0.45, 0.3, 0.25]),
                owner.email_domain,
                ip,
                False,
                "genuine",
            )

    used = set()

    def pick_cards(n):
        pool = [c for c in cards.card_id if c not in used]
        chosen = list(rng.choice(pool, n, replace=False))
        used.update(chosen)
        return chosen

    card_owner = cards.set_index("card_id").customer_id

    # fraud rings
    for r in range(4):
        device = new_device()
        domain = DISPOSABLE_DOMAINS[r] if r < 2 else COMMON_DOMAINS[0]
        day0 = START + timedelta(days=float(rng.uniform(5, DAYS - 3)))
        for card in pick_cards(int(rng.integers(4, 7))):
            for _ in range(rng.integers(3, 6)):
                m = m_by_tier["high"].sample(1, random_state=int(rng.integers(1e9))).iloc[0]
                ts = day0 + timedelta(hours=float(rng.uniform(0, 48)))
                add(
                    ts,
                    card,
                    device,
                    m.merchant_id,
                    rng.uniform(5_000, 50_000),
                    "card_online",
                    domain,
                    rng.choice(["IN", "NG", "RU", "VN"], p=[0.4, 0.2, 0.2, 0.2]),
                    True,
                    "ring",
                )

    # account takeover
    for card in pick_cards(15):
        owner = cust.loc[card_owner[card]]
        device = new_device()
        t0 = START + timedelta(days=float(rng.uniform(5, DAYS - 1)))
        t0 = t0.replace(hour=int(rng.choice([1, 2, 3, 4, 23]) if rng.random() < 0.7 else rng.integers(10, 20)))
        domestic = rng.random() < 0.3
        for _ in range(rng.integers(3, 5)):
            tier = "high" if rng.random() < 0.75 else "medium"
            m = m_by_tier[tier].sample(1, random_state=int(rng.integers(1e9))).iloc[0]
            add(
                t0 + timedelta(minutes=float(rng.uniform(0, 55))),
                card,
                device,
                m.merchant_id,
                rng.uniform(8_000, 60_000),
                "card_online",
                owner.email_domain,
                owner.home_country if domestic else rng.choice(["NG", "RU", "BR", "VN"]),
                True,
                "ato",
            )

    # genuine high-value purchases (should be closed, not blocked)
    for card in pick_cards(25):
        owner_id = card_owner[card]
        owner = cust.loc[owner_id]
        m = (
            merchants[merchants.category.isin(["electronics", "travel", "crypto_exchange"])]
            .sample(1, random_state=int(rng.integers(1e9)))
            .iloc[0]
        )
        ts = (START + timedelta(days=float(rng.uniform(3, DAYS)))).replace(hour=int(rng.integers(9, 21)))
        device = new_device() if rng.random() < 0.4 else rng.choice(owner_devices[owner_id])
        add(
            ts,
            card,
            device,
            m.merchant_id,
            rng.uniform(40_000, 140_000),
            "card_online",
            owner.email_domain,
            owner.home_country,
            False,
            "genuine_high_value",
        )

    # genuine travel bursts
    travel = merchants[merchants.category.isin(["restaurants", "travel", "ecommerce", "electronics"])]
    for card in pick_cards(20):
        owner_id = card_owner[card]
        owner = cust.loc[owner_id]
        country = rng.choice(["US", "GB", "SG", "TH", "AE"])
        t0 = (START + timedelta(days=float(rng.uniform(3, DAYS - 1)))).replace(hour=int(rng.integers(0, 23)))
        device = rng.choice(owner_devices[owner_id])
        for _ in range(rng.integers(3, 5)):
            m = travel.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
            add(
                t0 + timedelta(minutes=float(rng.uniform(0, 90))),
                card,
                device,
                m.merchant_id,
                rng.uniform(3_000, 45_000),
                rng.choice(["card_pos", "card_online"]),
                owner.email_domain,
                country,
                False,
                "genuine_travel",
            )

    transactions = pd.DataFrame(txns).sort_values("ts").reset_index(drop=True)
    return {
        "customers": customers,
        "cards": cards,
        "devices": pd.DataFrame(dev_rows),
        "merchants": merchants,
        "transactions": transactions,
        "ground_truth": pd.DataFrame(labels).set_index("txn_id").loc[transactions.txn_id].reset_index(),
    }
