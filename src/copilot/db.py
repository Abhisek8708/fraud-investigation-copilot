"""Database access. Agents get a read-only engine; only the orchestrator writes cases and audit rows."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY, signup_date TEXT, home_country TEXT, email_domain TEXT
);
CREATE TABLE IF NOT EXISTS cards (
    card_id TEXT PRIMARY KEY, customer_id TEXT REFERENCES customers, card_type TEXT, last4 TEXT, issued_date TEXT
);
CREATE TABLE IF NOT EXISTS devices (device_id TEXT PRIMARY KEY, device_type TEXT, os TEXT);
CREATE TABLE IF NOT EXISTS merchants (
    merchant_id TEXT PRIMARY KEY, category TEXT, country TEXT, risk_tier TEXT
);
CREATE TABLE IF NOT EXISTS transactions (
    txn_id TEXT PRIMARY KEY, ts TEXT, card_id TEXT REFERENCES cards, device_id TEXT REFERENCES devices,
    merchant_id TEXT REFERENCES merchants, amount REAL, channel TEXT, email_domain TEXT, ip_country TEXT
);
CREATE INDEX IF NOT EXISTS ix_txn_card_ts ON transactions(card_id, ts);
CREATE INDEX IF NOT EXISTS ix_txn_device ON transactions(device_id);
CREATE INDEX IF NOT EXISTS ix_txn_email ON transactions(email_domain);
-- labels used only by training and evaluation, never by agent tools
CREATE TABLE IF NOT EXISTS ground_truth (
    txn_id TEXT PRIMARY KEY REFERENCES transactions, is_fraud INTEGER, pattern TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY, txn_id TEXT REFERENCES transactions, score REAL, top_reasons TEXT,
    status TEXT DEFAULT 'open', created_ts TEXT
);
CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY, alert_id TEXT REFERENCES alerts, thread_id TEXT, action TEXT, confidence REAL,
    ring_suspected INTEGER, note TEXT, decision TEXT, decided_by TEXT, role TEXT, mode TEXT,
    -- latency_s = agent processing time, excludes human review
    tokens_in INTEGER, tokens_out INTEGER, cost_usd REAL, latency_s REAL, created_ts TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, thread_id TEXT, alert_id TEXT, actor TEXT, event TEXT,
    detail TEXT
);
"""


def write_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{path}", future=True)


def read_engine(path: Path) -> Engine:
    """SQLite opened with mode=ro: any INSERT/UPDATE/DELETE fails at the driver level."""
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run `make data` first.")
    eng = create_engine(f"sqlite:///file:{path}?mode=ro&uri=true", future=True)

    @event.listens_for(eng, "connect")
    def _ro(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA query_only = ON")

    return eng


def create_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        for stmt in filter(None, (s.strip() for s in SCHEMA.split(";"))):
            conn.execute(text(stmt))
