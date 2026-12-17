#!/usr/bin/env python3
"""R141: resolve URL-less web references from a host-search result file.

    python3 -I resolve_web_references.py --batch ROOT [--host-search FILE]

Reads/generates `_work/web-search-plan.json`, ranks supplied host-search
candidates with the R142 identity gate, fetches only accepted URLs through the
existing web stack, and records route/query/status/limitation per work.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
import prefetch_web  # noqa: E402
import fetch_web_sources as fws  # noqa: E402
import web_cache  # noqa: E402
import registry_store  # noqa: E402
from sourcefidelity_core import web_candidates  # noqa: E402

VERSION = "web-resolution-v1"


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def _results_by_key(payload):
    grouped = {}
    if isinstance(payload, dict):
        sources = payload.get("sources") if isinstance(payload.get("sources"), dict) else payload
        for key, value in sources.items():
            rows = value.get("results") if isinstance(value, dict) else value
            if isinstance(rows, list):
                grouped[key] = rows
        for row in payload.get("results") or []:
            if isinstance(row, dict) and row.get("source_key"):
                grouped.setdefault(row["source_key"], []).append(row)
    elif isinstance(payload, list):
        for row in payload:
            if isinstance(row, dict) and row.get("source_key"):
                grouped.setdefault(row["source_key"], []).append(row)
    return grouped


def resolve(root, host_search="", dry_run=False):
    plan = load(os.path.join(root, "_work", "web-search-plan.json"), {})
    works_plan = plan.get("works") if isinstance(plan, dict) else []
    if not works_plan:
        works_plan = prefetch_web.search_plan(root)
    grouped = _results_by_key(load(host_search, {}) if host_search else {})
    registry = load(os.path.join(root, "source_registry.json"), {})
    works = registry.get("works", {})
    records = []
    accepted_urls = {}
    for item in works_plan:
        key = item.get("source_key", "")
        record = works.get(key) or {}
        identity = {**(record.get("identity") or {}),
                    "title": item.get("title") or (record.get("identity") or {}).get("title", ""),
                    "author": item.get("author") or (record.get("identity") or {}).get("author", ""),
                    "year": item.get("year") or (record.get("identity") or {}).get("year", "")}
        queries = item.get("queries") or [item.get("query", "")]
        row = {"source_key": key, "search_query": queries,
               "web_identity_route": "", "candidate_url": "",
               "retrieval_status": "search_required", "access_limitation": ""}
        candidates = grouped.get(key) or []
        if not candidates:
            row["access_limitation"] = "no host-search results supplied"
            records.append(row)
            continue
        ranked = web_candidates.rank(identity, candidates)
        accepted = web_candidates.accepted(ranked)
        if not accepted:
            statuses = [row2.get("status") for row2 in ranked]
            row["retrieval_status"] = "ambiguous_or_rejected"
            row["access_limitation"] = ", ".join(sorted(set(statuses)))
            row["ranked"] = ranked
            records.append(row)
            continue
        top = accepted[0]
        row["candidate_url"] = top["url"]
        row["web_identity_route"] = "host_search_identity_gate"
        row["ranked"] = ranked
        if dry_run:
            row["retrieval_status"] = "accepted_dry_run"
            records.append(row)
            continue
        accepted_urls[top["url"]] = key
        row["retrieval_status"] = "accepted"
        records.append(row)
    if accepted_urls and not dry_run:
        fws.fetch_urls(root, accepted_urls, allow_wayback=True)
        for row in records:
            if row["candidate_url"] in accepted_urls:
                text, meta = web_cache.text_for(root, row["candidate_url"])
                row["retrieval_status"] = ("retrieved" if text
                                           else meta.get("classification", "not_retrieved"))
                row["access_limitation"] = meta.get("limitation", "")

        def update(payload):
            works2 = payload.setdefault("works", {})
            for url, key in accepted_urls.items():
                record = works2.get(key)
                if record:
                    record.setdefault("identity", {})["url"] = url
            return sorted(accepted_urls.values())

        registry_store.mutate(root, update)
    statuses = [row["retrieval_status"] for row in records]
    ranked_statuses = [item.get("status") for row in records
                       for item in (row.get("ranked") or [])]
    report = {"schema": VERSION, "records": records,
              "counts": {
                  "planned": len(works_plan),
                  "accepted": len(accepted_urls),
                  "identified": sum(1 for status in statuses
                                    if status in ("accepted", "retrieved", "accepted_dry_run")),
                  "retrieved": sum(1 for status in statuses if status == "retrieved"),
                  "blocked": sum(1 for status in statuses
                                 if status in ("blocked", "limited", "access_blocked")),
                  "ambiguous": sum(1 for status in statuses if status == "ambiguous_or_rejected"),
                  "reposted": sum(1 for status in ranked_statuses if status == "alternate_repost"),
                  "rejected": sum(1 for status in ranked_statuses if status == "rejected"),
                  "search_required": sum(1 for status in statuses if status == "search_required"),
                  "unresolved": sum(1 for status in statuses
                                    if status not in ("retrieved", "accepted_dry_run"))}}
    path = os.path.join(root, "_work", "web-resolution.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--host-search", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.batch)
    report = resolve(root, args.host_search, args.dry_run)
    print(json.dumps({"out": os.path.join(root, "_work", "web-resolution.json"),
                      "counts": report["counts"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
