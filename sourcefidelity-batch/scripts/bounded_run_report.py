#!/usr/bin/env python3
"""R199 bounded-transcript run report: projection, token/cost/time metrics, gate."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
from sourcefidelity_core import context_projection  # noqa: E402
from sourcefidelity_core import efficiency_metrics  # noqa: E402


def build(messages, pricing=None, completion_tokens=0, cached_tokens=0,
          wall_seconds=0.0, model_calls=0, tool_seconds=0.0,
          main_context_full_source=False):
    """Build a non-null bounded-run report from supplied transcript/timing data."""
    projected, stats = context_projection.project_messages(messages)
    pricing = pricing or {}
    prompt_tokens = stats["after_tokens"]
    cost = efficiency_metrics.compute_cost(
        prompt_tokens, completion_tokens, cached_tokens,
        float(pricing.get("input_per_million", 0)),
        float(pricing.get("output_per_million", 0)))
    max_request = max((context_projection.estimate_tokens(
        str(row.get("content") or "")) for row in projected), default=0)
    report = {
        "schema": "bounded-run-report-v1",
        "valid": True,
        "projection": stats,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": int(completion_tokens),
        "cached_tokens": int(cached_tokens),
        "cost_usd": cost,
        "wall_seconds": round(float(wall_seconds), 3),
        "max_request_tokens": max_request,
        "model_calls": int(model_calls),
        "tool_seconds": round(float(tool_seconds), 3),
        "main_context_full_source": bool(main_context_full_source),
        "no_full_source_in_main_context": not bool(main_context_full_source),
    }
    for field in ("prompt_tokens", "completion_tokens", "cached_tokens", "cost_usd",
                  "wall_seconds", "max_request_tokens", "model_calls", "tool_seconds"):
        if report.get(field) is None:
            report["valid"] = False
    report["adoption"] = efficiency_metrics.adoption_bar({
        "gold_verdicts": 0, "bibliography_complete": False,
        "wall_minutes": report["wall_seconds"] / 60,
        "cost_usd": report["cost_usd"],
        "max_request_tokens": report["max_request_tokens"],
        "main_context_full_source": report["main_context_full_source"],
        "stable_runs": 0, "verdict_differences": 0})
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--pricing", default="",
                    help="JSON {input_per_million, output_per_million}")
    ap.add_argument("--completion-tokens", type=int, default=0)
    ap.add_argument("--cached-tokens", type=int, default=0)
    ap.add_argument("--wall-seconds", type=float, default=0.0)
    ap.add_argument("--model-calls", type=int, default=0)
    ap.add_argument("--tool-seconds", type=float, default=0.0)
    args = ap.parse_args(argv)
    payload = json.load(open(args.transcript, encoding="utf-8"))
    messages = payload.get("messages", payload) if isinstance(payload, dict) else payload
    pricing = json.load(open(args.pricing, encoding="utf-8")) if args.pricing else {}
    started = time.monotonic()
    report = build(messages, pricing, args.completion_tokens, args.cached_tokens,
                   args.wall_seconds, args.model_calls, args.tool_seconds)
    report["report_seconds"] = round(time.monotonic() - started, 3)
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(text)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
