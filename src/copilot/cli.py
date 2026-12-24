"""Command line: copilot data | investigate | eval | mcp"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from copilot.config import get_settings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="copilot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("data", help="generate the database, train the model, write alerts and golden set")
    inv = sub.add_parser("investigate", help="run the agents on one alert")
    inv.add_argument("alert_id")
    inv.add_argument("--approve", action="store_true", help="approve the recommendation after review")
    inv.add_argument("--user", default="cli_user")
    inv.add_argument("--role", default="supervisor", choices=["analyst", "supervisor"])
    ev = sub.add_parser("eval", help="score the copilot on the golden set")
    ev.add_argument("--min-accuracy", type=float, default=None)
    ev.add_argument("--set", choices=["golden", "holdout"], default="golden", help="which labelled set to use")
    sub.add_parser("mcp", help="run the MCP tool server on stdio")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

    if args.cmd == "data":
        from copilot.data.build import build

        print(json.dumps(build(), indent=2))
    elif args.cmd == "investigate":
        from copilot.agents.schemas import Decision
        from copilot.service import decide, investigate

        packet = asyncio.run(investigate(args.alert_id, on_step=lambda n, _: print(f"  done: {n}")))
        print(
            json.dumps(
                {
                    "verdict": packet.state["verdict"],
                    "note": packet.state["note"],
                    "mode": packet.state["mode"],
                    "usage": packet.state.get("usage"),
                },
                indent=2,
            )
        )
        if args.approve:
            out = asyncio.run(decide(packet.thread_id, Decision(decision="approve", user=args.user, role=args.role)))
            print("closed", out["case_id"])
    elif args.cmd == "eval":
        from copilot.config import ROOT
        from copilot.evaluation import run_eval

        path = ROOT / "eval" / f"{args.set}_set.json"
        report = asyncio.run(run_eval(get_settings(), path, set_name=args.set))
        print(json.dumps(report["summary"], indent=2))
        if not report["summary"]["valid_llm_run"]:
            print(
                f"{report['summary']['fallback_cases']} cases fell back to rules: not a valid LLM run", file=sys.stderr
            )
            return 2
        if args.min_accuracy is not None and report["summary"]["decision_accuracy"] < args.min_accuracy:
            print(f"decision accuracy below {args.min_accuracy}", file=sys.stderr)
            return 1
    elif args.cmd == "mcp":
        from copilot.mcp_server import mcp

        mcp.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
