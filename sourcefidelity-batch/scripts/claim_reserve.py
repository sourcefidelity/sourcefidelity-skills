#!/usr/bin/env python3
"""R205 reserve-evidence pass for borderline bounded claims.

    claim_reserve.py emit --batch ROOT [--keys P1] [--samples 3]
    claim_reserve.py record --batch ROOT [--keys P1]

`emit` selects claims whose panel judgment is Qualified or Not Judged and writes
one bounded reserve request from unused full-text passages. The host answers it
under `reserve-responses/<claim>.response.json`; `record` validates the response
against the reserve packet and stores it without overwriting the first verdict.
"""
from __future__ import annotations

import argparse
import json
import os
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
import claim_panel  # noqa: E402
from sourcefidelity_core import bounded_request  # noqa: E402
from sourcefidelity_core import claim_assessment as core  # noqa: E402


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def _spec_for(inventory, plan, claim_id):
    for cid, spec in core.claim_specs(inventory, plan):
        if cid == claim_id:
            return spec
    return None


def emit(root, keys=(), samples=3):
    summary = {}
    for folder in claim_panel.papers(root, keys):
        pid = folder.name
        work, inventory, task, plan, prepared = claim_panel._prepared(root, pid)
        occurrences = {item["id"]: item for item in inventory.get("occurrences", [])}
        rows = []
        for cid, oid, packet, limitation in prepared:
            if packet is None:
                continue
            judgment, reason, _sources, _code = assess_claims.get_result(
                work, cid, packet, limitation, root, samples)
            if not core.needs_reserve(judgment):
                continue
            spec = _spec_for(inventory, plan, cid)
            reserve, why = (core.reserve_packet_for(
                task, inventory, occurrences[oid], cid, spec, packet)
                if spec is not None else (None, "claim spec missing"))
            if reserve is None:
                rows.append({"claim_id": cid, "occurrence_id": oid,
                             "prior_judgment": judgment, "prior_reason": reason,
                             "packet": "", "reason": why})
                continue
            target = work / "reserve-requests" / (cid + ".request.json")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(core.request_bytes(reserve))
            rows.append({"claim_id": cid, "occurrence_id": oid,
                         "prior_judgment": judgment, "prior_reason": reason,
                         "packet": str(target), "reason": ""})
        manifest = {"schema": "claim-reserve-v1", "paper": pid,
                    "claims": rows, "requests": sum(1 for row in rows if row["packet"])}
        claim_panel.write_json(work / "reserve-manifest.json", manifest)
        summary[pid] = {"claims": len(rows), "requests": manifest["requests"]}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


def record(root, keys=()):
    summary = {}
    for folder in claim_panel.papers(root, keys):
        pid = folder.name
        work = Path(root) / "_work" / pid
        manifest = load(work / "reserve-manifest.json", {})
        rows = manifest.get("claims", [])
        recorded = []
        for row in rows:
            if not row.get("packet"):
                continue
            cid = row.get("claim_id", "")
            response_path = work / "reserve-responses" / (cid + ".response.json")
            if not response_path.exists():
                continue
            try:
                packet = bounded_request.decode(Path(row["packet"]).read_bytes())
                response = assess_claims.bounded_response(str(response_path))
                sources = core.response_evidence(packet, response)
            except (OSError, ValueError):
                continue
            target = work / "reserve-records" / (cid + ".json")
            claim_panel.write_json(target, {
                "claim_id": cid, "occurrence_id": row.get("occurrence_id", ""),
                "prior_judgment": row.get("prior_judgment", ""),
                "judgment": response.get("judgment", ""),
                "reason": response.get("reason", ""), "sources": sources,
                "reserve_of": packet.get("reserve_of", "")})
            recorded.append(cid)
        summary[pid] = {"recorded": recorded}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--keys", default="")
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("mode", choices=("emit", "record"))
    args = ap.parse_args(argv)
    keys = [key.strip() for key in args.keys.split(",") if key.strip()]
    if args.mode == "emit":
        emit(args.batch, keys, args.samples)
    else:
        record(args.batch, keys)
    return 0


if __name__ == "__main__":
    sys.exit(main())
