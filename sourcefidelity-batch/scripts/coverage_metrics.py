#!/usr/bin/env python3
"""Report retrieval coverage and Not Judged causes for a batch."""
from __future__ import annotations
import argparse, collections, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import batch_paths

def infer_reason(occurrence):
    if occurrence.get("not_judged_reason"):
        return occurrence["not_judged_reason"]
    note = (occurrence.get("note") or "").casefold()
    if any(word in note for word in ("no entry", "not in the reference", "unresolved identity",
                                     "identity unresolved", "no matching reference")):
        return "identity_unresolved"
    if any(word in note for word in ("403", "blocked", "captcha", "js shell", "login",
                                     "not opened", "pdf", "could not be read", "unreadable")):
        return "source_unreadable"
    if any(word in note for word in ("no supplied", "no extraction", "no source text",
                                     "no window", "no copy", "not supplied")):
        return "no_window"
    return "unspecified"


def collect(root):
    reasons = collections.Counter(); papers = 0; occurrences = 0
    inspected = 0; retrieval_attempts = collections.Counter()
    for folder in batch_paths.paper_folders(root):
        path = folder / "summary.json"
        if not path.is_file():
            continue
        papers += 1
        data = json.load(open(path, encoding="utf-8"))
        occ = data.get("occurrences") or {}
        occurrences += int(occ.get("total", 0) or 0)
        for source in data.get("sources", []) or []:
            if source.get("retrieval") == "retrieved":
                inspected += 1
            retrieval_attempts[source.get("retrieval", "unknown")] += 1
        for occurrence in data.get("not_judged_reasons") and [] or []:
            reasons[occurrence] += 1
    not_judged = {}
    for folder in batch_paths.paper_folders(root):
        path = folder / "findings.json"
        if not path.is_file():
            continue
        data = json.load(open(path, encoding="utf-8"))
        for occurrence in data.get("occurrences", []) or []:
            if occurrence.get("judgment") == "Not Judged":
                reasons[infer_reason(occurrence)] += 1
    try:
        import audit_task_freshness
        stale = len(audit_task_freshness.scan(root))
    except Exception:
        stale = 0
    try:
        plan = json.load(open(os.path.join(root, "_work", "recovery-plan.json"),
                             encoding="utf-8"))
        recoverable = int(plan.get("recoverable", 0) or 0)
    except (OSError, ValueError):
        recoverable = 0
    return {"papers": papers, "occurrences": occurrences,
            "stale_tasks": stale,
            "recoverable_not_judged": recoverable,
            "inspected_sources": inspected,
            "retrieval_attempts": dict(retrieval_attempts),
            "not_judged_by_reason": dict(reasons),
            "not_judged_total": sum(reasons.values())}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    result = collect(os.path.abspath(args.batch))
    path = args.out or os.path.join(args.batch, "_work", "coverage-metrics.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(result, open(path, "w", encoding="utf-8"), indent=1)
    print(json.dumps(result, indent=1))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
