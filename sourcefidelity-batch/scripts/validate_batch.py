#!/usr/bin/env python3
"""Validate a rendered batch's summaries and optional findings.

    python3 -I validate_batch.py --batch ROOT [--strict]

Checks schema-3 required fields, occurrence arithmetic, reference arithmetic,
source vocabulary, flags consistent with the raw lists, and — when
`_work/<paper>/findings.json` exists — that every C/R/W/U item in the
findings appears in the summary counts and that Supports/Contradicts entries
carry evidence and a locator. Exit code 1 on errors.
"""
from __future__ import annotations

import argparse
import glob
import os as _bootstrap_os
import sys as _bootstrap_sys
_BOOTSTRAP_HERE = _bootstrap_os.path.dirname(_bootstrap_os.path.abspath(__file__))
if _BOOTSTRAP_HERE not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, _BOOTSTRAP_HERE)
import paper_index  # noqa: E402
import render_review  # noqa: E402
from sourcefidelity_core import finding_counts
from sourcefidelity_core import not_judged
from sourcefidelity_core import reference_language
from sourcefidelity_core import uncited_verification
import formatting  # noqa: E402
import uncited_adjudicate  # noqa: E402
import json
import os
import re
import sys


# Windows pipes stdout through the ANSI code page, which cannot encode CJK
# paths, names or quoted passages; emit UTF-8 so a redirected run cannot fail.
def _utf8_streams():
    """Reconfigure stdout/stderr to UTF-8 where the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_streams()


REQUIRED = ["schema_version", "paper_id", "word_counts", "occurrences",
            "references", "works_discussed", "uncited_passages",
            "category_a_findings", "category_b",
            "sources", "flags", "status"]
ID_OUT = {"confirmed", "confirmed_with_minor_differences", "possible_match",
          "bibliographic_conflict", "nonexistent_as_cited",
          "unlocated_after_search", "insufficient_metadata", "search_incomplete"}
SEARCH = {"searched", "partial", "not_searched"}
RETRIEVAL = {"retrieved", "not_retrieved", "identity_only", "nonexistent", "unverifiable"}


def artifact_parity_errors(findings, summary):
    """Compare findings counts with the rendered summary, not just finding IDs."""
    errors = []
    if not isinstance(findings, dict) or not isinstance(summary, dict):
        return errors
    if summary.get("uncited_passages") != len(findings.get("uncited", []) or []):
        errors.append(f"summary uncited_passages {summary.get('uncited_passages')} != "
                      f"findings {len(findings.get('uncited', []) or [])}")
    analyzed = len([w for w in findings.get("works", []) or []
                    if str(w.get("mention_type") or "analyzed").lower() != "passing"])
    if summary.get("works_discussed") != analyzed:
        errors.append(f"summary works_discussed {summary.get('works_discussed')} != "
                      f"findings {analyzed}")
    return errors


def rendered_parity_errors(findings, report_text):
    """P3.4: every A/B finding ID must survive into the rendered review."""
    errors = []
    text = str(report_text or "")
    counts = finding_counts.issue_counts(findings or {})
    for category in ("A", "B"):
        for finding_id in counts.get(category, {}).get("ids", []):
            if finding_id not in text:
                errors.append(f"rendered review missing {category} finding {finding_id}")
    return errors


def link_reconciliation_errors(summary):
    """Check link-count parity between raw archive subsets and references (R172)."""
    errors = []
    links = (summary or {}).get("hyperlinks")
    if not isinstance(links, dict):
        return errors
    for state in ("dead", "blocked", "unreachable"):
        with_archive = links.get(f"{state}_with_archive")
        without_archive = links.get(f"{state}_without_archive")
        if with_archive is None and without_archive is None:
            continue
        primary = links.get(state)
        if not isinstance(with_archive, int) or not isinstance(without_archive, int):
            errors.append(f"hyperlinks.{state}: archive subsets must both be integers")
        elif isinstance(primary, int) and with_archive + without_archive != primary:
            errors.append(
                f"hyperlinks.{state}: {state}_with_archive + {state}_without_archive "
                f"({with_archive + without_archive}) != {primary}")
    refs = (summary or {}).get("references")
    ref_links = refs.get("link_states") if isinstance(refs, dict) else None
    if isinstance(ref_links, dict):
        for key, value in ref_links.items():
            if key == "hl_total" or key.startswith(("dead_", "blocked_", "unreachable_")):
                continue
            if key in links and links.get(key) != value:
                errors.append(f"references.link_states.{key} {value} != hyperlinks.{key} {links.get(key)}")
    return errors


def check_summary(path):
    errs, warns = [], []
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as exc:
        return [f"unparseable: {exc}"], []
    for key in REQUIRED:
        if key not in d:
            errs.append(f"missing {key}")
    links = d.get("hyperlinks")
    if links is not None:
        if not isinstance(links, dict):
            errs.append("hyperlinks: must be an object")
        else:
            counts = {}
            for name in ("absent", "non_linkable", "non_permanent", "record_only",
                         "full_text", "invalid_identifier", "unreachable", "blocked",
                         "dead", "verified"):
                value = links.get(name)
                if value is None:
                    continue
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    errs.append(f"hyperlinks.{name}: must be a non-negative integer")
                else:
                    counts[name] = value
            total = links.get("hl_total")
            if total is not None and (
                    isinstance(total, bool) or not isinstance(total, int) or total < 0):
                errs.append("hyperlinks.hl_total: must be a non-negative integer")
            elif total is not None and counts:
                # "absent" is not an APA requirement: a print work with no DOI
                # needs neither DOI nor URL. Only states that are link defects
                # in themselves force the HL total upward.
                expected = counts.get("non_permanent", 0) + counts.get("wrong_work", 0)
                if total < expected:
                    errs.append(f"hyperlinks.hl_total {total} is below "
                                f"non_permanent+wrong_work {expected}")
            if isinstance(links, dict):
                errs.extend(link_reconciliation_errors(d))
    if d.get("schema_version") not in ("2", "3", "4", "5"):
        warns.append(f"schema_version {d.get('schema_version')!r} is not known")
    wc = d.get("word_counts") or {}
    if all(isinstance(wc.get(k), int) for k in ("total", "text", "references")):
        if wc["total"] != wc["text"] + wc["references"]:
            errs.append(f"word counts do not reconcile: {wc}")
    occ = d.get("occurrences") or {}
    if isinstance(occ.get("total"), int):
        total = sum(occ.get(k, 0) for k in
                    ("supports", "qualified", "contradicts", "not_supported", "not_judged"))
        if total != occ["total"]:
            errs.append(f"occurrence sum {total} != total {occ['total']}")
    refs = d.get("references") or {}
    if isinstance(refs.get("total"), int):
        if refs.get("cited", 0) + refs.get("uncited", 0) != refs["total"]:
            errs.append(f"references cited+uncited != total: {refs}")
    for i, src in enumerate(d.get("sources", []) or []):
        if src.get("identity_outcome") not in ID_OUT:
            errs.append(f"sources[{i}] bad identity_outcome {src.get('identity_outcome')!r}")
        if src.get("search_status") not in SEARCH:
            errs.append(f"sources[{i}] bad search_status {src.get('search_status')!r}")
        if src.get("retrieval") not in RETRIEVAL:
            errs.append(f"sources[{i}] bad retrieval {src.get('retrieval')!r}")
    mis = len({s.get("source_key") for s in d.get("misrepresented_sources", []) or []})
    fab = len(d.get("nonexistent_sources", []) or [])
    flags = d.get("flags", {})
    if flags.get("misrepresentation") and mis < 3:
        warns.append("misrepresentation flag true below threshold")
    if flags.get("fabrication_risk") and fab < 2:
        warns.append("fabrication flag true below threshold")
    if d.get("status") not in {"complete", "partial", "failed"}:
        errs.append(f"bad status {d.get('status')!r}")
    return errs, warns


def check_findings(root, pid):
    path = os.path.join(root, "_work", pid, "findings.json")
    if not os.path.exists(path):
        return [], []
    try:
        f = json.load(open(path, encoding="utf-8"))
    except ValueError as exc:
        return [f"{pid} findings unparseable: {exc}"], []
    if isinstance(f.get("findings"), dict) and "occurrences" not in f:
        f = f["findings"]
    folder = os.path.dirname(path)
    try:
        render_review.validate(f, render_review.load(os.path.join(folder, "inventory.json")),
                               render_review.load(os.path.join(folder, "task.json")))
    except SystemExit as exc:
        return [f"{pid} {exc}"], []
    warns = []
    summary_path = os.path.join(root, pid, "summary.json")
    if os.path.exists(summary_path):
        try:
            summary = json.load(open(summary_path, encoding="utf-8"))
        except ValueError:
            summary = {}
        ledger_path = os.path.join(folder, "uncited-ledger.json")
        if os.path.exists(ledger_path):
            try:
                _, grouped = uncited_adjudicate.load_candidates(
                    os.path.join(folder, "candidates.json"))
                ledger = json.load(open(ledger_path, encoding="utf-8"))
                ledger_errors = uncited_adjudicate.validate_ledger_rows(
                    ledger.get("candidates", []), f)
                if ledger_errors:
                    return [f"{pid} {message}" for message in ledger_errors], []
            except (OSError, ValueError, KeyError) as exc:
                return [f"{pid} uncited ledger unreadable: {exc}"], []
        missing_reason = [o.get("id") for o in f.get("occurrences", []) or []
                          if o.get("judgment") == "Not Judged"
                          and not o.get("not_judged_reason")]
        missing_attempt = [o.get("id") for o in f.get("occurrences", []) or []
                           if o.get("judgment") == "Not Judged"
                           and not o.get("retrieval_attempt")]
        hard_errors = []
        if missing_reason:
            hard_errors.append(f"Not Judged without reason: {', '.join(missing_reason[:6])}")
        if missing_attempt:
            warns.append(f"Not Judged without retrieval_attempt: {', '.join(missing_attempt[:6])}")
        legacy = [f"{o.get('id')}:{o.get('not_judged_reason')}"
                  for o in f.get("occurrences", []) or []
                  if o.get("judgment") == "Not Judged"
                  and o.get("not_judged_reason")
                  and not not_judged.is_canonical(o["not_judged_reason"])]
        if legacy:
            warns.append("legacy Not Judged reason(s): " + ", ".join(legacy[:6]))
        counts = finding_counts.render_counts(f)
        report_path = os.path.join(folder, "review.md")
        if os.path.exists(report_path):
            try:
                report_text = open(report_path, encoding="utf-8").read()
            except OSError:
                report_text = ""
            rendered_errors = rendered_parity_errors(f, report_text)
            if rendered_errors:
                hard_errors.extend(rendered_errors)
        if summary:
            errors = artifact_parity_errors(f, summary)
            if summary.get("category_a_findings") != counts["A"]:
                errors.append(f"summary A {summary.get('category_a_findings')} != findings A "
                              f"{counts['A']}")
            found_b = (summary.get("category_b") or {}).get("citation_findings")
            if found_b != counts["B"]:
                errors.append(f"summary B {found_b} != findings B {counts['B']}")
            if errors:
                return errors, warns
        if hard_errors:
            return hard_errors, warns
    return [], warns


def check_formatting(root, pid):
    """Formatting candidates must be visible and disposed."""
    block = formatting.read_block(root, pid)
    if not block:
        return [f"formatting.json missing for {pid}"]
    candidates = block.get("candidates") or []
    if not candidates:
        return []
    findings_path = os.path.join(root, "_work", pid, "findings.json")
    findings = {}
    if os.path.exists(findings_path):
        try:
            findings = json.load(open(findings_path, encoding="utf-8"))
        except ValueError:
            findings = {}
    disposed = findings.get("formatting_dispositions") or {}
    missing = [c.get("id") for c in candidates if c.get("id") not in disposed]
    warns = [f"{len(missing)} formatting candidate(s) lack a disposition"] if missing else []
    if block.get("body_checked") is False:
        analysed = [item for item in (findings.get("works") or [])
                    if item.get("mention_type") != "passing"]
        if analysed:
            warns.append("formatting audit ran before worker findings; body-title "
                         "check was skipped and must be rerun")
    lines = [re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(line).casefold())).strip()
             for line in (findings.get("summary") or {}).get("category_a") or []]
    duplicates = sorted({line for line in lines if line and lines.count(line) > 1})
    if duplicates:
        warns.append(f"duplicate normalized Category A summary line(s): {len(duplicates)}")
    seen_records = set()
    for rec in findings.get("formatting") or []:
        if not isinstance(rec, dict):
            continue
        key = (rec.get("kind"), re.sub(r"\s+", " ",
               re.sub(r"[^a-z0-9]+", " ", str(rec.get("text") or "").casefold())).strip(),
               rec.get("paragraph_id"), rec.get("span") or rec.get("locator") or "")
        if key in seen_records:
            warns.append("duplicate formatting record for the same title/locator")
            break
        seen_records.add(key)
    return warns
def check_reference_correspondence(root, pid, summary):
    """R152: audit parity for uncited references and missing-reference citations."""
    errors = []
    path = os.path.join(root, "_work", pid, "reference-correspondence.json")
    try:
        with open(path, encoding="utf-8") as handle:
            audit = json.load(handle)
    except (OSError, ValueError):
        return errors
    counts = audit.get("counts") or {}
    summary_fields = {}
    for source in (summary.get("reference_correspondence") or {},
                   summary.get("category_b") or {}):
        if isinstance(source, dict):
            values = source.get("counts") if isinstance(source.get("counts"), dict) else source
            for key in ("uncited_references", "citations_without_references",
                        "reference_findings"):
                if key in values and key not in summary_fields:
                    summary_fields[key] = values[key]
    for key in ("uncited_references", "citations_without_references", "reference_findings"):
        audit_value = int(counts.get(key) or 0)
        if key in summary_fields and summary_fields[key] != audit_value:
            errors.append(f"reference correspondence {key} summary {summary_fields[key]} "
                          f"!= audit {audit_value}")
        if audit_value and not summary_fields.get(key):
            errors.append(f"reference correspondence has {audit_value} {key} but summary reports none")
    findings_path = os.path.join(root, "_work", pid, "findings.json")
    try:
        with open(findings_path, encoding="utf-8") as handle:
            findings = json.load(handle)
    except (OSError, ValueError):
        findings = {}
    cited = set()
    for occ in findings.get("occurrences", []) or []:
        cited.update(occ.get("cited_r_ids") or [])
        for src in occ.get("sources") or []:
            if isinstance(src, dict) and src.get("r_id"):
                cited.add(src["r_id"])
    uncited_ids = {rid for entry in audit.get("uncited_references", []) or []
                   for rid in (entry.get("r_ids") or [])}
    overlap = sorted(cited & uncited_ids)
    if overlap:
        errors.append(f"reference(s) reported both cited and uncited: {', '.join(overlap)}")
    return errors


def check_nonexistence(root, pid, summary, registry):
    """Every claimed nonexistent source needs a registry block and a findings entry."""
    errors = []
    works = (registry or {}).get("works") or {}
    findings = {}
    findings_path = os.path.join(root, "_work", pid, "findings.json")
    if os.path.exists(findings_path):
        try:
            findings = json.load(open(findings_path, encoding="utf-8"))
        except ValueError:
            findings = {}
    recorded = {item.get("source_key") for item in findings.get("nonexistent", []) or []}
    for item in summary.get("nonexistent_sources", []) or []:
        key = item.get("source_key") or item.get("source", "")
        block = (works.get(key) or {}).get("nonexistence") or {}
        if not block:
            errors.append(f"nonexistent source {key!r} has no registry nonexistence block")
            continue
        state = block.get("state")
        if state not in ("confirmed_absent", "not_found_after_search"):
            errors.append(f"nonexistent source {key!r} has state {state!r}")
        if not block.get("routes"):
            errors.append(f"nonexistent source {key!r} has no route evidence")
        if findings and key not in recorded:
            errors.append(f"nonexistent source {key!r} is absent from findings.nonexistent")
    return errors


def native_route_warnings(root, registry):
    """Flag unresolved likely other-language works with no completed native search."""
    works = (registry or {}).get("works") or {}
    try:
        routes = json.load(open(os.path.join(root, "_work", "native-script-routes.json"),
                                encoding="utf-8"))
    except (OSError, ValueError):
        routes = {}
    warnings = []
    for key, record in works.items():
        if not isinstance(record, dict):
            continue
        if record.get("supplied_file") or record.get("selected_representation"):
            continue
        if record.get("identity_status") not in (None, "", "unresolved"):
            continue
        identity = record.get("identity") or {}
        if not reference_language.other_language_signals(identity):
            continue
        route = (routes.get(key) if isinstance(routes, dict) else None) \
            or record.get("native_script_route") or {}
        state = reference_language.native_route_state(
            {**record, "native_script_route": route})
        if state != "completed":
            warnings.append(f"{key}: unresolved other-language work has native route {state}")
    return warnings


def check_claim_verification(root, pid, findings, summary):
    """Validate the separate uncited-claim verification block and its coverage."""
    errors, warnings = [], []
    findings = findings if isinstance(findings, dict) else {}
    summary = summary if isinstance(summary, dict) else {}
    eligible = uncited_verification.eligible_claims(findings)
    block = findings.get("uncited_claim_verification")
    summary_block = summary.get("uncited_claim_verification")
    if not isinstance(block, dict):
        if eligible:
            warnings.append(
                f"uncited claim verification not run for {len(eligible)} eligible claim(s); "
                "run claim_factcheck.py emit")
        return errors, warnings
    errors += [f"uncited claim verification: {error}" for error in
               uncited_verification.validate_block(
                   block, [claim["claim_id"] for claim in eligible])]
    if not isinstance(summary_block, dict):
        warnings.append("summary lacks uncited_claim_verification block")
    else:
        expected = uncited_verification.summary_block(block)
        if summary_block.get("counts") != expected.get("counts"):
            errors.append("uncited claim verification summary counts do not match findings")
        if ([item.get("id") for item in summary_block.get("findings") or []]
                != [item.get("id") for item in expected.get("findings") or []]):
            errors.append("uncited claim verification summary V findings do not match findings")
    return errors, warnings


def report_total_errors(root, summaries):
    """Compare the batch report's Total row with the current summaries."""
    path = os.path.join(root, "batch_report.md")
    if not os.path.exists(path) or not summaries:
        return []
    total_line = next((line for line in open(path, encoding="utf-8")
                       if line.startswith("| **Total** |")
                       and len([cell for cell in line.strip().strip("|").split("|")]) >= 10), "")
    if not total_line:
        return []
    cells = [cell.strip() for cell in total_line.strip().strip("|").split("|")]
    try:
        reported = {"total": int(cells[1]), "supports": int(cells[2]),
                    "qualified": int(cells[3]), "contradicts": int(cells[4]),
                    "not_supported": int(cells[5]), "not_judged": int(cells[6]),
                    "a": int(cells[7]), "b": int(cells[8])}
    except (IndexError, ValueError):
        return ["batch_report Total row is not parseable"]
    actual = {key: 0 for key in reported}
    for summary in summaries:
        occ = summary.get("occurrences") or {}
        actual["total"] += int(occ.get("total", 0) or 0)
        for key in ("supports", "qualified", "contradicts", "not_supported", "not_judged"):
            actual[key] += int(occ.get(key, 0) or 0)
        actual["a"] += int(summary.get("category_a_findings", 0) or 0)
        category_b = summary.get("category_b") or {}
        actual["b"] += int(category_b.get("citation_findings", 0) or 0)
        actual["b"] += int(category_b.get("uncited_passages", 0) or 0)
    return [f"batch_report Total {key}={reported[key]} != summaries {actual[key]}"
            for key in reported if reported[key] != actual[key]]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    root = os.path.abspath(args.batch)
    raw = paper_index.summary_paths(root)
    files = sorted({os.path.realpath(path) for path in raw})
    if not files:
        print("no paper-*/summary.json found")
        return 2
    errors, warnings = [], []
    registry = {}
    registry_path = os.path.join(root, "source_registry.json")
    if os.path.exists(registry_path):
        try:
            registry = json.load(open(registry_path, encoding="utf-8"))
        except ValueError:
            registry = {}
    for path in files:
        pid = os.path.basename(os.path.dirname(path))
        errs, warns = check_summary(path)
        ferrs, fwarns = check_findings(root, pid)
        try:
            summary = json.load(open(path, encoding="utf-8"))
        except ValueError:
            summary = {}
        nerrs = check_nonexistence(root, pid, summary, registry) if summary else []
        findings = {}
        findings_path = os.path.join(root, "_work", pid, "findings.json")
        if os.path.exists(findings_path):
            try:
                findings = json.load(open(findings_path, encoding="utf-8"))
            except ValueError:
                findings = {}
        verrs, vwarns = check_claim_verification(root, pid, findings, summary)
        rerrs = check_reference_correspondence(root, pid, summary) if summary else []
        nerrs += rerrs + verrs
        format_warns = check_formatting(root, pid) if summary else []
        errors += [f"{pid}: {e}" for e in errs + ferrs + nerrs]
        warnings += [f"{pid}: {w}" for w in warns + fwarns + format_warns + vwarns]
    warnings += native_route_warnings(root, registry)
    summaries = []
    for path in files:
        try:
            summaries.append(json.load(open(path, encoding="utf-8")))
        except ValueError:
            pass
    errors += report_total_errors(root, summaries)
    print(json.dumps({"papers": len(files), "errors": errors, "warnings": warnings,
                      "ok": not errors}, ensure_ascii=False, indent=1))
    return 0 if not errors or not args.strict else 1


if __name__ == "__main__":
    sys.exit(main())
