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
                              "reason": "extraction changed since task build"})
    return stale

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--stale", action="store_true")
    ap.add_argument("--fail", action="store_true")
    args = ap.parse_args()
    stale = scan(os.path.abspath(args.batch))
    print(json.dumps({"stale": len(stale), "items": stale}, indent=1))
    return 1 if args.fail and stale else 0

if __name__ == "__main__":
    raise SystemExit(main())
