#!/usr/bin/env python3
"""Verify eligible uncited factual claims against independent external evidence.

    claim_factcheck.py emit --batch ROOT [--paper PID ...] [--budget 15]
        [--no-claim-verification] [--out DIR]
    claim_factcheck.py record --batch ROOT --response FILE [--paper PID]
    claim_factcheck.py apply --batch ROOT --paper PID [--no-render]
    claim_factcheck.py status --batch ROOT

This is a separate factual-accuracy layer. It does not change Category A/B,
Supports/Qualified/Contradicts, or any integrity flag. Only an evidence-backed
`contradicted` claim becomes a `V#` factual-accuracy finding; all other states
remain coverage records. Verification is default-on for a batch; pass
`--no-claim-verification` to record an explicit opt-out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SKILLS, "sourcefidelity-shared"))
import batch_paths  # noqa: E402
from sourcefidelity_core import artifact_transaction  # noqa: E402
from sourcefidelity_core import uncited_verification as core  # noqa: E402

RENDER = os.path.join(HERE, "render_review.py")
SUBMIT = "host_web_search"
INSTRUCTIONS = (
    "You are an independent fact-check worker. For each supplied claim, use "
    "public web search and page reading to decide whether independent evidence "
    "supports, qualifies or contradicts the factual assertion. Use only publicly "
    "available independent evidence: one authoritative primary/official record, "
    "or two independent reliable secondary sources (peer-reviewed research, "
    "major reference works, established reporting with named attribution). "
    "Exclude the paper's own cited sources, anonymous blogs, commercial promotion "
    "and AI-generated pages. Conflicting reliable sources or partial support is "
    "qualified; weak/absent evidence is not_established. Only direct negation of "
    "the core assertion may be contradicted. Return JSON only, matching "
    "response_schema; include an exact quote, URL and access date for every "
    "evidence item. Do not use the words false, fabricated or misconduct."
)
POLICY = {
    "source_types": list(core.SOURCE_TYPES),
    "authoritative": sorted(core.AUTHORITATIVE),
    "reliable_secondary": sorted(core.RELIABLE_SECONDARY),
    "contradicted_or_supported": (
        "one primary_official source OR two independent reliable secondary sources "
        "(different hosts)"),
    "qualified": "at least one reliable source; partial support, narrower scope, "
                 "minor imprecision or conflicting reliable sources",
    "not_established": "search ran, no decisive reliable evidence; not a finding",
    "excluded": "common_knowledge, evaluative or not externally checkable; "
                "requires skip_reason",
    "wording": "contradicted by independent evidence; never false/fabricated/misconduct",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, value):
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = Path(path + f".tmp-{os.getpid()}")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def _paths(root, paper):
    work = batch_paths.artifact(os.path.join(root, "_work"), paper)
    folder = batch_paths.paper_folder(root, paper)
    work_findings = os.path.join(work, "findings.json")
    folder_findings = os.path.join(folder, "findings.json")
    findings = work_findings if os.path.exists(work_findings) else folder_findings
    inventory = os.path.join(work, "inventory.json")
    if not os.path.exists(inventory):
        inventory = os.path.join(folder, "inventory.json")
    return {"work": work, "folder": folder, "findings": findings,
            "work_findings": work_findings, "folder_findings": folder_findings,
            "inventory": inventory,
            "gate": os.path.join(work, "reading-gate.json"),
            "verification": os.path.join(work, "claim-verification.json"),
            "request": os.path.join(work, "claim-verification-request.json"),
            "review": os.path.join(folder, "review.md"),
            "ledger": os.path.join(folder, "ledger.md"),
            "summary": os.path.join(folder, "summary.json")}


def _selected(root, selected=()):
    names = [str(value) for value in (selected or []) if str(value)]
    folders = batch_paths.paper_folders(root)
    if names:
        return [path.name for path in folders if path.name in names] or names
    return [path.name for path in folders]


def _response_schema(paper):
    return {
        "schema": core.RESPONSE_VERSION,
        "paper_id": paper,
        "claims": [{
            "claim_id": "string (must match the request)",
            "verdict": list(core.RESPONSE_STATUSES),
            "confidence": ["high", "medium", "low"],
            "reason": "short explanation, max 1000 chars",
            "skip_reason": "required for excluded/not_assessed (e.g. common_knowledge, evaluative)",
            "evidence": [{
                "source_type": list(core.SOURCE_TYPES),
                "title": "string", "publisher": "string",
                "url": "https://...", "accessed_at": "YYYY-MM-DD",
                "quote": "exact supporting/contradicting quote",
                "locator": "optional page/section",
                "snapshot_text": "optional exact fetched page text (or snapshot_file)",
            }],
        }],
    }


def _request_payload(paper, findings, claims, budget):
    public = [{key: claim.get(key) for key in
               ("claim_id", "u_id", "text", "text_sha256", "locator",
                "expected_source", "signals", "specificity")}
              for claim in claims]
    return {
        "schema": core.REQUEST_VERSION,
        "paper_id": paper,
        "paper_title": str(findings.get("title") or ""),
        "paper_date": str(findings.get("date") or ""),
        "generated_at": now(),
        "instructions": INSTRUCTIONS,
        "evidence_policy": POLICY,
        "claims": public,
        "response_schema": _response_schema(paper),
    }


def _existing_by_id(block):
    return {record.get("claim_id"): record for record in
            (block.get("claims") or []) if isinstance(record, dict)}


def _with_snapshots(root, paper, raw):
    """Save evidence snapshots under _work/<paper>/fact-check-sources/."""
    if not isinstance(raw, dict) or not isinstance(raw.get("evidence"), list):
        return raw
    folder = os.path.join(_paths(root, paper)["work"], "fact-check-sources")
    os.makedirs(folder, exist_ok=True)
    evidence = []
    for item in raw["evidence"]:
        if not isinstance(item, dict):
            evidence.append(item)
            continue
        row = dict(item)
        text = item.get("snapshot_text")
        kind = "page"
        if text is None and item.get("snapshot_file"):
            try:
                text = Path(str(item["snapshot_file"])).read_text(encoding="utf-8",
                                                                  errors="replace")
            except OSError:
                text = None
        if text is None or not str(text).strip():
            text = json.dumps({key: item.get(key, "") for key in
                               ("url", "title", "publisher", "quote", "locator",
                                "accessed_at")}, ensure_ascii=False, sort_keys=True)
            kind = "quote_only"
        text = str(text)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        name = f"{digest}.txt"
        target = os.path.join(folder, name)
        if not os.path.exists(target):
            Path(target).write_text(text, encoding="utf-8")
        row["snapshot_path"] = f"fact-check-sources/{name}"
        row["snapshot_sha256"] = digest
        row["snapshot_kind"] = kind
        evidence.append(row)
    raw = dict(raw)
    raw["evidence"] = evidence
    return raw


def emit(root, papers=(), budget=core.DEFAULT_BUDGET, opt_out=False, out=""):
    root = os.path.abspath(root)
    if budget < 0:
        raise SystemExit("--budget cannot be negative")
    rows, errors = [], []
    emitted_total = 0
    for paper in _selected(root, papers):
        paths = _paths(root, paper)
        findings = load(paths["findings"], {})
        if not isinstance(findings, dict) or not findings:
            errors.append(f"{paper}: findings.json missing")
            continue
        claims = core.eligible_claims(findings)
        existing = load(paths["verification"], {})
        by_id = _existing_by_id(existing) if isinstance(existing, dict) else {}
        prior_opt_out = bool(existing.get("opt_out")) if isinstance(existing, dict) else False
        kept, pending = {}, []
        for claim in claims:
            old = by_id.get(claim["claim_id"])
            same = (isinstance(old, dict)
                    and old.get("text_sha256") == claim["text_sha256"])
            if same and core.is_final(old) and not (prior_opt_out and not opt_out):
                kept[claim["claim_id"]] = old
            else:
                pending.append(claim)

        records = {}
        if opt_out:
            for claim in claims:
                records[claim["claim_id"]] = core.not_assessed_record(
                    claim, "opt_out",
                    "coordinator opted out of uncited claim verification")
        else:
            chosen = core.triage_order(pending)[:max(0, int(budget))]
            chosen_ids = {claim["claim_id"] for claim in chosen}
            for claim in chosen:
                records[claim["claim_id"]] = core.pending_record(claim)
            for claim in pending:
                if claim["claim_id"] not in chosen_ids:
                    records[claim["claim_id"]] = core.not_assessed_record(
                        claim, "budget_exhausted",
                        "per-paper uncited claim verification budget exhausted")
        ordered = [kept.get(claim["claim_id"]) or records[claim["claim_id"]]
                   for claim in claims]
        core.assign_v_ids(ordered)
        block = core.build_block(paper, ordered, budget=budget,
                                 opt_out=opt_out,
                                 generated_at=existing.get("generated_at") or now())
        write_json(paths["verification"], block)

        emitted_claims = [claim for claim in claims
                          if not kept.get(claim["claim_id"])
                          and not opt_out
                          and records.get(claim["claim_id"], {}).get("skip_reason")
                          == "pending_verification"]
        request_file = ""
        if emitted_claims:
            payload = _request_payload(paper, findings, emitted_claims, budget)
            write_json(paths["request"], payload)
            request_file = paths["request"]
            if out:
                os.makedirs(out, exist_ok=True)
                copy_path = os.path.join(out, f"{paper}.json")
                write_json(copy_path, payload)
                request_file = copy_path
            emitted_total += len(emitted_claims)
        elif os.path.exists(paths["request"]):
            try:
                os.remove(paths["request"])
            except OSError:
                pass
        counts = block["counts"]
        rows.append({"paper": paper, "eligible": counts["eligible"],
                     "emitted": len(emitted_claims), "request": request_file,
                     "counts": counts})
    result = {"schema": "uncited-claim-verification-emit-v1",
              "papers": rows, "emitted": emitted_total, "errors": errors}
    return result


def _response_claims(payload):
    claims = payload.get("claims")
    if isinstance(claims, dict):
        return [dict(value, claim_id=key) for key, value in claims.items()
                if isinstance(value, dict)]
    if isinstance(claims, list):
        return [item for item in claims if isinstance(item, dict)]
    return []


def record(root, response_path, paper=""):
    root = os.path.abspath(root)
    payload = load(response_path, {})
    if not isinstance(payload, dict) or not payload:
        raise SystemExit(f"cannot read verification response: {response_path}")
    if isinstance(payload.get("papers"), dict):
        batches = payload["papers"]
    else:
        pid = paper or payload.get("paper_id") or ""
        if not pid:
            raise SystemExit("response has no paper_id; pass --paper")
        batches = {pid: payload}
    rows, errors = [], []
    for pid, data in batches.items():
        if not isinstance(data, dict):
            errors.append(f"{pid}: response must be an object")
            continue
        paths = _paths(root, pid)
        block = load(paths["verification"], {})
        if not isinstance(block, dict) or not block.get("claims"):
            errors.append(f"{pid}: claim-verification.json missing; run emit first")
            continue
        by_id = _existing_by_id(block)
        recorded = invalid = 0
        for raw in _response_claims(data):
            raw = _with_snapshots(root, pid, raw)
            cid = raw.get("claim_id")
            claim = by_id.get(cid)
            if claim is None:
                errors.append(f"{pid}: unknown claim_id {cid!r}")
                continue
            try:
                record_value = core.normalize_response_claim(raw, claim)
            except ValueError as exc:
                record_value = core.invalid_record(claim, str(exc))
                invalid += 1
            else:
                recorded += 1
            claim.update(record_value)
        records = [record for record in block.get("claims") or []
                   if isinstance(record, dict)]
        core.assign_v_ids(records)
        block = core.build_block(pid, records, budget=block.get("budget", core.DEFAULT_BUDGET),
                                 opt_out=block.get("opt_out", False),
                                 generated_at=block.get("generated_at") or now())
        write_json(paths["verification"], block)
        rows.append({"paper": pid, "recorded": recorded, "invalid": invalid,
                     "pending": sum(1 for record in records
                                    if not record.get("complete")),
                     "counts": block["counts"]})
    return {"schema": "uncited-claim-verification-record-v1",
            "papers": rows, "errors": errors}


def _render_command(root, paper, paths):
    command = [sys.executable, "-I", RENDER, "--batch", root, "--paper", paper,
               "--findings", paths["work_findings"]]
    if os.path.exists(paths["inventory"]):
        command += ["--inventory", paths["inventory"], "--strict-inventory"]
    if os.path.exists(paths["gate"]):
        command.append("--require-gate")
    if os.path.exists(paths["summary"]):
        command.append("--reconcile-summary")
    return command


def apply(root, paper, render=True):
    root = os.path.abspath(root)
    paths = _paths(root, paper)
    findings = load(paths["findings"], {})
    block = load(paths["verification"], {})
    if not isinstance(findings, dict) or not findings:
        raise SystemExit(f"{paper}: findings.json missing")
    if not isinstance(block, dict) or not isinstance(block.get("claims"), list):
        raise SystemExit(f"{paper}: claim-verification.json missing; run emit first")
    eligible = core.eligible_claims(findings)
    old_by_id = _existing_by_id(block)
    records = []
    for claim in eligible:
        old = old_by_id.get(claim["claim_id"])
        if isinstance(old, dict) and old.get("text_sha256") == claim["text_sha256"]:
            record_value = old
        elif isinstance(old, dict):
            record_value = core.not_assessed_record(
                claim, "claim_changed", "claim text changed; verification is stale")
        else:
            record_value = core.not_assessed_record(
                claim, "not_completed", "no verification result recorded")
        if not record_value.get("complete") or not core.is_final(record_value):
            if record_value.get("status") == "not_assessed" and not record_value.get("complete"):
                record_value = core.not_assessed_record(
                    claim, "not_completed", "verification did not finish")
        records.append(record_value)
    core.assign_v_ids(records)
    block = core.build_block(paper, records, budget=block.get("budget", core.DEFAULT_BUDGET),
                             opt_out=block.get("opt_out", False),
                             generated_at=block.get("generated_at") or now())
    block["applied_at"] = now()
    findings["uncited_claim_verification"] = block
    write_json(paths["verification"], block)

    targets = [paths["work_findings"]]
    if os.path.exists(paths["folder_findings"]) and os.path.realpath(paths["folder_findings"]) != os.path.realpath(paths["work_findings"]):
        targets.append(paths["folder_findings"])
    artifacts = targets + [paths["review"], paths["ledger"], paths["summary"],
                           paths["verification"]]
    rendered = {"returncode": 0, "stdout": "", "stderr": ""}
    result = {}

    def mutate():
        for target in targets:
            write_json(target, findings)
        if not render:
            result["counts"] = load(paths["verification"], {}).get("counts", {})
            return
        proc = subprocess.run(_render_command(root, paper, paths),
                              capture_output=True, text=True)
        rendered.update(proc.__dict__)
        if proc.returncode != 0:
            raise RuntimeError((proc.stderr or proc.stdout or "render failed")[-500:])
        # Keep the folder copy in step with the renderer's canonical work copy.
        if (len(targets) > 1 and os.path.exists(paths["work_findings"])
                and os.path.realpath(paths["work_findings"]) != os.path.realpath(paths["folder_findings"])):
            write_json(paths["folder_findings"], load(paths["work_findings"], {}))
        result["counts"] = load(paths["verification"], {}).get("counts", {})
        result["summary"] = load(paths["summary"], {}).get("uncited_claim_verification", {})

    try:
        artifact_transaction.apply(artifacts, mutate)
    except Exception as error:
        raise SystemExit(f"{paper}: uncited claim verification apply rolled back: {error}") from error
    return {"schema": "uncited-claim-verification-apply-v1", "paper": paper,
            "rendered": bool(render), "counts": result.get("counts", {}),
            "findings": len(load(paths["verification"], {}).get("findings", []) or [])}


def status(root):
    root = os.path.abspath(root)
    rows = []
    for paper in _selected(root):
        paths = _paths(root, paper)
        findings = load(paths["findings"], {})
        block = load(paths["verification"], {})
        eligible = core.eligible_claims(findings) if findings else []
        rows.append({"paper": paper, "eligible": len(eligible),
                     "recorded": bool(block),
                     "counts": block.get("counts", {}),
                     "pending": sum(1 for record in block.get("claims", []) or []
                                    if isinstance(record, dict) and not record.get("complete"))})
    return {"schema": "uncited-claim-verification-status-v1", "papers": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    emit_parser = sub.add_parser("emit")
    emit_parser.add_argument("--batch", required=True)
    emit_parser.add_argument("--paper", action="append", default=[])
    emit_parser.add_argument("--budget", type=int, default=core.DEFAULT_BUDGET)
    emit_parser.add_argument("--no-claim-verification", action="store_true")
    emit_parser.add_argument("--out", default="")
    record_parser = sub.add_parser("record")
    record_parser.add_argument("--batch", required=True)
    record_parser.add_argument("--response", required=True)
    record_parser.add_argument("--paper", default="")
    apply_parser = sub.add_parser("apply")
    apply_parser.add_argument("--batch", required=True)
    apply_parser.add_argument("--paper", required=True)
    apply_parser.add_argument("--no-render", action="store_true")
    status_parser = sub.add_parser("status")
    status_parser.add_argument("--batch", required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "emit":
            result = emit(args.batch, args.paper, args.budget,
                          args.no_claim_verification, args.out)
            code = 1 if result.get("errors") else 0
        elif args.mode == "record":
            result = record(args.batch, args.response, args.paper)
            code = 1 if result.get("errors") else 0
        elif args.mode == "apply":
            result = apply(args.batch, args.paper, not args.no_render)
            code = 0
        else:
            result = status(args.batch)
            code = 0
    except SystemExit:
        raise
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"claim factcheck: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
