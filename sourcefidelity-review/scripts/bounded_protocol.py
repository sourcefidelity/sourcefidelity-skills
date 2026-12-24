#!/usr/bin/env python3
"""R205 default bounded-review protocol for a prepared single-paper root.

    bounded_protocol.py --root ROOT prepare
    bounded_protocol.py --root ROOT record-single
    bounded_protocol.py --root ROOT escalate-emit [--groups 2]
    bounded_protocol.py --root ROOT escalate-record
    bounded_protocol.py --root ROOT finalize
    bounded_protocol.py --root ROOT dossier [--chunks N]
    bounded_protocol.py --root ROOT apply-supplement --supplement FILE

The host answers `_work/paper/panel-requests/*.request.json` into
`_work/paper/single-responses/<claim_id>.response.json`, and each
`escalation-groups/group-N.json` into `_work/paper/escalation-responses/`.
All verdicts are centrally validated before they are recorded.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
BATCH = SKILLS / "sourcefidelity-batch" / "scripts"
SHARED = SKILLS / "sourcefidelity-shared"
for path in (HERE, BATCH, SHARED):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import claim_panel  # noqa: E402
import claim_escalation  # noqa: E402
import one_paper  # noqa: E402
import reference_dossier  # noqa: E402
import review_supplement  # noqa: E402


def _alias(root, paper="paper", pid="P1"):
    root = Path(root)
    for link, target in ((root / pid, paper), (root / "_work" / pid, paper)):
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.exists() or link.is_symlink():
            continue
        os.symlink(target, link)


def _root(args):
    return Path(args.root).resolve()


def _keys(pid):
    return (pid,)


def _clean_metadata(inventory):
    """Fresh-review findings metadata from an inventory (no prior annotations)."""
    uncited = []
    for item in inventory.get("uncited") or []:
        record = dict(item)
        if not record.get("statement") and record.get("text"):
            record["statement"] = record["text"]
        if not record.get("locator") and record.get("paragraph_id"):
            record["locator"] = record["paragraph_id"]
        uncited.append(record)
    return {
        "references": inventory.get("references") or [],
        "works": inventory.get("works") or [],
        "uncited": uncited,
        "status": "complete",
        "summary": {
            "category_a": [],
            "category_b": (["uncited substantive passages"] if uncited else []),
            "hyperlinks_missing": [],
        },
    }


def stage(args):
    """Stage one batch paper into a fresh single-paper root without touching it."""
    batch = Path(args.batch_root).resolve()
    pid = args.paper
    source_paper = batch / pid
    source_work = batch / "_work" / pid
    if not source_paper.is_dir() or not source_work.is_dir():
        raise SystemExit(f"batch paper missing: {source_paper} or {source_work}")
    out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"stage output must be empty or new: {out}")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_paper, out / "paper")
    shutil.copytree(source_work, out / "_work" / "paper")
    registry = batch / "source_registry.json"
    if registry.exists():
        shutil.copy2(registry, out / "source_registry.json")
    inventory = json.loads((out / "paper" / "inventory.json").read_text(encoding="utf-8"))
    metadata = _clean_metadata(inventory)
    for path in (out / "paper" / "findings.json", out / "_work" / "paper" / "findings.json"):
        path.write_text(json.dumps(metadata, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "_work" / "paper" / "inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    _alias(out)
    print(json.dumps({"staged": str(out), "paper": pid,
                      "occurrences": len(inventory.get("occurrences", [])),
                      "references": len(inventory.get("references", []))}))
    return 0


def align_references(args):
    """Align a stale task's reference IDs/sources/windows to the inventory by source_key."""
    root = _root(args)
    work = root / "_work" / "paper"
    task_path = work / "task.json"
    task = json.loads(task_path.read_text(encoding="utf-8"))
    inventory = json.loads((root / "paper" / "inventory.json").read_text(encoding="utf-8"))
    by_key = {}
    for ref in inventory.get("references", []) or []:
        if ref.get("source_key"):
            by_key.setdefault(ref["source_key"], ref["id"])
    mapping = {}
    for rid, source in (task.get("sources") or {}).items():
        new_id = by_key.get(source.get("source_key"))
        if new_id:
            mapping[rid] = new_id
    if not mapping:
        raise SystemExit("no task source_key matched an inventory reference")
    new_sources, seen = {}, set()
    for rid, source in (task.get("sources") or {}).items():
        new_id = mapping.get(rid)
        if not new_id or new_id in seen:
            continue
        new_sources[new_id] = source
        seen.add(new_id)
    refs_by_id = {ref.get("id"): ref for ref in inventory.get("references", []) or []}
    new_refs, seen = [], set()
    for ref in (task.get("candidates") or {}).get("references", []) or []:
        new_id = mapping.get(ref.get("id"))
        if not new_id or new_id in seen:
            continue
        clone = dict(ref)
        clone["id"] = new_id
        clone["verbatim"] = refs_by_id[new_id].get("verbatim", clone.get("verbatim", ""))
        new_refs.append(clone)
        seen.add(new_id)
    new_refs.sort(key=lambda item: int(str(item.get("id", "R0")).lstrip("R") or 0))
    new_windows = {}
    for cid, windows in (task.get("windows") or {}).items():
        kept = []
        for window in windows:
            new_id = mapping.get(window.get("r_id"))
            if not new_id:
                continue
            clone = dict(window)
            clone["r_id"] = new_id
            kept.append(clone)
        if kept:
            new_windows[cid] = kept
    task.setdefault("candidates", {})["references"] = new_refs
    task["sources"] = new_sources
    task["windows"] = new_windows
    backup = task_path.with_name("task.pre-align.json")
    if not backup.exists():
        backup.write_text(task_path.read_text(encoding="utf-8"), encoding="utf-8")
    task_path.write_text(json.dumps(task, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"aligned": str(root), "source_keys_mapped": len(mapping),
                      "task_refs": len(new_refs), "window_candidates": len(new_windows)}))
    return 0


def screen(args):
    """Report packet readiness and stale task/inventory reference drift."""
    root = Path(args.batch_root).resolve()
    folders = (root / args.paper,) if args.paper else tuple(sorted(p for p in root.glob("P*") if p.is_dir()))
    rows = []
    for folder in folders:
        pid = folder.name
        work, inventory, task, plan, prepared = claim_panel._prepared(str(root), pid)
        ready = sum(1 for _cid, _oid, packet, _lim in prepared if packet)
        refs = {item.get("id"): item.get("verbatim") for item in inventory.get("references", []) or []}
        task_refs = {item.get("id"): item.get("verbatim")
                     for item in (task.get("candidates") or {}).get("references", []) or []}
        shared = set(refs) & set(task_refs)
        drift = sum(1 for rid in shared if " ".join(str(refs[rid] or "").split())
                    != " ".join(str(task_refs[rid] or "").split()))
        rows.append({"paper": pid, "claims": len(prepared), "ready": ready,
                     "inventory_refs": len(refs), "task_refs": len(task_refs),
                     "reference_id_drift": drift})
    print(json.dumps({"papers": rows}, ensure_ascii=False, indent=1))
    return 0


def prepare(args):
    root = _root(args)
    _alias(root)
    return claim_panel.emit(str(root), _keys("P1"))


def record_single(args):
    root = _root(args)
    _alias(root)
    claim_panel.single_record(str(root), _keys("P1"))
    return claim_panel.render(str(root), samples=0, keys=_keys("P1"), authoritative=True)


def escalate_emit(args):
    root = _root(args)
    _alias(root)
    claim_escalation.emit(str(root), _keys("P1"), "non-supports", with_reserve=True,
                          with_recovery=True, reserve_limit=int(getattr(args, "reserve_limit", 4)),
                          cost_cap=bool(getattr(args, "cost_cap", False)))
    work = root / "_work" / "P1"
    requests = sorted((work / "escalation-requests").glob("*.request.json"))
    groups = max(1, int(args.groups))
    size = max(1, (len(requests) + groups - 1) // groups)
    bundle = []
    for number, start in enumerate(range(0, len(requests), size), start=1):
        chunk = requests[start:start + size]
        path = work / "escalation-groups" / f"group-{number}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "schema": "claim-escalation-group-v1", "group": number,
            "claims": [item.name[:-len(".request.json")] for item in chunk],
            "requests": [str(item) for item in chunk],
        }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        bundle.append(str(path))
    print(json.dumps({"groups": bundle, "requests": len(requests)}, ensure_ascii=False, indent=1))
    return 0


def escalate_record(args):
    root = _root(args)
    claim_escalation.record(str(root), _keys("P1"))
    return claim_panel.render(str(root), samples=0, keys=_keys("P1"), authoritative=True)


def _run(command):
    result = subprocess.run([sys.executable, "-I", *map(str, command)],
                            capture_output=True, text=True)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode:
        raise SystemExit((result.stderr or result.stdout)[-800:])
    return result


def finalize(args):
    root = _root(args)
    findings = str(root / "paper" / "findings.json")
    one_paper.deterministic_formatting(str(root), findings)
    one_paper.deterministic_links(str(root), findings)
    one_paper.deterministic_correspondence(str(root))
    gate = BATCH / "reading_gate.py"
    _run([gate, "run", "--batch", root, "--paper", "paper"])
    _run([gate, "apply", "--batch", root, "--paper", "paper"])
    _run([BATCH / "render_review.py", "--batch", root, "--paper", "paper",
          "--inventory", root / "paper" / "inventory.json", "--findings", findings,
          "--strict-inventory", "--require-gate", "--reconcile-summary"])
    print(json.dumps({"finalized": str(root / "paper" / "review.md")}))
    return 0


def dossier(args):
    root = _root(args)
    work = root / "_work" / "paper"
    work.mkdir(parents=True, exist_ok=True)
    payload = reference_dossier.build(str(root), "paper")
    chunks = max(1, int(getattr(args, "chunks", 1) or 1))
    if chunks == 1:
        out = work / "compact-supplement-dossier.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"dossier": str(out), "bytes": out.stat().st_size}))
        return 0
    refs = list(payload.get("references") or [])
    size = max(1, (len(refs) + chunks - 1) // chunks)
    paths = []
    for number, start in enumerate(range(0, len(refs), size), start=1):
        part = dict(payload)
        ref_subset = refs[start:start + size]
        part["references"] = ref_subset
        ref_ids = {str(item.get("id")) for item in ref_subset if isinstance(item, dict)}
        metadata = payload.get("source_metadata")
        if isinstance(metadata, dict):
            part["source_metadata"] = {key: value for key, value in metadata.items()
                                       if str(key) in ref_ids}
        part["chunk"] = {"number": number, "of": chunks}
        out = work / f"compact-supplement-dossier-{number}.json"
        out.write_text(json.dumps(part, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        paths.append({"dossier": str(out), "bytes": out.stat().st_size,
                      "references": len(part["references"])})
    print(json.dumps({"chunks": paths}, ensure_ascii=False, indent=1))
    return 0


def apply_supplement(args):
    root = _root(args)
    supplement_path = Path(args.supplement).resolve()
    findings_path = root / "paper" / "findings.json"
    inventory_path = root / "paper" / "inventory.json"
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    supplement = json.loads(supplement_path.read_text(encoding="utf-8"))
    merged = review_supplement.apply(findings, supplement)
    findings_path.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # Add supplemental uncited records to the validated inventory as well.
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    uncited = inventory.setdefault("uncited", [])
    have = {item.get("id") for item in uncited if isinstance(item, dict)}
    for record in supplement.get("uncited") or []:
        if isinstance(record, dict) and record.get("id") and record["id"] not in have:
            uncited.append({key: value for key, value in record.items()
                            if key not in ("category", "summary_category",
                                           "academic_practice", "issue_type")})
            have.add(record["id"])
    inventory_path.write_text(json.dumps(inventory, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for name in ("findings.json", "inventory.json"):
        (root / "_work" / "paper" / name).write_text(
            (root / "paper" / name).read_text(encoding="utf-8"), encoding="utf-8")
    _run([BATCH / "render_review.py", "--batch", root, "--paper", "paper",
          "--inventory", inventory_path, "--findings", findings_path,
          "--strict-inventory", "--reconcile-summary"])
    print(json.dumps({"supplement_applied": str(supplement_path),
                      "category_a": len(merged.get("summary", {}).get("category_a", [])),
                      "category_b": len(merged.get("summary", {}).get("category_b", []))}))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=False, default="")
    modes = parser.add_subparsers(dest="mode", required=True)
    p = modes.add_parser("stage")
    p.add_argument("--batch-root", required=True)
    p.add_argument("--paper", required=True)
    p.add_argument("--out", required=True)
    p = modes.add_parser("screen")
    p.add_argument("--batch-root", required=True)
    p.add_argument("--paper", default="")
    modes.add_parser("align-references")
    modes.add_parser("prepare")
    modes.add_parser("record-single")
    p = modes.add_parser("escalate-emit")
    p.add_argument("--groups", type=int, default=2)
    p.add_argument("--reserve-limit", type=int, default=4)
    p.add_argument("--cost-cap", action="store_true")
    modes.add_parser("escalate-record")
    modes.add_parser("finalize")
    p = modes.add_parser("dossier")
    p.add_argument("--chunks", type=int, default=1)
    p = modes.add_parser("apply-supplement")
    p.add_argument("--supplement", required=True)
    args = parser.parse_args(argv)
    if args.mode == "stage":
        return stage(args)
    if args.mode == "screen":
        return screen(args)
    if args.mode == "align-references":
        return align_references(args)
    if not args.root:
        parser.error("--root is required for this mode")
    return {
        "prepare": prepare,
        "record-single": record_single,
        "escalate-emit": escalate_emit,
        "escalate-record": escalate_record,
        "finalize": finalize,
        "dossier": dossier,
        "apply-supplement": apply_supplement,
    }[args.mode](args)


if __name__ == "__main__":
    raise SystemExit(main())
