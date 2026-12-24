#!/usr/bin/env python3
"""Three-pass claim panel for a prepared batch.

    claim_panel.py emit --batch ROOT [--keys P1,P2]
    claim_panel.py record --batch ROOT [--samples 3]
    claim_panel.py render --batch ROOT [--samples 3] [--keys P1,P2]

`emit` writes one bounded request per claim under `_work/<paper>/panel-requests/`.
The host answers the same request three times in separate contexts and writes
`_work/<paper>/panel-responses/<claim>.sample-N.response.json`.
`record` validates and stores those samples; `render` aggregates them with the
application semantics and then renders each paper. A tie, opposite-direction
split or missing required sample becomes Not Judged (`samples_split` or
`insufficient_samples`), never a silently chosen verdict.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
REVIEW = SKILLS / "sourcefidelity-review" / "scripts"
SHARED = SKILLS / "sourcefidelity-shared"
for path in (HERE, REVIEW, SHARED):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import assess_claims  # noqa: E402
import batch_paths  # noqa: E402
import render_review  # noqa: E402
from sourcefidelity_core import bounded_request  # noqa: E402
from sourcefidelity_core import claim_assessment as core  # noqa: E402


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def merge_panel_findings(panel, direct, authoritative=False):
    """Keep the direct worker for unpaneled claims; use panel votes where available."""
    direct_by_id = {item.get("id"): item for item in direct.get("occurrences", [])}
    merged = []
    annotation_fields = ("academic_practice", "apa", "summary_category",
                         "reading_gate", "issue_types")
    for item in panel.get("occurrences", []):
        direct_item = direct_by_id.get(item.get("id"))
        if direct_item is not None:
            for field in annotation_fields:
                if not item.get(field) and direct_item.get(field):
                    item[field] = direct_item[field]
        if (item.get("judgment") == "Not Judged"
                and item.get("not_judged_reason") in {
                    "insufficient_samples", "source_missing", "source_unreadable",
                    "identity_unresolved", "no_window", "over_budget"}
                and direct_item is not None):
            merged.append(direct_item)
            continue
        if (not authoritative
                and item.get("judgment") in ("Supports", "Qualified or Mixed",
                                             "Contradicts", "Not Supported")
                and direct_item and direct_item.get("judgment") in
                ("Supports", "Qualified or Mixed", "Contradicts", "Not Supported")
                and item["judgment"] != direct_item["judgment"]):
            conflicted = dict(item)
            conflicted["judgment"] = "Not Judged"
            conflicted["not_judged_reason"] = "panel_disagreement"
            conflicted["note"] = ("Direct worker: " + str(direct_item.get("judgment"))
                                  + "; panel: " + str(item.get("judgment")))
            merged.append(conflicted)
            continue
        merged.append(item)
    panel["occurrences"] = merged
    return panel


def apply_reserve_records(work, findings):
    """R205: use a reserve verdict only to resolve a borderline first verdict."""
    records = sorted((Path(work) / "reserve-records").glob("*.json"))
    if not records:
        return findings
    by_id = {item.get("id"): item for item in findings.get("occurrences", []) or []
             if isinstance(item, dict)}
    for path in records:
        record = load(path)
        item = by_id.get(record.get("occurrence_id"))
        if item is None:
            continue
        prior = record.get("prior_judgment") or item.get("judgment")
        reserve = record.get("judgment")
        adopt = ((prior == "Not Judged" and reserve in
                  ("Supports", "Qualified or Mixed", "Not Supported", "Contradicts"))
                 or (prior == "Qualified or Mixed" and reserve in
                     ("Supports", "Not Supported", "Contradicts")))
        if not adopt:
            continue
        item["reserve_prior_judgment"] = prior
        item["judgment"] = reserve
        item["sources"] = record.get("sources") or []
        item["note"] = "reserve pass: " + str(record.get("reason") or "")
        item["not_judged_reason"] = ""
        item["reserve_pass"] = True
    return findings


def ensure_source_level_records(findings):
    """R205: Not Supported/Contradicts claims need a source-level record."""
    records = list(findings.get("misrepresented") or [])
    covered_keys, covered_rids = set(), set()
    for record in ((findings.get("misrepresented") or [])
                   + (findings.get("nonexistent") or [])
                   + (findings.get("unverifiable") or [])):
        if isinstance(record, dict):
            if record.get("source_key"):
                covered_keys.add(record["source_key"])
            if record.get("r_id"):
                covered_rids.add(record["r_id"])
    seen = {(r.get("source_key"), r.get("r_id"), r.get("claim"))
            for r in records if isinstance(r, dict)}
    for occurrence in findings.get("occurrences", []) or []:
        if occurrence.get("judgment") not in ("Not Supported", "Contradicts"):
            continue
        if str(occurrence.get("source_level_exemption") or "").strip():
            continue
        for source in occurrence.get("sources") or []:
            key = source.get("source_key") or ""
            rid = source.get("r_id") or ""
            if not (key or rid) or key in covered_keys or rid in covered_rids:
                continue
            claim = occurrence.get("statement") or occurrence.get("marker") or ""
            marker = (key, rid, claim)
            if marker in seen:
                continue
            seen.add(marker)
            records.append({"id": occurrence.get("id", ""), "source": occurrence.get("marker", ""),
                            "source_key": key, "r_id": rid, "claim": claim,
                            "evidence": source.get("contribution") or source.get("evidence") or ""})
    findings["misrepresented"] = records
    return findings


def papers(root, keys=()):
    wanted = {key.strip() for key in keys if key.strip()}
    return [path for path in sorted(Path(root).glob("P*"))
            if path.is_dir() and (not wanted or path.name in wanted)]


def claims_plan(work, inventory):
    """One atomic claim span per inventory occurrence."""
    occurrences = inventory.get("occurrences") or []
    plan = [{"occurrence_id": item["id"], "start": 0,
             "end": len(item.get("statement") or ""), "kind": "claim"}
            for item in occurrences if item.get("statement")]
    write_json(Path(work) / "claims.json", plan)
    return plan


def _prepared(root, pid):
    work = Path(root) / "_work" / pid
    inventory = load(Path(root) / pid / "inventory.json")
    task = load(work / "task.json")
    plan = load(work / "claims.json")
    if not plan:
        plan = claims_plan(work, inventory)
    return work, inventory, task, plan, list(assess_claims.packets(task, inventory, plan))


def emit(root, keys=()):
    summary = {}
    for folder in papers(root, keys):
        pid = folder.name
        work, inventory, task, plan, prepared = _prepared(root, pid)
        out = work / "panel-requests"
        rows = []
        for cid, oid, packet, limitation in prepared:
            if packet is None:
                rows.append({"claim_id": cid, "occurrence_id": oid,
                             "packet": None, "reason": limitation})
                continue
            target = out / f"{cid}.request.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(core.request_bytes(packet))
            rows.append({"claim_id": cid, "occurrence_id": oid,
                         "packet": str(target), "reason": ""})
        write_json(work / "panel-manifest.json", {
            "schema": "claim-panel-v1", "paper": pid, "claims": rows})
        summary[pid] = {"claims": len(rows),
                        "ready": sum(1 for row in rows if row["packet"]),
                        "out": str(out)}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def record(root, samples=3, keys=()):
    summary = {}
    for folder in papers(root, keys):
        pid = folder.name
        work = Path(root) / "_work" / pid
        requests = work / "panel-requests"
        responses = work / "panel-responses"
        recorded = []
        for request in sorted(requests.glob("*.request.json")):
            cid = request.name[:-len(".request.json")]
            valid = 0
            for number in range(1, samples + 1):
                source = responses / f"{cid}.sample-{number}.response.json"
                if not source.exists():
                    continue
                try:
                    response = assess_claims.bounded_response(source)
                    # The packet digest is checked by the caller's emit/render binding.
                    assess_claims.write_record(
                        assess_claims.sample_record(work, cid, number), response)
                    valid += 1
                except (OSError, ValueError):
                    continue
            if valid:
                recorded.append({"claim_id": cid, "samples": valid})
        write_json(work / "panel-records.json", {
            "schema": "claim-panel-v1", "paper": pid, "recorded": recorded,
            "required_samples": samples})
        summary[pid] = {"recorded": len(recorded), "required_samples": samples}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def single_record(root, keys=()):
    """R205: record one non-panel response per claim as a standard claim record."""
    summary = {}
    for folder in papers(root, keys):
        pid = folder.name
        work = Path(root) / "_work" / pid
        requests = work / "panel-requests"
        responses = work / "single-responses"
        recorded = []
        for request in sorted(requests.glob("*.request.json")):
            cid = request.name[:-len(".request.json")]
            source = responses / (cid + ".response.json")
            if not source.exists():
                continue
            try:
                packet = bounded_request.decode(request.read_bytes())
                response = assess_claims.bounded_response(source)
                core.response_evidence(packet, response)
                assess_claims.write_record(assess_claims.claim_record(work, cid), response)
            except (OSError, ValueError):
                continue
            recorded.append(cid)
        write_json(work / "single-records.json", {
            "schema": "claim-single-v1", "paper": pid,
            "recorded": recorded, "required_samples": 0})
        summary[pid] = {"recorded": len(recorded), "responses": str(responses)}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def apply_escalation_records(work, findings):
    """R205: replace a failed/abstained first verdict with an adjudicated verdict."""
    paths = sorted((Path(work) / "escalation-records").glob("*.json"))
    if not paths:
        return findings
    by_id = {item.get("id"): item for item in findings.get("occurrences", []) or []
             if isinstance(item, dict)}
    for path in paths:
        record = load(path)
        item = by_id.get(record.get("occurrence_id"))
        if item is None:
            continue
        judgment = record.get("judgment")
        if judgment not in core.VERDICTS:
            continue
        item["escalation_prior_judgment"] = record.get("prior_judgment") or item.get("judgment")
        item["judgment"] = judgment
        item["sources"] = record.get("sources") or []
        item["note"] = "Escalated adjudication: " + str(record.get("reason") or "")
        item["not_judged_reason"] = ""
        item["escalated"] = True
    return findings


def render(root, samples=3, keys=(), authoritative=None):
    summary = {}
    for folder in papers(root, keys):
        pid = folder.name
        work, inventory, task, plan, prepared = _prepared(root, pid)
        findings_path = folder / "findings.json"
        metadata = load(findings_path)
        if not metadata:
            summary[pid] = {"rendered": False, "reason": "no worker findings metadata"}
            continue
        metadata = {key: value for key, value in metadata.items()
                    if key not in ("occurrences", "paper_id")}
        assembled = assess_claims.assemble(
            work, pid, task, inventory, prepared, metadata,
            required_samples=samples)
        panel_findings = load(assembled)
        direct = load(findings_path)
        if authoritative is None:
            authoritative = bool(samples and samples > 1)
        merged = merge_panel_findings(panel_findings, direct,
                                      authoritative=authoritative)
        merged = apply_reserve_records(work, merged)
        merged = apply_escalation_records(work, merged)
        merged = ensure_source_level_records(merged)
        write_json(findings_path, merged)
        rendered = subprocess.run(
            [sys.executable, "-I", str(HERE / "render_review.py"),
             "--batch", root, "--paper", pid,
             "--inventory", str(folder / "inventory.json"),
             "--findings", str(findings_path), "--strict-inventory",
             "--reconcile-summary"],
            capture_output=True, text=True)
        if rendered.returncode:
            summary[pid] = {"rendered": False, "reason": (rendered.stderr or rendered.stdout)[-300:]}
            continue
        summary[pid] = {"rendered": True,
                        "not_judged": (load(folder / "summary.json").get("occurrences", {})
                                       .get("not_judged", 0))}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--keys", default="")
    parser.add_argument("--authoritative", action="store_true",
                        help="single-pass/escalated panel supersedes direct judgments")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("emit")
    modes.add_parser("record")
    modes.add_parser("single")
    modes.add_parser("render")
    args = parser.parse_args(argv)
    keys = tuple(args.keys.split(",")) if args.keys else ()
    if args.mode == "emit":
        return emit(args.batch, keys)
    if args.mode == "record":
        return record(args.batch, args.samples, keys)
    if args.mode == "single":
        return single_record(args.batch, keys)
    return render(args.batch, args.samples, keys,
                  authoritative=args.authoritative or None)


if __name__ == "__main__":
    raise SystemExit(main())
