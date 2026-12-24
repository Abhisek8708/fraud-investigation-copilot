"""Golden-set evaluation. Runs on a throwaway copy of the database so cases and audit rows never leak."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from copilot.config import ROOT, Settings
from copilot.service import investigate
from copilot.tools import TOOL_NAMES

GOLDEN = ROOT / "eval" / "golden_set.json"
REPORTS = ROOT / "reports"


def _rate(num: int, den: int) -> float:
    return round(num / den, 3) if den else 0.0


async def run_eval(
    settings: Settings, golden_path: Path = GOLDEN, write_reports: bool = True, set_name: str = "golden"
) -> dict:
    gold = json.loads(golden_path.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / "eval.db"
        shutil.copy(settings.db_path, tmp_db)
        s = replace(settings, db_path=tmp_db, checkpoint_path=Path(tmp) / "ckpt.db")
        rows = []
        # Pace LLM runs to stay inside free-tier rate limits (tokens per minute).
        delay = float(os.getenv("EVAL_CASE_DELAY_S", "0")) if settings.llm_provider != "offline" else 0.0
        for i, case in enumerate(gold):
            if delay and i:
                await asyncio.sleep(delay)
            t0 = time.perf_counter()
            packet = await investigate(case["alert_id"], s)
            st = packet.state
            usage = st.get("usage", [])
            rows.append(
                {
                    **case,
                    "predicted_action": st["verdict"]["action"],
                    "confidence": st["verdict"]["confidence"],
                    "ring_suspected": st["verdict"]["ring_suspected"],
                    "correct": st["verdict"]["action"] == case["expected_action"],
                    "evidence_complete": set(TOOL_NAMES) <= set(st.get("tools_called", [])),
                    "grounded": not st.get("ungrounded"),
                    "mode": st["mode"],
                    "errors": st.get("errors", []),
                    "tokens_in": sum(u["input_tokens"] for u in usage),
                    "tokens_out": sum(u["output_tokens"] for u in usage),
                    "cost_usd": round(sum(u["cost_usd"] for u in usage), 6),
                    "latency_s": round(time.perf_counter() - t0, 2),
                }
            )
    fraud = [r for r in rows if r["is_fraud"]]
    genuine = [r for r in rows if not r["is_fraud"]]
    rings = [r for r in rows if r["pattern"] == "ring"]
    summary = {
        "cases": len(rows),
        "mode": settings.llm_provider if settings.llm_provider == "offline" else settings.llm_model,
        "decision_accuracy": _rate(sum(r["correct"] for r in rows), len(rows)),
        "fraud_recall": _rate(sum(r["predicted_action"] == "block_card" for r in fraud), len(fraud)),
        "false_escalation_rate": _rate(sum(r["predicted_action"] == "block_card" for r in genuine), len(genuine)),
        "genuine_sent_to_monitor": _rate(sum(r["predicted_action"] == "monitor" for r in genuine), len(genuine)),
        "ring_detection": _rate(sum(r["ring_suspected"] for r in rings), len(rings)),
        "evidence_completeness": _rate(sum(r["evidence_complete"] for r in rows), len(rows)),
        "groundedness": _rate(sum(r["grounded"] for r in rows), len(rows)),
        "fallback_cases": sum(r["mode"] == "fallback" for r in rows),
        # An LLM run where cases fell back to the rules does not measure the LLM.
        "valid_llm_run": settings.llm_provider == "offline" or not any(r["mode"] == "fallback" for r in rows),
        "avg_latency_s": round(sum(r["latency_s"] for r in rows) / len(rows), 2),
        "avg_tokens_per_case": round(sum(r["tokens_in"] + r["tokens_out"] for r in rows) / len(rows)),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
    }
    report = {"summary": summary, "cases": rows}
    if write_reports:
        REPORTS.mkdir(exist_ok=True)
        # Offline baseline and LLM runs keep separate reports so one never overwrites the other.
        stem = "eval_report" if settings.llm_provider == "offline" else "eval_report_llm"
        if set_name != "golden":
            stem += f"_{set_name}"
        (REPORTS / f"{stem}.json").write_text(json.dumps(report, indent=2))
        who = "offline rules" if settings.llm_provider == "offline" else settings.llm_model
        title = f"Evaluation report: {who}, {set_name} set ({len(rows)} cases)"
        lines = [f"# {title}", ""]
        if not summary["valid_llm_run"]:
            lines += [
                f"> **Not a valid LLM result:** {summary['fallback_cases']} of {len(rows)} cases fell back to the "
                "rules (usually the provider's daily request limit). Rerun when the limit resets.",
                "",
            ]
        lines += ["| Metric | Value |", "| --- | --- |"]
        lines += [f"| {k} | {v} |" for k, v in summary.items()]
        lines += [
            "",
            "## Misclassified cases",
            "",
            "| Alert | Pattern | Expected | Predicted |",
            "| --- | --- | --- | --- |",
        ]
        lines += [
            f"| {r['alert_id']} | {r['pattern']} | {r['expected_action']} | {r['predicted_action']} |"
            for r in rows
            if not r["correct"]
        ] or ["| none | | | |"]
        (REPORTS / f"{stem}.md").write_text("\n".join(lines) + "\n")
    return report
