"""LLM access with token accounting and a daily budget guard."""

from __future__ import annotations

import time
from dataclasses import dataclass

from pydantic import BaseModel

from copilot.config import Settings


@dataclass
class Usage:
    step: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_s: float

    def as_dict(self) -> dict:
        return self.__dict__.copy()


class BudgetExceeded(RuntimeError):
    pass


def cost(settings: Settings, tokens_in: int, tokens_out: int) -> float:
    return round(tokens_in / 1e6 * settings.price_in_per_m + tokens_out / 1e6 * settings.price_out_per_m, 6)


def chat_model(settings: Settings):
    common = {
        "temperature": settings.llm_temperature,
        "max_tokens": settings.max_output_tokens,
        "timeout": settings.llm_timeout_s,
        "max_retries": 2,
    }
    if settings.llm_provider == "groq":
        from langchain_groq import ChatGroq

        extra = {}
        if settings.llm_model.startswith("openai/gpt-oss"):
            # Reasoning models spend output tokens on thinking; keep it short and hide it from the answer.
            extra = {"reasoning_effort": settings.reasoning_effort, "reasoning_format": "hidden"}
        return ChatGroq(model=settings.llm_model, **common, **extra)
    if settings.llm_provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=settings.llm_model, **common)
    if settings.llm_provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        common["max_output_tokens"] = common.pop("max_tokens")
        return ChatGoogleGenerativeAI(model=settings.llm_model, **common)
    raise ValueError(f"unsupported LLM_PROVIDER {settings.llm_provider}")


def structured_call(
    settings: Settings, step: str, schema: type[BaseModel], system: str, user: str
) -> tuple[BaseModel, Usage]:
    model = chat_model(settings).with_structured_output(schema, include_raw=True)
    t0 = time.perf_counter()
    out = model.invoke([("system", system), ("human", user)])
    latency = round(time.perf_counter() - t0, 3)
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"{step}: model output failed validation: {out.get('parsing_error')}")
    meta = getattr(out["raw"], "usage_metadata", None) or {}
    tin, tout = int(meta.get("input_tokens", 0)), int(meta.get("output_tokens", 0))
    return out["parsed"], Usage(step, settings.llm_model, tin, tout, cost(settings, tin, tout), latency)
