#!/usr/bin/env python3
"""R205 escalation pass for Not Judged single-pass claims.

    claim_escalation.py --batch ROOT [--keys P1] emit
    claim_escalation.py --batch ROOT [--keys P1] record
    claim_escalation.py --batch ROOT [--keys P1] apply

`emit` writes the original packet, the first-pass response and a calibrated
instruction under `_work/<paper>/escalation-requests/`. The host answers at
`escalation-responses/<claim_id>.response.json`; `record` validates it against
the original packet and writes `escalation-records/`. `claim_panel.render`
applies those records to occurrences.
"""
from __future__ import annotations

import argparse
import json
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

INSTRUCTION = (
    "Re-adjudicate this claim independently using the original request packet. "
    "The first pass was not a clean Supports verdict. Apply the calibrated "
    "boundaries carefully: Supports includes close paraphrase and reasonable "
    "generalisation; do not downgrade merely because the source uses different "
    "wording, adds context, or does not repeat a generic framing word or an exact "
    "quantitative phrase. Qualified or Mixed means the passage supports part of "
    "the claim but a material element is omitted, overstated or only partly "
    "supported — use it when there is meaningful partial support rather than "
    "Not Supported. Not Supported is for a claim whose central proposition lacks "
    "support, or a reported viewpoint presented as the author's own. Contradicts "
    "requires affirmative contrary evidence. Use the request's evidence-offset "
    "rules and return one response bound to the original packet."
)


def _targets(root, keys, policy="not-judged"):
    for folder in claim_panel.papers(root, keys):
        pid = folder.name
        work, inventory, task, plan, prepared = claim_panel._prepared(root, pid)
        findings = claim_panel.load(folder / "findings.json")
        occurrences = {item.get("id"): item for item in findings.get("occurrences", []) or []}
        for cid, oid, packet, limitation in prepared:
            item = occurrences.get(oid)
            if item is None:
                continue
            if policy == "non-supports":
                if item.get("judgment") in ("Supports",):
                    continue
            elif policy == "qualified":
                if item.get("judgment") not in ("Qualified or Mixed", "Not Judged"):
                    continue
            else:
                if item.get("judgment") != "Not Judged":
                    continue
                if item.get("not_judged_reason") not in ("model_abstained", "samples_split"):
                    continue
            if packet is None:
                continue
            yield folder, work, cid, oid, packet, item


def cost_cap_skip(packet, judgment):
    """Skip a reserve lookup when the first packet already covers the claim well."""
    coverage = core.packet_claim_coverage(packet)
    if judgment == "Not Supported" and coverage >= 0.75:
        return True
    if judgment == "Qualified or Mixed" and coverage >= 0.65:
        return True
    return False


def emit(root, keys=(), policy="not-judged", with_reserve=False, with_recovery=False,
         reserve_limit=4, cost_cap=False):
    summary = {}
    for folder, work, cid, oid, packet, item in _targets(root, keys, policy):
        if cost_cap and cost_cap_skip(packet, item.get("judgment")):
            continue
        prior_path = assess_claims.claim_record(work, cid)
        request_path = work / "panel-requests" / (cid + ".request.json")
        if not request_path.exists():
            continue
        envelope = json.loads(request_path.read_text(encoding="utf-8"))
        if with_reserve:
            try:
                task = claim_panel.load(work / "task.json")
                inventory = claim_panel.load(folder / "inventory.json")
                plan = claim_panel.load(work / "claims.json")
                occurrence = next(item for item in inventory.get("occurrences", [])
                                  if item.get("id") == oid)
                spec = next(spec for claim, spec in core.claim_specs(inventory, plan)
                            if claim == cid)
                enriched, _why = core.reserve_packet_for(
                    task, inventory, occurrence, cid, spec, packet, limit=reserve_limit)
                if enriched is not None:
                    envelope = json.loads(core.request_bytes(enriched).decode("utf-8"))
            except (OSError, ValueError, StopIteration):
                pass
        prior = (json.loads(prior_path.read_text(encoding="utf-8"))
                 if prior_path.exists()
                 else {"judgment": item.get("judgment"),
                       "reason": "no valid first response", "evidence": []})
        target = work / "escalation-requests" / (cid + ".request.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "schema": "claim-escalation-v1", "claim_id": cid,
            "occurrence_id": oid, "packet": envelope,
            "prior_judgment": item.get("judgment"), "prior_reason": prior.get("reason", ""),
            "prior_response": prior, "instruction": INSTRUCTION,
        }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        summary.setdefault(folder.name, []).append(cid)
    if with_recovery:
        for folder in claim_panel.papers(root, keys):
            pid = folder.name
            work, inventory, task, plan, prepared = claim_panel._prepared(root, pid)
            findings = claim_panel.load(folder / "findings.json")
            occurrences = {item.get("id"): item for item in findings.get("occurrences", []) or []}
            for cid, oid, packet, limitation in prepared:
                if packet is not None:
                    continue
                item = occurrences.get(oid)
                if item is None or item.get("judgment") != "Not Judged":
                    continue
                try:
                    occurrence = next(x for x in inventory.get("occurrences", [])
                                      if x.get("id") == oid)
                    spec = next(spec for claim, spec in core.claim_specs(inventory, plan)
                                if claim == cid)
                    recovered, _why = core.recovery_packet_for(
                        task, inventory, occurrence, cid, spec)
                except (OSError, ValueError, StopIteration):
                    continue
                if recovered is None:
                    continue
                prior_path = assess_claims.claim_record(work, cid)
                prior = (json.loads(prior_path.read_text(encoding="utf-8"))
                         if prior_path.exists()
                         else {"judgment": item.get("judgment"),
                               "reason": "no valid first response", "evidence": []})
                target = work / "escalation-requests" / (cid + ".request.json")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps({
                    "schema": "claim-escalation-v1", "claim_id": cid,
                    "occurrence_id": oid, "packet": json.loads(core.request_bytes(recovered)),
                    "prior_judgment": item.get("judgment"),
                    "prior_reason": prior.get("reason", ""),
                    "prior_response": prior,
                    "instruction": INSTRUCTION + " This packet is a bounded recovery from " +
                    "the cited full text because no first-pass window was available; judge " +
                    "only the supplied passages.",
                }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                summary.setdefault(folder.name, []).append(cid)
    print(json.dumps({"escalations": summary}, ensure_ascii=False, indent=1))
    return 0


def record(root, keys=()):
    summary = {}
    for folder in claim_panel.papers(root, keys):
        pid = folder.name
        work = Path(root) / "_work" / pid
        recorded = []
        for request in sorted((work / "escalation-requests").glob("*.request.json")):
            cid = request.name[:-len(".request.json")]
            source = work / "escalation-responses" / (cid + ".response.json")
            if not source.exists():
                continue
            try:
                payload = json.loads(request.read_text(encoding="utf-8"))
                packet = bounded_request.decode(
                    json.dumps(payload["packet"], ensure_ascii=False).encode("utf-8"))
                response = assess_claims.bounded_response(source)
                sources = core.response_evidence(packet, response)
            except (OSError, ValueError, KeyError):
                continue
            claim_panel.write_json(work / "escalation-records" / (cid + ".json"), {
                "claim_id": cid, "occurrence_id": payload.get("occurrence_id", ""),
                "prior_judgment": payload.get("prior_judgment", ""),
                "judgment": response.get("judgment", ""),
                "reason": response.get("reason", ""), "sources": sources})
            recorded.append(cid)
        summary[pid] = {"recorded": recorded}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def apply(root, keys=()):
    summary = {}
    for folder in claim_panel.papers(root, keys):
        work = Path(root) / "_work" / folder.name
        fp = folder / "findings.json"
        findings = claim_panel.load(fp)
        findings = claim_panel.apply_escalation_records(work, findings)
        claim_panel.write_json(fp, findings)
        claim_panel.write_json(work / "findings.json", findings)
        summary[folder.name] = sum(1 for item in findings.get("occurrences", [])
                                   if item.get("escalated"))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--keys", default="")
    parser.add_argument("--policy",
                        choices=("not-judged", "qualified", "non-supports"),
                        default="not-judged")
    parser.add_argument("--reserve-evidence", action="store_true",
                        help="attach ranked unused passages to escalation packets")
    parser.add_argument("--recover-packetless", action="store_true",
                        help="also recover packetless Not Judged claims from admissible full text")
    parser.add_argument("mode", choices=("emit", "record", "apply"))
    args = parser.parse_args(argv)
    keys = tuple(args.keys.split(",")) if args.keys else ()
    if args.mode == "emit":
        return emit(args.batch, keys, args.policy, args.reserve_evidence,
                    with_recovery=args.recover_packetless)
    return {"record": record, "apply": apply}[args.mode](args.batch, keys)


if __name__ == "__main__":
    raise SystemExit(main())
