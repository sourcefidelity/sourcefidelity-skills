#!/usr/bin/env python3
"""Fill retrieval_attempt and missing Not Judged reasons from source records."""
from __future__ import annotations
import argparse, glob, json, os


def infer_reason(note):
    note = (note or "").casefold()
    if any(w in note for w in ("no entry", "not in the reference", "identity unresolved",
                               "no matching reference")):
        return "identity_unresolved"
    if any(w in note for w in ("403", "blocked", "captcha", "js shell", "login",
                               "not opened", "could not be read", "unreadable")):
        return "source_unreadable"
    if any(w in note for w in ("no supplied", "no extraction", "no source text",
                               "no window", "no copy", "not supplied")):
        return "no_window"
    return "model_abstained"


def normalize(root):
    changed = 0
    paths = (glob.glob(os.path.join(root, "P*", "findings.json"))
             + glob.glob(os.path.join(root, "_work", "P*", "findings.json")))
    for path in paths:
        data = json.load(open(path, encoding="utf-8"))
        refs = {ref.get("id"): ref for ref in data.get("references", []) or []}
        for occurrence in data.get("occurrences", []) or []:
            if occurrence.get("judgment") != "Not Judged":
                continue
            cited = [refs[rid] for rid in occurrence.get("cited_r_ids", []) or [] if rid in refs]
            if not occurrence.get("retrieval_attempt"):
                if not cited:
                    occurrence["retrieval_attempt"] = "no_copy"
                elif any(ref.get("retrieval") in ("not_retrieved", "unverifiable") for ref in cited):
                    occurrence["retrieval_attempt"] = "attempted_blocked"
                elif any(ref.get("retrieval") == "identity_only" for ref in cited):
                    occurrence["retrieval_attempt"] = "attempted_blocked"
                else:
                    occurrence["retrieval_attempt"] = "attempted_ok"
                changed += 1
            if not occurrence.get("not_judged_reason"):
                occurrence["not_judged_reason"] = infer_reason(occurrence.get("note"))
                changed += 1
        json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return changed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    args = ap.parse_args()
    print(json.dumps({"changed": normalize(os.path.abspath(args.batch))}, indent=1))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
