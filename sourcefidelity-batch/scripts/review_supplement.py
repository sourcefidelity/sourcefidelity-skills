#!/usr/bin/env python3
"""R205: apply a structured reference/uncited completeness supplement.

A bounded completeness worker returns issue strings for existing occurrence or
reference IDs and any missed uncited passages.  This module merges those
annotations into findings, rebuilds the summary issue lists from the same
derived issue set, and writes the reconciled findings.

    python3 -I review_supplement.py --findings F --supplement S [--out F]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SKILLS / "sourcefidelity-shared"))
from sourcefidelity_core import finding_counts  # noqa: E402


def _list(value):
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(item) for item in (value or []) if str(item).strip()]


def _categories(item):
    value = str(item.get("category") or item.get("summary_category") or "")
    parts = {part for part in value.replace(" ", "").upper().split("+") if part in ("A", "B", "HL")}
    parts |= {str(part).upper() for part in (item.get("categories") or []) if str(part).upper() in ("A", "B", "HL")}
    return parts


def _merge_field(item, field, values):
    current = _list(item.get(field))
    for value in _list(values):
        if value not in current:
            current.append(value)
    if current:
        item[field] = current


def _merge_annotations(item, annotation):
    for field in ("academic_practice", "apa"):
        if field in annotation:
            _merge_field(item, field, annotation[field])
    cats = _categories(item) | _categories(annotation)
    if annotation.get("academic_practice"):
        cats.add("B")
    if annotation.get("apa"):
        cats.add("A")
    if annotation.get("summary_category"):
        cats |= _categories({"summary_category": annotation["summary_category"]})
    if cats:
        item["summary_category"] = "+".join(sorted(cats))


def rebuild_summary_categories(findings):
    """Make category lists one line per derived issue type (validated counts)."""
    derived = finding_counts.issue_counts(findings)
    summary = findings.setdefault("summary", {})
    for category, key in (("A", "category_a"), ("B", "category_b")):
        summary[key] = list(derived[category]["issues"].keys())
    return findings


def apply(findings, supplement):
    out = copy.deepcopy(findings)
    occurrences = {item.get("id"): item for item in out.get("occurrences", []) or []
                   if isinstance(item, dict)}
    references = {item.get("id"): item for item in out.get("references", []) or []
                  if isinstance(item, dict)}
    for oid, annotation in (supplement.get("occurrence_annotations") or {}).items():
        if oid in occurrences:
            _merge_annotations(occurrences[oid], annotation)
    for rid, annotation in (supplement.get("reference_annotations") or {}).items():
        if rid in references:
            _merge_annotations(references[rid], annotation)
            cats = _categories(annotation)
            if cats:
                references[rid]["category"] = "+".join(sorted(cats))
    uncited = out.setdefault("uncited", [])
    have = {item.get("id"): item for item in uncited if isinstance(item, dict)}
    for record in supplement.get("uncited") or []:
        if not isinstance(record, dict):
            continue
        rid = record.get("id")
        if not rid or rid in have:
            continue
        row = {key: value for key, value in record.items()
               if key not in ("category", "summary_category", "academic_practice", "issue_type")}
        row["category"] = "B"
        _merge_field(row, "academic_practice", record.get("academic_practice")
                     or record.get("issue_type") or "uncited substantive passage")
        uncited.append(row)
        have[rid] = row
    rebuild_summary_categories(out)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--findings", required=True)
    parser.add_argument("--supplement", required=True)
    parser.add_argument("--out", default="")
    parser.add_argument("--inventory", default="",
                        help="also append supplemental uncited records to this inventory")
    args = parser.parse_args(argv)
    findings = json.loads(Path(args.findings).read_text(encoding="utf-8"))
    supplement = json.loads(Path(args.supplement).read_text(encoding="utf-8"))
    merged = apply(findings, supplement)
    target = Path(args.out or args.findings)
    target.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.inventory:
        inventory = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
        uncited = inventory.setdefault("uncited", [])
        have = {item.get("id") for item in uncited if isinstance(item, dict)}
        for record in supplement.get("uncited") or []:
            if isinstance(record, dict) and record.get("id") and record["id"] not in have:
                uncited.append({key: value for key, value in record.items()
                                if key not in ("category", "summary_category",
                                               "academic_practice", "issue_type")})
                have.add(record["id"])
        Path(args.inventory).write_text(
            json.dumps(inventory, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(target),
                      "category_a": len(merged["summary"].get("category_a", [])),
                      "category_b": len(merged["summary"].get("category_b", []))}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
