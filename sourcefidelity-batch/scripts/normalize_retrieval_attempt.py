#!/usr/bin/env python3
"""Fill retrieval_attempt and missing Not Judged reasons from source records."""
from __future__ import annotations
import argparse, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import batch_paths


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


def canonical_reason(note, current=""):
    """Classify a legacy reason from the finding note."""
    note = (note or "").casefold()
    if any(w in note for w in ("no reference entry", "no entry in the reference",
                               "has no entry", "not in the reference list",
                               "absence from the reference list")):
        return "no_reference_entry"
    if any(w in note for w in ("different book", "different author", "another author",
                               "different work", "different article", "wrong work",
                               "identifies another", "mismatch")):
        return "identity_unresolved"
    if any(w in note for w in ("403", "429", "401", "cloudflare", "captcha", "bot challenge",
                               "tls", "timeout", "timed out", "dead", "404", "login",
                               "javascript shell", "js shell", "could not be opened",
                               "could not be fetched", "access denied")):
        return "access_blocked"
    if any(w in note for w in ("abstract only", "only the abstract", "only an abstract")):
        return "abstract_only"
    if any(w in note for w in ("no extractable text", "book page", "blurb", "catalogue record",
                               "publisher summary", "publisher page", "identity only",
                               "not content evidence")):
        return "no_extractable_text"
    if any(w in note for w in ("not in the supplied extraction", "absent from the supplied extraction",
                               "no supplied", "no extraction", "no source text", "no window",
                               "no copy", "not supplied", "pages are absent")):
        return "no_window"
    if current == "no_relevant_full_text" or "no relevant" in note:
        return "no_relevant_full_text"
    return "no_extractable_text"


def normalize_data(data):
    """Fill retrieval_attempt and missing Not Judged reasons in one findings dict."""
    changed = 0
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
        reason = occurrence.get("not_judged_reason") or ""
        canonical = {"identity_unresolved","no_reference_entry","source_missing",
                     "access_blocked","no_extractable_text","abstract_only","no_window",
                     "over_budget","passage_not_found","absence_not_established",
                     "model_declined","samples_split","insufficient_samples",
                     "no_relevant_full_text"}
        if reason not in canonical:
            occurrence["not_judged_reason"] = canonical_reason(occurrence.get("note"), reason)
            changed += 1
    return changed


def normalize(root):
    changed = 0
    paths = ([str(folder / "findings.json") for folder in batch_paths.paper_folders(root)]
             + [str(folder / "findings.json") for folder in batch_paths.work_paper_folders(root)])
    for extra in (os.path.join(root, "paper", "findings.json"),
                  os.path.join(root, "_work", "paper", "findings.json")):
        if os.path.isfile(extra) and extra not in paths:
            paths.append(extra)
    for path in paths:
        data = json.load(open(path, encoding="utf-8"))
        changed += normalize_data(data)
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
