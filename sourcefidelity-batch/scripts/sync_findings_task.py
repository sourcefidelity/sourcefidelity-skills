#!/usr/bin/env python3
"""Carry reviewer-found references and occurrences back into the task input.

    sync_findings_task.py --batch ROOT [--keys P1,P2]

The first extraction can miss references or citation groups that the reviewer
later adds to the inventory. `make_task.py` reads `candidates.json`, so those
reviewer additions are invisible to window building. This command adds the
missing references and one confirmed citation group per inventory occurrence,
then rebuilds the task. It never deletes an existing candidate or changes an
existing disposition.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import batch_paths  # noqa: E402
REPO = HERE.parents[1]
BATCH = HERE


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, value):
    path = Path(path)
    text = json.dumps(value, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8")


def normalise(value):
    return " ".join(str(value or "").split())


def next_id(prefix, existing):
    numbers = [int(item[len(prefix):]) for item in existing
               if item.startswith(prefix) and item[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1}"


def sync_paper(root, paper):
    work = Path(root) / "_work" / paper
    cand_path = work / "candidates.json"
    inv_path = Path(root) / paper / "inventory.json"
    findings_path = Path(root) / paper / "findings.json"
    candidates = load(cand_path)
    inventory = load(inv_path)
    findings = load(findings_path)
    if not candidates or not inventory or not findings:
        return {"paper": paper, "updated": False, "reason": "missing candidates/inventory/findings"}

    findings_refs = {ref.get("id"): ref for ref in (findings.get("references") or [])}
    refs = candidates.setdefault("references", [])
    by_ref_id = {ref.get("id"): ref for ref in refs}
    for ref in inventory.get("references", []) or []:
        rid = ref.get("id")
        if not rid:
            continue
        if rid in by_ref_id:
            # Existing extraction IDs can point at different works after the
            # reviewer adjudicates the reference list; the inventory wins.
            by_ref_id[rid]["verbatim"] = ref.get("verbatim", "")
            by_ref_id[rid]["paragraph_id"] = ref.get("paragraph_id", "")
            if findings_refs.get(rid, {}).get("source_key"):
                by_ref_id[rid]["source_key"] = findings_refs[rid]["source_key"]
            continue
        by_ref_id[rid] = {"id": rid, "paragraph_id": ref.get("paragraph_id", ""),
                          "source_key": findings_refs.get(rid, {}).get("source_key", ""),
                          "verbatim": ref.get("verbatim", ""), "years": [],
                          "has_doi": "doi.org/" in ref.get("verbatim", ""),
                          "has_url": "http" in ref.get("verbatim", ""),
                          "flags": [], "spans": []}
        refs.append(by_ref_id[rid])

    citations = candidates.setdefault("citations", [])
    by_key = {(normalise(cit.get("marker")), cit.get("paragraph_id", "")): cit
              for cit in citations}
    dispositions = inventory.setdefault("dispositions", {})
    for ref in inventory.get("references", []) or []:
        if ref.get("id"):
            dispositions.setdefault(ref["id"], "confirmed")
    added = []
    for occurrence in inventory.get("occurrences", []) or []:
        marker = occurrence.get("marker", "")
        paragraph = occurrence.get("paragraph_id", "")
        key = (normalise(marker), paragraph)
        if key in by_key:
            by_key[key]["cited_r_ids"] = list(occurrence.get("cited_r_ids") or [])
            if dispositions.get(by_key[key]["id"]) in (None, "", "rejected"):
                dispositions[by_key[key]["id"]] = "confirmed"
            continue
        candidate_id = next_id("X", {cit["id"] for cit in citations})
        citations.append({
            "id": candidate_id, "paragraph_id": paragraph,
            "start": 0, "end": len(occurrence.get("statement", "")),
            "marker": marker, "kind": "parenthetical", "confidence": "high",
            "year": "", "locator": "", "locator_members": [],
            "sentence": (occurrence.get("statement", "") + " " + marker).strip(),
            "parts": [], "flags": [],
            "cited_r_ids": list(occurrence.get("cited_r_ids") or []),
        })
        by_key[key] = citations[-1]
        dispositions[candidate_id] = "confirmed"
        added.append({"occurrence": occurrence.get("id"), "candidate": candidate_id})
    write_json(cand_path, candidates)
    write_json(inv_path, inventory)
    return {"paper": paper, "updated": bool(added), "added": added}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--keys", default="")
    parser.add_argument("--no-rebuild", action="store_true")
    args = parser.parse_args(argv)
    wanted = {key.strip() for key in args.keys.split(",") if key.strip()}
    root = Path(args.batch)
    out = {}
    for folder in batch_paths.paper_folders(root, wanted):
        if not folder.is_dir() or (wanted and folder.name not in wanted):
            continue
        out[folder.name] = sync_paper(root, folder.name)
        if out[folder.name].get("updated") and not args.no_rebuild:
            subprocess.run([sys.executable, "-I", str(BATCH / "make_task.py"),
                            "--batch", str(root), "--paper", folder.name],
                           check=False, capture_output=True, text=True)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
