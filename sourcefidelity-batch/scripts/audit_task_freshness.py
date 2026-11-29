#!/usr/bin/env python3
"""Report tasks whose source extraction or registry changed after build."""
from __future__ import annotations
import argparse, hashlib, json, os

def sha(path):
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return ""

def stale_task(root, task):
    stale = []
    current = sha(os.path.join(root, "source_registry.json"))
    if task.get("registry_sha256") and task["registry_sha256"] != current:
        stale.append("registry changed since task build")
    for rid, source in (task.get("sources") or {}).items():
        expected = source.get("extraction_sha256")
        extraction = source.get("extraction") or ""
        if expected and extraction and sha(extraction) != expected:
            stale.append(f"{rid}: extraction changed since task build")
    return stale


def stale_sources(task):
    changed = set()
    for rid, source in (task.get("sources") or {}).items():
        expected = source.get("extraction_sha256")
        extraction = source.get("extraction") or ""
        if expected and extraction and sha(extraction) != expected:
            changed.add((rid, source.get("source_key", "")))
    return changed


def recovery_scope(root, paper, keys):
    """Occurrences citing changed keys that are still Not Judged."""
    findings_path = os.path.join(root, paper, "findings.json")
    try:
        findings = json.load(open(findings_path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    refs = {ref.get("id"): ref.get("source_key", "")
            for ref in findings.get("references", []) or []}
    scope = []
    for occurrence in findings.get("occurrences", []) or []:
        if occurrence.get("judgment") != "Not Judged":
            continue
        cited = {refs.get(rid, "") for rid in occurrence.get("cited_r_ids", []) or []}
        if cited & set(keys):
            scope.append(occurrence.get("id"))
    return scope


def scan(root):
    stale = []
    work = os.path.join(root, "_work")
    if not os.path.isdir(work):
        return stale
    for name in sorted(os.listdir(work)):
        path = os.path.join(work, name, "task.json")
        if not os.path.isfile(path):
            continue
        task = json.load(open(path, encoding="utf-8"))
        current = sha(os.path.join(root, "source_registry.json"))
        if task.get("registry_sha256") and task["registry_sha256"] != current:
            stale.append({"paper": name, "source": "registry",
                          "reason": "registry changed since task build"})
        for rid, source in (task.get("sources") or {}).items():
            expected = source.get("extraction_sha256")
            extraction = source.get("extraction") or ""
            if expected and extraction and sha(extraction) != expected:
                stale.append({"paper": name, "source": rid,
                              "source_key": source.get("source_key", ""),
                              "reason": "extraction changed since task build"})
    return stale

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--stale", action="store_true")
    ap.add_argument("--fail", action="store_true")
    ap.add_argument("--plan", action="store_true",
                    help="write _work/recovery-plan.json with recoverable C IDs")
    args = ap.parse_args()
    root = os.path.abspath(args.batch)
    stale = scan(root)
    for item in stale:
        if item.get("source_key"):
            item["scope"] = recovery_scope(root, item["paper"], {item["source_key"]})
    plan = {"schema": "retrieval-recovery-plan-v1", "stale": stale,
            "recoverable": sum(len(item.get("scope") or []) for item in stale)}
    if args.plan:
        path = os.path.join(root, "_work", "recovery-plan.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(plan, open(path, "w", encoding="utf-8"), indent=1)
        print(json.dumps(plan, indent=1))
    else:
        print(json.dumps({"stale": len(stale), "items": stale}, indent=1))
    return 1 if args.fail and stale else 0

if __name__ == "__main__":
    raise SystemExit(main())
