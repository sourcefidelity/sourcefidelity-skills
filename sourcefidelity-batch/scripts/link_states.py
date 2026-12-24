#!/usr/bin/env python3
"""Turn the review skill's link audit into the summary `hyperlinks` block.

The review skill owns the audit (`hyperlink_audit.py`). This module is the
batch side: it runs the audit for one paper, derives the classified counts, and
writes `_work/<paper>/hyperlinks.json`. `render_review.py` reads that file when
the findings do not supply the block, so the pipeline gets the new scope line
without a worker change.

    python -I link_states.py --paper PAPER.docx --out ROOT/_work/PID [--no-fetch]

Link fetching is on by default, because a request is both the reachability test
and a retrieval attempt. A fetched full-text body is written under
`<out>/_links/` and recorded on its row, so a working link gives the reviewer a
copy of the source. `--no-fetch` gives a fast classification pass only.

`refresh()` rewrites `summary.json` and the review's scope line after a
reappraisal, when new sources change a link's state.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                              "sourcefidelity-review", "scripts")
sys.path.insert(0, HERE)
if REVIEW_SCRIPTS not in sys.path:
    sys.path.insert(0, REVIEW_SCRIPTS)
import hyperlink_audit as ha  # noqa: E402
import batch_paths  # noqa: E402

STATES = ("absent", "non_linkable", "non_permanent", "record_only", "full_text",
          "invalid_identifier", "unreachable", "blocked", "dead", "verified",
          "wrong_work", "unchecked")
ENVIRONMENT = ("unreachable", "tls", "timeout")


def _norm_entry(text):
    return " ".join(str(text or "").split()).casefold()


def map_rows_to_references(rows, references):
    """R156: map H-namespace audit rows onto review reference IDs/source keys."""
    refs = [ref for ref in (references or []) if isinstance(ref, dict)]
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        entry = _norm_entry(row.get("entry"))
        url = str(row.get("url") or "")
        match = None
        for ref in refs:
            verbatim = _norm_entry(ref.get("verbatim"))
            if entry and verbatim and (verbatim.startswith(entry) or entry.startswith(verbatim)):
                match = ref
                break
            if url and url in str(ref.get("verbatim") or "") + " " + str(ref.get("url") or ""):
                match = ref
                break
        if match:
            row["reference_id"] = match.get("id", row.get("reference_id", ""))
            if match.get("source_key"):
                row["source_key"] = match["source_key"]
    return rows


def apply_invalid_identifier_findings(findings, rows):
    """R154: malformed DOI/URL raises Category A on the matched reference."""
    updated = {**(findings or {})}
    updated["references"] = [dict(ref) if isinstance(ref, dict) else ref
                             for ref in (findings or {}).get("references", []) or []]
    by_id = {ref.get("id"): ref for ref in updated["references"] if isinstance(ref, dict)}
    for row in rows or []:
        if not isinstance(row, dict) or row.get("link_class") not in ("invalid_identifier", "invalid-identifier"):
            continue
        ref = by_id.get(row.get("reference_id"))
        if not ref:
            continue
        message = "invalid DOI/URL supplied"
        apa = ref.get("apa")
        if isinstance(apa, str):
            apa = [apa] if apa else []
        else:
            apa = list(apa or [])
        if message not in apa:
            apa.append(message)
        ref["apa"] = apa
        categories = [part for part in str(ref.get("category") or "").replace(" ", "").split("+") if part]
        if "A" not in categories:
            categories.append("A")
        ref["category"] = "+".join(dict.fromkeys(categories))
    return updated


def apply_invalid_identifier_hyperlinks(findings, rows):
    """R205: malformed DOI/URL with no usable link becomes an HL finding."""
    updated = {**(findings or {})}
    summary = updated.setdefault("summary", {})
    missing = list(summary.get("hyperlinks_missing") or [])
    have = {str(item.get("work") if isinstance(item, dict) else item) for item in missing}
    refs = {ref.get("id"): ref for ref in updated.get("references", []) or []
            if isinstance(ref, dict)}
    for row in rows or []:
        if not isinstance(row, dict) or row.get("link_class") != "invalid_identifier":
            continue
        if row.get("url"):
            continue
        rid = row.get("reference_id", "")
        ref = refs.get(rid, {})
        work = f"{rid} — {str(ref.get('verbatim') or row.get('entry', ''))[:60]}"
        if work in have:
            continue
        detail = "; ".join(row.get("invalid_identifier") or []) or "invalid identifier"
        missing.append({"work": work, "reason": "no usable link: " + detail})
        have.add(work)
    summary["hyperlinks_missing"] = missing
    if missing:
        lines = summary.setdefault("category_a", [])
        if "invalid DOI/URL supplied" not in lines:
            lines.append("invalid DOI/URL supplied")
    return updated


def block_from_report(report):
    """Classified counts for one audit report."""
    counts = {key: 0 for key in STATES}
    for row in report.get("rows", []):
        state = row.get("link_class") or ""
        fetch = (row.get("fetch") or {}).get("state") or ""
        primary = None
        if state == "not-linkable":
            counts["non_linkable"] += 1
        elif state == "absent":
            counts["absent"] += 1
        elif state == "non-permanent":
            counts["non_permanent"] += 1
        elif state == "record-only":
            counts["record_only"] += 1
        elif state == "invalid_identifier" or fetch == "invalid_identifier":
            counts["invalid_identifier"] += 1
        elif state == "wrong-work":
            counts["wrong_work"] += 1
        elif state in ("full-text", "doi", "permanent"):
            if fetch in ("record-only", "record_only"):
                counts["record_only"] += 1
            elif fetch in ENVIRONMENT:
                counts["unreachable"] += 1
            elif fetch in ("blocked", "login-page"):
                counts["blocked"] += 1
            elif fetch == "dead":
                counts["dead"] += 1
            elif fetch == "ok":
                counts["verified"] += 1
            elif state == "full-text":
                counts["full_text"] += 1
            else:
                counts["unchecked"] += 1
        primary_fetch = "blocked" if fetch == "login-page" else fetch
        primary = (primary_fetch if primary_fetch in ("dead", "blocked", "unreachable") else
                   ("dead" if state == "dead" else "blocked" if state == "blocked"
                    else "unreachable" if state == "unreachable" else ""))
        if primary:
            archived = any((link.get("fetch") or {}).get("state") == "ok"
                           for link in row.get("alternative_locations", []) or [])
            counts[f"{primary}_with_archive"] = counts.get(f"{primary}_with_archive", 0) + int(archived)
            counts[f"{primary}_without_archive"] = counts.get(f"{primary}_without_archive", 0) + int(not archived)
    return counts


def audit_paper(paper_docx, fetch=True, timeout=15, delay=0.5, save_dir=None,
                wayback=True):
    """(report, block) for one paper; Wayback is checked for dead/blocked links."""
    previous = ha.SAVE_DIR
    try:
        ha.SAVE_DIR = save_dir
        report = ha.audit(paper_docx, fetch=fetch, timeout=timeout, delay=delay,
                          wayback=wayback)
    finally:
        ha.SAVE_DIR = previous
    report["paper_path"] = os.path.abspath(paper_docx)
    return report, block_from_report(report)


def reaudit_from_cache(root, paper_id):
    """Re-run the audit for a paper from the document path in its report."""
    path = os.path.join(root, "_work", paper_id, "hyperlinks.json")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    paper_docx = data.get("paper") or ""
    if not paper_docx or not os.path.exists(paper_docx):
        return None
    report, block = audit_paper(paper_docx, fetch=True,
                                save_dir=os.path.join(root, "_work", paper_id, "_links"),
                                wayback=True)
    write(os.path.join(root, "_work", paper_id), report, block)
    return block


def write(work_dir, report, block):
    """Write the cached link report that the renderer reads."""
    os.makedirs(work_dir, exist_ok=True)
    path = os.path.join(work_dir, "hyperlinks.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"hyperlinks": block, "checked": report.get("checked", ""),
                   "paper": report.get("paper_path", ""),
                   "links_dir": os.path.join(work_dir, "_links"),
                   "rows": report.get("rows", [])}, handle,
                  indent=1, ensure_ascii=False)
        handle.write("\n")
    return path


def load_cached_report(root, paper_id):
    """The raw cached audit report (rows plus metadata) when one exists."""
    work = batch_paths.paper_folder(os.path.join(root, "_work"), paper_id)
    paths = [os.path.join(work, "hyperlinks.json"),
             os.path.join(work, "hyperlink-audit.json")]
    if paper_id == "paper":
        paths.append(os.path.join(root, "_work", "hyperlink-audit.json"))
    for path in paths:
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("rows"), list):
            return data
    return None


def load_cached(root, paper_id):
    """Classified observations from either workflow's saved audit."""
    work = batch_paths.paper_folder(os.path.join(root, "_work"), paper_id)
    paths = [os.path.join(work, "hyperlinks.json"),
             os.path.join(work, "hyperlink-audit.json")]
    if paper_id == "paper":
        paths.append(os.path.join(root, "_work", "hyperlink-audit.json"))
    for path in paths:
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        if isinstance(data.get("rows"), list) and (data["rows"] or "hyperlinks" not in data):
            return block_from_report(data)
        if isinstance(data.get("hyperlinks"), dict):
            return data["hyperlinks"]
    return None


def reconcile_folder(root, folder, paper_id):
    """Recompute summary/review link states from the cached raw audit rows."""
    report = load_cached_report(root, paper_id)
    if report is None:
        return []
    block = block_from_report(report)
    if not block:
        return []
    return refresh(folder, block)


def update_scope(text, line):
    """Replace either report layout's hyperlink scope line."""
    pattern = re.compile(r"(?m)^Hyperlinks(?: missing)?: .*$")
    if pattern.search(text):
        return pattern.sub(lambda _match: line, text, count=1)
    anchor = "## Summary of academic-integrity findings"
    return text.replace(anchor, line + "\n\n" + anchor, 1)


def apply_observations(summary, block):
    """Refresh observations while retaining the adjudicated HL count."""
    if not block:
        return
    refs = summary.get("references")
    legacy_links = refs.get("link_states") if isinstance(refs, dict) else None
    prior = summary.get("hyperlinks") or legacy_links or {}
    hl = summary.get("finding_counts", {}).get("HL")
    if hl is None:
        hl = prior.get("hl_total", block.get("hl_total", 0))
    links = {**block, "hl_total": hl}
    summary["hyperlinks"] = links
    if isinstance(summary.get("references"), dict):
        summary["references"]["link_states"] = links


def refresh(folder, block):
    """Set the block in summary.json and rewrite the review's scope line."""
    changed = []
    summary_path = os.path.join(folder, "summary.json")
    try:
        with open(summary_path, encoding="utf-8") as handle:
            summary = json.load(handle)
        apply_observations(summary, block)
        block = summary["hyperlinks"]
        with open(summary_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(summary, handle, indent=1, ensure_ascii=False)
            handle.write("\n")
        changed.append(summary_path)
    except (OSError, ValueError):
        pass
    review_path = os.path.join(folder, "review.md")
    try:
        import render_review
        lines = render_review.hyperlink_scope_lines({"hyperlinks": block})
    except Exception:  # noqa: BLE001
        lines = []
    if lines:
        with open(review_path, encoding="utf-8") as handle:
            text = handle.read()
        text = update_scope(text, lines[0])
        with open(review_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        changed.append(review_path)
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--paper", required=True, help="masked paper DOCX")
    parser.add_argument("--out", required=True, help="work directory for one paper")
    parser.add_argument("--no-fetch", action="store_true",
                        help="classify only; do not request links")
    parser.add_argument("--timeout", type=int, default=10)
    args = parser.parse_args(argv)
    report, block = audit_paper(args.paper, fetch=not args.no_fetch,
                                timeout=args.timeout,
                                save_dir=os.path.join(args.out, "_links"))
    path = write(args.out, report, block)
    print(json.dumps({"path": path, "hyperlinks": block}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
