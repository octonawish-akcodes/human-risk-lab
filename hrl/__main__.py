"""CLI: python -m hrl run | ask "question" | serve"""
from __future__ import annotations

import argparse
import json

from . import pipeline
from . import site as report


def main() -> None:
    p = argparse.ArgumentParser(prog="hrl", description="Human Risk Lab")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="simulate, analyse and build the dashboard")
    r.add_argument("--llm", action="store_true", help="also score Claude on the survey themes (needs an Anthropic API key)")
    a = sub.add_parser("ask", help="ask the agent a question (needs an Anthropic API key)")
    a.add_argument("question")
    a.add_argument("--json", action="store_true")
    args = p.parse_args()

    if args.cmd == "run":
        results = pipeline.run(use_llm=args.llm)
        print("dashboard:", report.render(results))
        for c in results["checks"]:
            print(("  ✓ " if c["recovered"] else "  ✗ ") + c["planted"] + " — " + c["found"])
    elif args.cmd == "ask":
        from .agent import ask
        res = ask(args.question)
        if args.json:
            print(json.dumps(res.__dict__, indent=2, default=str))
        else:
            print(res.answer)
            print(f"\n[{len(res.queries)} queries · {res.steps} steps · {res.input_tokens:,} in / {res.output_tokens:,} out tokens · {res.seconds}s]")


if __name__ == "__main__":
    main()
