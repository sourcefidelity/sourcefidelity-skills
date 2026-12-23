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
from sourcefidelity_core import app_metrics_adapter  # noqa: E402


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def run(app_path, direct_path, bounded_path, adoption_path=None, pricing=None,
        app_report_path=None):
    direct = load(direct_path)
    bounded = load(bounded_path)
    app_adapter = None
    if app_report_path:
        metadata = {key: direct.get(key) for key in
                    ("paper_id", "model", "pricing", "cache_state")}
        app_adapter = app_metrics_adapter.from_app_report(
            load(app_report_path), **metadata)
        app = app_adapter["row"]
    else:
        app = load(app_path)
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
    if app_adapter is not None:
        comparison["app_adapter"] = {
            "schema": app_adapter["schema"], "partial": app_adapter["partial"],
            "missing_fields": app_adapter["missing_fields"],
            "notes": app_adapter["notes"]}
    return comparison


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--app", default="")
    ap.add_argument("--app-report", default="",
                    help="app single-run metrics report (llm_by_model/processing_stages)")
    ap.add_argument("--skill-direct", required=True)
    ap.add_argument("--skill-bounded", required=True)
    ap.add_argument("--adoption-metrics", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    if not args.app and not args.app_report:
        ap.error("--app or --app-report is required")
    result = run(args.app, args.skill_direct, args.skill_bounded,
                 args.adoption_metrics or None,
                 app_report_path=args.app_report or None)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(text)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
