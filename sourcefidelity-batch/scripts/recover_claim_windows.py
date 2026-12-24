#!/usr/bin/env python3
"""Attach claim-specific lookup windows to a task for packetless claims.

For an occurrence that has an extracted cited source but no candidate window
(candidate extraction missed a bullet/merged marker), run lookup.py with an
explicit query and attach the hit as a window.  If the occurrence has a
candidate with the same marker, that candidate is extended; otherwise a
synthetic candidate is added and marked confirmed in the inventory.  This is
recovery for a bounded packet, never evidence for a judgment by itself.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def save(path, value):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=1)
        handle.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--paper", required=True)
    ap.add_argument("--claim", required=True)
    ap.add_argument("--ref", required=True, help="cited r_id whose extraction is searched")
    ap.add_argument("--query", required=True)
    ap.add_argument("--window", type=int, default=500)
    ap.add_argument("--max", type=int, default=2)
    ap.add_argument("--candidate", default="", help="override candidate id")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.batch)
    work = os.path.join(root, "_work", args.paper)
    inv_path = os.path.join(root, args.paper, "inventory.json")
    task_path = os.path.join(work, "task.json")
    inv = load(inv_path)
    task = load(task_path)
    occ = next((o for o in inv.get("occurrences", []) if o.get("id") == args.claim), None)
    if occ is None:
        raise SystemExit(f"unknown claim {args.claim}")
    src = (task.get("sources") or {}).get(args.ref) or {}
    text_path = src.get("extraction") or ""
    if not text_path or not os.path.exists(text_path):
        raise SystemExit(f"no extraction for {args.ref}")
    pages_path = os.path.join(os.path.dirname(text_path), "pages.csv")
    lookup = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lookup.py")
    proc = subprocess.run([sys.executable, "-I", lookup, "--text", text_path,
                           "--pages", pages_path, "--query", args.query,
                           "--window", str(args.window), "--max", str(args.max)],
                          capture_output=True, text=True, check=True)
    hits = json.loads(proc.stdout).get("hits") or []
    if not hits:
        raise SystemExit("no lookup hits; no window attached")

    citations = task.setdefault("candidates", {}).setdefault("citations", [])
    cid = args.candidate
    if not cid:
        match = next((c for c in citations
                      if c.get("paragraph_id") == occ.get("paragraph_id")
                      and c.get("marker") == occ.get("marker")
                      and args.ref in (c.get("likely_r_ids") or [])), None)
        if match is not None:
            cid = match["id"]
        else:
            match = next((c for c in citations
                          if c.get("paragraph_id") == occ.get("paragraph_id")
                          and c.get("marker") == occ.get("marker")), None)
            if match is not None:
                cid = match["id"]
                match.setdefault("likely_r_ids", [])
                if args.ref not in match["likely_r_ids"]:
                    match["likely_r_ids"].append(args.ref)
            else:
                cid = f"R222:{occ['id']}"
                citations.append({
                    "id": cid, "paragraph_id": occ.get("paragraph_id"),
                    "marker": occ.get("marker"), "kind": "narrative",
                    "sentence": occ.get("statement", ""),
                    "likely_r_ids": list(occ.get("cited_r_ids") or [args.ref]),
                    "reference_members": [{"marker": occ.get("marker"),
                                           "candidate_r_ids": list(occ.get("cited_r_ids") or [args.ref]),
                                           "r_id": args.ref}],
                    "confidence": "claim_recovery", "locator": "",
                    "window_status": "claim_lookup",
                })
                inv.setdefault("dispositions", {})[cid] = "confirmed"
    windows = task.setdefault("windows", {})
    current = windows.setdefault(cid, [])
    existing = {w.get("window_id") for w in current}
    for i, hit in enumerate(hits, 1):
        wid = f"{cid}:{args.ref}:recovery:{len(current) + i}"
        if wid in existing:
            continue
        current.append({
            "window_id": wid, "r_id": args.ref,
            "source_key": src.get("source_key") or args.ref,
            "source_object_key": src.get("source_object_key") or args.ref,
            "printed_page": hit.get("printed_page") or "",
            "locator": "", "text": hit.get("text") or "",
            "fallback": "claim_recovery", "query": args.query,
        })
    task.setdefault("window_status", {})[cid] = {
        "status": "found", "count": len(current),
        "likely_r_ids": list(occ.get("cited_r_ids") or [args.ref]),
        "by_reference": {args.ref: {"r_id": args.ref, "status": "found"}},
        "fallbacks": ["claim_lookup"],
    }
    save(inv_path, inv)
    save(task_path, task)
    print(json.dumps({"claim": args.claim, "candidate": cid,
                      "windows": len(current), "hits": len(hits)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
