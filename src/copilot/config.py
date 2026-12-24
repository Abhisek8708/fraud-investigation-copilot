"""Runtime settings, read once from the environment (and .env if present)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(default_factory=lambda: Path(os.getenv("COPILOT_DB", ROOT / "data" / "copilot.db")))
    checkpoint_path: Path = field(
        default_factory=lambda: Path(os.getenv("COPILOT_CHECKPOINTS", ROOT / "data" / "checkpoints.db"))
    )
    artifacts_dir: Path = field(default_factory=lambda: Path(os.getenv("COPILOT_ARTIFACTS", ROOT / "artifacts")))
    seed: int = int(os.getenv("COPILOT_SEED", 42))

    # LLM
    llm_provider: str = os.getenv("LLM_PROVIDER", "offline")  # offline | groq | openai | gemini
    llm_model: str = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    llm_temperature: float = _f("LLM_TEMPERATURE", 0.0)
    llm_timeout_s: float = _f("LLM_TIMEOUT_S", 30)
    max_output_tokens: int = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", 1500))  # includes reasoning tokens
    reasoning_effort: str = os.getenv("LLM_REASONING_EFFORT", "low")  # gpt-oss models: low | medium | high

    # FinOps (USD per million tokens) and guard rails
    price_in_per_m: float = _f("PRICE_INPUT_PER_M", 0.15)
    price_out_per_m: float = _f("PRICE_OUTPUT_PER_M", 0.60)
    daily_budget_usd: float = _f("DAILY_BUDGET_USD", 1.0)

    # Tool transport: mcp (stdio MCP server) | direct (in-process, same functions)
    tool_transport: str = os.getenv("TOOL_TRANSPORT", "mcp")
    # If the MCP server cannot start, use direct tool calls instead of failing (set 0 to fail fast).
    mcp_fallback_direct: bool = os.getenv("MCP_FALLBACK_DIRECT", "1") == "1"

    # Policy
    alert_threshold: float = _f("ALERT_THRESHOLD", 0.7)
    supervisor_amount_inr: float = _f("SUPERVISOR_AMOUNT_INR", 25_000)


def get_settings() -> Settings:
    return Settings()
