#!/usr/bin/env python3
"""Extract token/cost/wall/call metrics from DSH session JSONL logs (R198)."""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
from sourcefidelity_core import efficiency_metrics  # noqa: E402

DEFAULT_PRICING = {"input_per_million": 0.15, "cache_read_per_million": 0.003,
                   "output_per_million": 0.6}


def _events(path):
    if str(path).endswith(".zstd"):
        raw = subprocess.run(["zstdcat", str(path)], capture_output=True,
                             text=True, check=True).stdout
    else:
        with open(path, encoding="utf-8") as handle:
            raw = handle.read()
    for line in raw.splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            continue


def metrics_from_sessions(paths, pricing=None, max_calls=None):
    """Sum assistant usage, calls, request max and global wall span."""
    pricing = pricing or DEFAULT_PRICING
    input_tokens = output_tokens = cache_tokens = cache_write_tokens = 0
    calls = max_request = 0
    starts, ends, models = [], [], set()
    for path in paths:
        for event in _events(path):
            if max_calls and calls >= int(max_calls):
                break
            if event.get("type") == "session" and event.get("createdAt"):
                starts.append(int(event["createdAt"]))
            if event.get("time"):
                ends.append(int(event["time"]))
            if event.get("type") == "subagent/descriptor":
                if event.get("data", {}).get("agentModel"):
                    models.add(event["data"]["agentModel"])
            if event.get("type") != "assistant/message":
                continue
            usage = (event.get("data") or {}).get("usage") or {}
            if not usage:
                continue
            values = {key: int(usage.get(key) or 0) for key in
                      ("inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens")}
            input_tokens += values["inputTokens"]
            output_tokens += values["outputTokens"]
            cache_tokens += values["cacheReadTokens"]
            cache_write_tokens += values["cacheWriteTokens"]
            calls += 1
            max_request = max(max_request,
                              values["inputTokens"] + values["cacheReadTokens"]
                              + values["cacheWriteTokens"])
    prompt_tokens = input_tokens + cache_tokens + cache_write_tokens
    cost = round((input_tokens * float(pricing.get("input_per_million", 0))
                  + cache_tokens * float(pricing.get("cache_read_per_million", 0.003))
                  + cache_write_tokens * float(pricing.get("input_per_million", 0))
                  + output_tokens * float(pricing.get("output_per_million", 0))) / 1_000_000, 6)
    wall = round((max(ends) - min(starts)) / 1000, 1) if starts and ends else 0.0
    return {"schema": "session-metrics-v1", "sessions": len(list(paths)),
            "prompt_tokens": prompt_tokens, "input_tokens": input_tokens,
            "completion_tokens": output_tokens, "cached_tokens": cache_tokens,
            "cache_write_tokens": cache_write_tokens, "cost_usd": cost,
            "wall_seconds": wall, "max_request_tokens": max_request,
            "model_calls": calls, "models": sorted(models),
            "pricing": pricing}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sessions", nargs="+", required=True,
                    help="session JSONL paths or glob patterns")
    ap.add_argument("--pricing", default="",
                    help="JSON pricing object; defaults to recorded 2026-11-17 rates")
    ap.add_argument("--out", default="")
    ap.add_argument("--max-calls", type=int, default=0,
                    help="stop after this many assistant usage events (e.g. first review phase)")
    args = ap.parse_args(argv)
    paths = []
    for pattern in args.sessions:
        paths.extend(sorted(glob.glob(pattern) or [pattern]))
    pricing = json.load(open(args.pricing, encoding="utf-8")) if args.pricing else None
    result = metrics_from_sessions(paths, pricing, args.max_calls or None)
    text = json.dumps(result, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
