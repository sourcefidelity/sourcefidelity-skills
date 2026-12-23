#!/usr/bin/env python3
"""R205 compact dossier for the reference/uncited completeness reviewer.

    reference_dossier.py --root ROOT --paper paper --out FILE
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def build(root, paper="paper"):
    root = Path(root)
    work = root / "_work" / paper
    folder = root / paper

    def load(path, default=None):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {} if default is None else default

    findings = load(folder / "findings.json")
    inventory = load(folder / "inventory.json")
    candidates = load(work / "candidates.json")
    task = load(work / "task.json")
    registry = load(root / "source_registry.json").get("works", {})
    metadata = {}
    for rid, source in (task.get("sources") or {}).items():
        record = registry.get(source.get("source_key")) or {}
        metadata[rid] = {
            "source_key": source.get("source_key"),
            "identity": source.get("identity") or record.get("identity"),
            "work_kind": source.get("work_kind"),
            "page_range": source.get("page_range"),
            "scope_status": source.get("scope_status"),
            "extraction_available": bool(source.get("extraction")),
        }
    return {
        "paper_paragraphs": [{"id": p.get("id"), "text": p.get("text")}
                             for p in candidates.get("paragraphs", [])],
        "references": [{"id": r.get("id"), "verbatim": r.get("verbatim")}
                       for r in inventory.get("references", [])],
        "source_metadata": metadata,
        "current_summary": {key: findings.get("summary", {}).get(key)
                            for key in ("category_a", "category_b", "hyperlinks_missing")},
        "occurrence_annotations": {
            o["id"]: {key: o.get(key) for key in
                      ("judgment", "apa", "academic_practice", "summary_category")}
            for o in findings.get("occurrences", [])},
        "occurrences": [{
            "id": o.get("id"), "marker": o.get("marker"),
            "statement": o.get("statement"), "locator": o.get("locator"),
            "cited_r_ids": o.get("cited_r_ids"),
            "sources": [{key: source.get(key) for key in
                         ("source_key", "r_id", "locator", "evidence", "contribution")}
                        for source in (o.get("sources") or [])],
        } for o in findings.get("occurrences", [])],
        "uncited": [{key: item.get(key) for key in
                     ("id", "statement", "locator", "expected_source")}
                    for item in findings.get("uncited", [])],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", required=True)
    parser.add_argument("--paper", default="paper")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    dossier = build(args.root, args.paper)
    Path(args.out).write_text(json.dumps(dossier, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8")
    print(json.dumps({"out": args.out, "paragraphs": len(dossier["paper_paragraphs"]),
                      "occurrences": len(dossier["occurrences"]),
                      "references": len(dossier["references"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
