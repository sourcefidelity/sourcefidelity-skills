#!/usr/bin/env python3
"""Run the abstract-only topical-attention stage over a batch.

    abstract_attention_pass.py prepare --batch ROOT [--papers P1,P2] [--no-fetch]
    abstract_attention_pass.py record  --batch ROOT [--papers P1,P2] [--no-merge]
    abstract_attention_pass.py status  --batch ROOT

`prepare` ensures each paper has `claims.json` and identity-checked abstracts
(`fetch_abstracts.py`), builds the bounded abstract-scope packets, and writes one
request per source/chunk under `_work/<paper>/abstract-requests/` plus the
batch manifest `_work/abstract-requests.json`. It never calls a model.

An external worker answers each request and writes `<request>.response.json`
next to it. `record` validates and stores the responses, attaches the
high-confidence marks (`_work/<paper>/abstract-attention.json`), and merges them
into `findings.json` and `summary.json` as report-only `abstract_attention`.

Abstracts are metadata, never evidence: this stage never changes a judgment, a
Category A/B item or a flag.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SKILLS, "sourcefidelity-shared"))
import batch_paths  # noqa: E402
from sourcefidelity_core import abstract_scope as core  # noqa: E402
import fetch_abstracts  # noqa: E402
import abstract_scope  # noqa: E402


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


def papers(root, keys=()):
    wanted = {key.strip() for key in keys if key.strip()}
    return [path for path in sorted(Path(root).glob("P*"))
            if path.is_dir() and (not wanted or path.name in wanted)]


def claims_plan(root, paper):
    """One claim span per inventory occurrence, as claim_panel.claims_plan."""
    work = Path(batch_paths.artifact(os.path.join(root, "_work"), paper))
    plan_path = work / "claims.json"
    if plan_path.exists():
        return load(plan_path, []) or []
    inventory = load(Path(root) / paper / "inventory.json") or load(
        work / "inventory.json")
    plan = [{"occurrence_id": item["id"], "start": 0,
             "end": len(item.get("statement") or ""), "kind": "claim"}
            for item in inventory.get("occurrences", []) if item.get("statement")]
    write_json(plan_path, plan)
    return plan


def request_path(work, call_id):
    safe = call_id.replace(":", "__").replace("/", "_")
    return Path(work) / "abstract-requests" / (safe + ".request.json")


def prepare(root, keys=(), fetch=True):
    manifest_path = os.path.join(root, "_work", "abstract-requests.json")
    manifest = {row["request"]: row
                for row in load(manifest_path, {}).get("requests", [])
                if row.get("request")}
    summary = []
    for folder in papers(root, keys):
        paper = folder.name
        work = Path(batch_paths.artifact(os.path.join(root, "_work"), paper))
        if not (work / "task.json").exists():
            summary.append({"paper": paper, "skipped": "no task"})
            continue
        claims_plan(root, paper)
        fetched = {}
        if fetch:
            try:
                fetched = fetch_abstracts.run(root, paper)
            except (OSError, ValueError, KeyError) as exc:
                fetched = {"error": str(exc)}
        try:
            made = abstract_scope.prepare(root, paper)
        except (OSError, ValueError, KeyError) as exc:
            summary.append({"paper": paper, "error": str(exc), "fetch": fetched})
            continue
        calls = abstract_scope.calls_of(root, paper)
        written = 0
        for call in calls:
            path = request_path(work, call["call_id"])
            if path.exists():
                continue
            raw = core.request_bytes(call["packet"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            manifest[str(path)] = {"paper": paper, "call_id": call["call_id"],
                                   "source_key": call["source_key"],
                                   "claims": call["claim_ids"], "request": str(path)}
            written += 1
        summary.append({"paper": paper, "fetch": fetched,
                        "calls": len(calls), "requests_written": written})
    write_json(manifest_path, {"requests": list(manifest.values())})
    return summary


def response_path(request):
    return str(request)[:-len(".request.json")] + ".response.json"


def merge_marks(root, paper, marks):
    """Add report-only marks to findings/summary. Never touches judgments."""
    changed = False
    for rel in (os.path.join(root, paper, "findings.json"),
                os.path.join(root, "_work", paper, "findings.json")):
        if not os.path.exists(rel):
            continue
        findings = load(rel, {})
        if marks:
            findings["abstract_attention"] = marks
        else:
            findings.pop("abstract_attention", None)
        write_json(rel, findings)
        changed = True
    summary_path = os.path.join(root, paper, "summary.json")
    if os.path.exists(summary_path):
        summary = load(summary_path, {})
        summary["abstract_attention"] = len(marks)
        write_json(summary_path, summary)
        changed = True
    return changed


def record(root, keys=(), merge=True):
    manifest_path = os.path.join(root, "_work", "abstract-requests.json")
    rows = load(manifest_path, {}).get("requests", [])
    if not rows:
        return {"error": "no abstract requests; run prepare first"}
    if keys:
        wanted = {key.strip() for key in keys if key.strip()}
        rows = [row for row in rows if row.get("paper") in wanted]
    recorded, missing, failed = 0, [], []
    by_paper = {}
    for row in rows:
        resp = response_path(row["request"])
        if not os.path.exists(resp):
            missing.append(row["request"])
            continue
        try:
            abstract_scope.record(root, row["paper"], row["call_id"], load(resp, {}))
            recorded += 1
        except (OSError, ValueError, KeyError, TypeError) as exc:
            failed.append({"request": row["request"], "error": str(exc)})
    for row in rows:
        by_paper.setdefault(row["paper"], 0)
    papers_done = []
    for paper in sorted(by_paper):
        try:
            attached = abstract_scope.attach(root, paper)
            artifact = load(os.path.join(
                batch_paths.artifact(os.path.join(root, "_work"), paper),
                "abstract-attention.json"), {})
            if merge:
                merge_marks(root, paper, artifact.get("marks") or [])
            papers_done.append({"paper": paper, "marks": attached.get("marks", 0)})
        except (OSError, ValueError, KeyError) as exc:
            failed.append({"paper": paper, "error": str(exc)})
    return {"recorded": recorded, "missing_responses": len(missing),
            "failed": failed, "papers": papers_done}


def status(root):
    rows = []
    for folder in papers(root):
        paper = folder.name
        work = Path(batch_paths.artifact(os.path.join(root, "_work"), paper))
        artifact = load(work / "abstract-scope.json", {})
        attention = load(work / "abstract-attention.json", {})
        if not artifact and not attention:
            continue
        rows.append({"paper": paper,
                     "calls": len(artifact.get("calls") or []),
                     "responses": len(list((work / "abstract-responses").glob("*.json")))
                     if (work / "abstract-responses").exists() else 0,
                     "marks": len(attention.get("marks") or [])})
    return {"papers": rows, "marks": sum(row["marks"] for row in rows),
            "calls": sum(row["calls"] for row in rows)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--papers", default="")
    parser.add_argument("mode", choices=("prepare", "record", "status"))
    parser.add_argument("--no-fetch", action="store_true")
    parser.add_argument("--no-merge", action="store_true")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.batch)
    keys = [key.strip() for key in args.papers.split(",") if key.strip()]
    if args.mode == "prepare":
        result = prepare(root, keys, fetch=not args.no_fetch)
    elif args.mode == "record":
        result = record(root, keys, merge=not args.no_merge)
    else:
        result = status(root)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
