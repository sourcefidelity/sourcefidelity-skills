#!/usr/bin/env python3
"""R198/R199 matched efficiency benchmark table from supplied metric JSON files."""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
from sourcefidelity_core import efficiency_metrics  # noqa: E402


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def run(app_path, direct_path, bounded_path, adoption_path=None, pricing=None):
    app = load(app_path)
    direct = load(direct_path)
    bounded = load(bounded_path)
    for row in (app, direct, bounded):
        if pricing:
            row.setdefault("pricing", pricing)
        if row.get("cost_usd") is None and "prompt_tokens" in row:
            row["cost_usd"] = efficiency_metrics.compute_cost(
                row.get("prompt_tokens", 0), row.get("completion_tokens", 0),
                row.get("cached_tokens", 0),
                float((row.get("pricing") or {}).get("input", 0) if isinstance(
                    row.get("pricing"), dict) else 0),
                float((row.get("pricing") or {}).get("output", 0) if isinstance(
                    row.get("pricing"), dict) else 0))
    comparison = efficiency_metrics.matched_benchmark(app, direct, bounded)
    adoption = efficiency_metrics.adoption_bar(bounded)
    if adoption_path:
        with open(adoption_path, encoding="utf-8") as handle:
            adoption = efficiency_metrics.adoption_bar(json.load(handle))
    comparison["adoption"] = adoption
    return comparison


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--app", required=True)
    ap.add_argument("--skill-direct", required=True)
    ap.add_argument("--skill-bounded", required=True)
    ap.add_argument("--adoption-metrics", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    result = run(args.app, args.skill_direct, args.skill_bounded,
                 args.adoption_metrics or None)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(text)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
