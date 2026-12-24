#!/usr/bin/env python3
"""List Not Judged claims whose citation/reference identity needs reconciliation."""
from __future__ import annotations
import argparse, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import batch_paths

def scan(root):
    registry=json.load(open(os.path.join(root,"source_registry.json"),encoding="utf-8")).get("works",{})
    rows=[]
    for folder in batch_paths.paper_folders(root):
        path = folder / "findings.json"
        if not path.is_file():
            continue
        pid=folder.name
        data=json.load(open(path,encoding="utf-8"))
        refs={ref.get("id"):ref for ref in data.get("references",[]) or []}
        for occ in data.get("occurrences",[]) or []:
            if occ.get("judgment") != "Not Judged":
                continue
            if occ.get("not_judged_reason") not in ("identity_unresolved","no_reference_entry"):
                continue
            cited=occ.get("cited_r_ids") or []
            missing=[rid for rid in cited if rid not in refs]
            identities={}
            for rid in cited:
                key=(refs.get(rid) or {}).get("source_key", "")
                identities[rid]={"source_key": key,
                                 "identity_status": (registry.get(key) or {}).get("identity_status", "unresolved")}
            rows.append({"paper":pid,"claim":occ.get("id"),"marker":occ.get("marker",""),
                         "cited_r_ids":cited,"missing_reference_ids":missing,
                         "missing_reference_entry": (not cited) or bool(missing),
                         "reason":occ.get("not_judged_reason"),
                         "identities":identities,
                         "detail":(occ.get("note") or "")[:300]})
    return rows

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch",required=True)
    args=ap.parse_args()
    root=os.path.abspath(args.batch); rows=scan(root)
    path=os.path.join(root,"_work","identity-reconciliation.json")
    os.makedirs(os.path.dirname(path),exist_ok=True)
    json.dump({"schema":"identity-reconciliation-v1","claims":rows},open(path,"w",encoding="utf-8"),indent=1)
    print(json.dumps({"claims":len(rows),"missing_reference_ids":sum(len(r["missing_reference_ids"]) for r in rows)},indent=1))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
