#!/usr/bin/env python3
"""Route claims deterministically before a model call.

    route_claims.py --batch ROOT --paper PID [--cache FILE] [--out FILE]

Writes `_work/<paper>/claim-routes.json`. A route may skip a missing packet or
reuse an identical validated record; it never skips a claim judgment merely
because the reading-gate checks pass. `model_gate` marks risky/inconclusive
gate cases for the bounded gate call.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
import batch_paths  # noqa: E402
from sourcefidelity_core import fast_paths  # noqa: E402


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, value):
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = Path(path + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    os.replace(temporary, path)


def enrich_routes(task, routes):
    """Attach identity/no-window causes before any model call."""
    citations = {c.get("id"): c for c in
                 ((task.get("candidates") or {}).get("citations") or [])}
    sources = task.get("sources") or {}
    missing = []
    for route in routes.get("routes", []):
        citation = citations.get(route.get("citation_id"), {})
        refs = list(citation.get("likely_r_ids") or [])
        for member in citation.get("reference_members") or []:
            if member.get("r_id") and member["r_id"] not in refs:
                refs.append(member["r_id"])
        if not refs:
            route["route"] = "identity"
            route["model_judgment"] = False
            route["not_judged_reason"] = "no_reference_entry"
            missing.append(route["citation_id"])
            continue
        identities = [sources.get(rid, {}) for rid in refs]
        if any(source.get("identity_status") in ("", "unresolved") for source in identities):
            route["route"] = "identity"
            route["model_judgment"] = False
            route["not_judged_reason"] = "identity_unresolved"
            continue
        if not route.get("window_count"):
            route["route"] = "no_window"
            route["not_judged_reason"] = "no_window"
    routes["missing_reference_entries"] = missing
    return routes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--paper", required=True)
    ap.add_argument("--cache", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    work = batch_paths.artifact(os.path.join(os.path.abspath(args.batch), "_work"), args.paper)
    task = load(os.path.join(work, "task.json"), {})
    cache = load(args.cache or os.path.join(work, "claim-cache.json"), {})
    routes = enrich_routes(task, fast_paths.build_routes(task, cache))
    path = args.out or os.path.join(work, "claim-routes.json")
    write_json(path, routes)
    missing = routes.get("missing_reference_entries") or []
    missing_path = os.path.join(work, "missing-references.json")
    write_json(missing_path, {"paper": args.paper,
                              "category_a_candidates": missing})
    print(json.dumps({"paper": args.paper, "routes": path,
                      "missing_reference_entries": len(missing),
                      **routes["counts"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
