#!/usr/bin/env python3
"""R150/R153 reference-list correspondence audit for one paper.

    python3 -I reference_audit.py --batch ROOT --paper PID [--out FILE]

Reads work findings/inventory/task and writes `_work/<paper>/reference-correspondence.json`.
Full texts from the registry are used only for R153 U cross-linking; they never
change B counts.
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
import batch_paths  # noqa: E402
from sourcefidelity_core import reference_correspondence as rc  # noqa: E402


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def source_texts_for(root, findings):
    registry = load(os.path.join(root, "source_registry.json"), {}).get("works", {})
    texts = {}
    wanted = set()
    for ref in (findings or {}).get("references", []) or []:
        if ref.get("source_key"):
            wanted.add(ref["source_key"])
        if ref.get("id"):
            wanted.add(ref["id"])
    for key in wanted:
        rec = registry.get(key) or {}
        path = rec.get("extraction") or rec.get("open_text")
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    texts[key] = handle.read()
            except OSError:
                pass
    return texts


def run(root, paper, out=""):
    work = batch_paths.artifact(os.path.join(root, "_work"), paper)
    findings = load(os.path.join(work, "findings.json"), {})
    inventory = load(os.path.join(work, "inventory.json"), {})
    task = load(os.path.join(work, "task.json"), {})
    report = rc.audit(findings, inventory, task, source_texts_for(root, findings))
    path = out or os.path.join(work, "reference-correspondence.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    return {"paper": paper, "out": path, **report["counts"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--batch", required=True)
    ap.add_argument("--paper", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    print(json.dumps(run(os.path.abspath(args.batch), args.paper, args.out), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
