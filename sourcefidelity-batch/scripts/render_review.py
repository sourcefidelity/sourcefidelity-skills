#!/usr/bin/env python3
"""Render review.md, ledger.md and summary.json from a worker's findings.json.

    python3 -I render_review.py --batch ROOT --paper CASE-002 --findings FILE
        [--inventory FILE]

The worker supplies judgments and evidence; this script supplies the structure,
counts, cross-references and schema. It refuses to render a Supports or
Contradicts judgment without an evidence quote and locator, and a reference
without its verbatim submitted entry.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
REVIEW_SCRIPTS = os.path.join(SKILLS, "sourcefidelity-review", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, REVIEW_SCRIPTS)
sys.path.insert(0, os.path.join(SKILLS, "sourcefidelity-shared"))
from sourcefidelity_core import reading_gate as reading_gate_core  # noqa: E402
from sourcefidelity_core import judgment_guard  # noqa: E402
from sourcefidelity_core import summary_builder  # noqa: E402
from sourcefidelity_core import prior_claims  # noqa: E402
from sourcefidelity_core import fabrication  # noqa: E402
from sourcefidelity_core import reference_correspondence  # noqa: E402
from sourcefidelity_core import uncited_claims  # noqa: E402
from sourcefidelity_core import chronology  # noqa: E402
from sourcefidelity_core import findings_schema  # noqa: E402
from sourcefidelity_core import evaluative  # noqa: E402
from sourcefidelity_core import uncited_verification as verification_core  # noqa: E402

import document_profile  # noqa: E402
import file_digest  # noqa: E402
import finding_counts  # noqa: E402
import batch_paths  # noqa: E402
import review_metrics  # noqa: E402
import link_states  # noqa: E402
import normalize_retrieval_attempt as retrieval_attempt  # noqa: E402


# Windows pipes stdout through the ANSI code page, which cannot encode CJK
# paths, names or quoted passages; emit UTF-8 so a redirected run cannot fail.
def _utf8_streams():
    """Reconfigure stdout/stderr to UTF-8 where the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_streams()



def load(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def fail(msg):
    raise SystemExit(f"findings invalid: {msg}")


def persist_findings(work, findings):
    """Write the canonical normalized findings state atomically."""
    path = os.path.join(work, "findings.json")
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(findings, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    os.replace(temporary, path)
    return path


def validate(findings, inventory=None, task=None):
    """Reject findings that are internally inconsistent or silently empty."""
    occurrences = findings.get("occurrences", [])
    references = findings.get("references", [])
    works = findings.get("works", [])
    uncited = findings.get("uncited", [])
    ids = [item.get("id") for item in occurrences + references + works + uncited]
    for item_id in ids:
        if not re.match(r"^(C|R|W|U)\d+$", item_id or ""):
            fail(f"bad or missing ID: {item_id!r}")
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        fail(f"duplicate IDs: {duplicates}")
    for message in finding_counts.reconcile(findings):
        fail(message)
    for message in findings_schema.validate_nested(findings):
        fail(message)
    for message in findings_schema.validate_category_metadata(findings):
        fail(message)
    for message in evaluative.validate_audit(findings):
        fail(message)
    if any(item.get("claim_coverage") for item in
           (occurrences + uncited) if isinstance(item, dict)):
        for message in uncited_claims.validate_coverage(findings):
            fail(message)
    for message in judgment_guard.errors(findings):
        fail(message)
    refs_by_id = {ref["id"]: ref for ref in references}
    inventory_occurrences = {occ["id"]: occ for occ in (inventory or {}).get("occurrences", [])}
    task = task or {}
    task_citations = {cite["id"]: cite for cite in task.get("candidates", {}).get("citations", [])}
    def normalise(value):
        return " ".join(str(value or "").split())
    task_refs = {ref["id"]: normalise(ref["verbatim"])
                 for ref in task.get("candidates", {}).get("references", [])}
    dispositions = (inventory or {}).get("dispositions", {})
    task_windows = {window["window_id"]: (candidate_id, window)
                    for candidate_id, windows in task.get("windows", {}).items()
                    for window in windows if window.get("window_id")}
    for occ in occurrences:
        oid = occ["id"]
        original = inventory_occurrences.get(oid, {})
        cited = set(occ.get("cited_r_ids") or [])
        if "cited_r_ids" in original:
            expected = set(original["cited_r_ids"] or [])
            if "cited_r_ids" in occ and cited != expected:
                fail(f"{oid}: cited references differ from the validated inventory")
            cited = expected
        for rid in cited:
            if rid not in refs_by_id:
                fail(f"{oid}: cited reference {rid} not in the findings")
        for src in occ.get("sources", []):
            rid = src.get("r_id")
            ref = refs_by_id.get(rid)
            if ref is None:
                fail(f"{oid}: contribution reference {rid!r} not in the findings")
            if ("cited_r_ids" in occ or "cited_r_ids" in original) and rid not in cited:
                fail(f"{oid}: contribution reference {rid} is not cited here")
            if ref.get("source_key") and src.get("source_key") != ref["source_key"]:
                fail(f"{oid}: contribution source key differs from {rid}")
            if src.get("window_id") and not str(src["window_id"]).startswith("reserve:"):
                candidate_id, window = task_windows.get(src["window_id"], ("", {}))
                candidate = task_citations.get(candidate_id, {})
                marker = original.get("marker") or occ.get("marker")
                paragraph = original.get("paragraph_id") or occ.get("paragraph_id")
                disposition = dispositions.get(candidate_id, "confirmed")
                if disposition.startswith(("confirmed_as:", "merged_into:")):
                    occurrence_matches = disposition.split(":", 1)[1] == oid
                else:
                    occurrence_matches = disposition == "confirmed"
                if (not window or not occurrence_matches
                        or task_refs.get(window["r_id"]) != normalise(ref.get("verbatim"))
                        or window["source_key"] != src.get("source_key")
                        or candidate.get("marker") != marker
                        or candidate.get("paragraph_id") != paragraph):
                    fail(f"{oid}: window {src['window_id']} does not match this occurrence and source")
                evidence = " ".join((src.get("evidence") or "").split())
                if not evidence or evidence not in " ".join(window["text"].split()):
                    fail(f"{oid}: evidence is not in window {src['window_id']}")
    if not ids:
        # A genuinely empty inventory is allowed, but only when stated.
        if findings.get("inventory_empty") is not True or "status" not in findings:
            fail("empty findings need inventory_empty: true and an explicit status")
    for occ in findings.get("occurrences", []):
        if occ.get("judgment") in ("Supports", "Contradicts"):
            if not occ.get("sources"):
                fail(f"{occ.get('id')}: {occ['judgment']} without a source contribution")
            for src in occ["sources"]:
                if not src.get("evidence") or not src.get("locator"):
                    fail(f"{occ.get('id')}: {occ['judgment']} without evidence/locator")
    for ref in findings.get("references", []):
        if not ref.get("verbatim"):
            fail(f"{ref.get('id')}: missing verbatim reference entry")
    source_errors = _source_use_errors(findings)
    if source_errors:
        fail(source_errors[0])


def _source_use_errors(findings):
    """Durable source-use invariants that a schema check cannot infer."""
    errors = []
    refs = findings.get("references", []) or []
    by_id = {ref.get("id"): ref for ref in refs}
    by_key = {}
    for ref in refs:
        key = ref.get("source_key") or ref.get("id")
        marker = ((ref.get("identifiers") or {}).get("url")
                  or ref.get("verbatim") or "").strip()
        by_key.setdefault(key, []).append((ref, marker))
    for key, items in by_key.items():
        markers = {marker for _ref, marker in items if marker}
        if len(items) > 1 and len(markers) > 1:
            errors.append(f"source key {key!r} is shared by different references")
    covered_keys, covered_rids = set(), set()
    for record in ((findings.get("misrepresented") or [])
                   + (findings.get("nonexistent") or [])
                   + (findings.get("unverifiable") or [])):
        if not isinstance(record, dict):
            continue
        if record.get("source_key"):
            covered_keys.add(record["source_key"])
        if record.get("r_id"):
            covered_rids.add(record["r_id"])
    for occ in findings.get("occurrences", []) or []:
        if occ.get("judgment") not in ("Not Supported", "Contradicts"):
            continue
        if str(occ.get("source_level_exemption") or "").strip():
            continue
        cited = set(occ.get("cited_r_ids") or [])
        cited |= {src.get("r_id") for src in (occ.get("sources") or []) if src.get("r_id")}
        if not cited:
            continue
        keys = {by_id[rid].get("source_key") or rid for rid in cited if rid in by_id}
        if not (keys & covered_keys or cited & covered_rids):
            errors.append(
                f"{occ.get('id')}: {occ.get('judgment')} without a source-level record "
                "or source_level_exemption")
    return errors


def reconcile(findings, inventory):
    """Every validated inventory ID appears in the findings, and nothing else."""
    for key in ("occurrences", "references", "works", "uncited"):
        expected = [item.get("id") for item in inventory.get(key, []) or []]
        got = [item.get("id") for item in findings.get(key, []) or []]
        missing = [item_id for item_id in expected if item_id not in got]
        extra = [item_id for item_id in got if item_id not in expected]
        if missing:
            fail(f"{key}: {len(missing)} validated ID(s) missing from findings: "
                 f"{missing[:5]}")
        if extra:
            fail(f"{key}: findings IDs not in the validated inventory: {extra[:5]}")


def hyperlink_breakdown(findings):
    """(total, reason phrases) for the works counted as missing a link."""
    items = findings.get("summary", {}).get("hyperlinks_missing", []) or []
    buckets = {"no link": 0, "broken": 0, "wrong work": 0, "preview only": 0,
               "not accessible": 0}
    for item in items:
        if isinstance(item, dict):
            reason = str(item.get("reason", ""))
        else:
            reason = str(item).rsplit(":", 1)[-1]
        reason = reason.strip().lower()
        if not reason or "no link" in reason:
            buckets["no link"] += 1
        elif "broken" in reason or "dead" in reason:
            buckets["broken"] += 1
        elif "wrong" in reason:
            buckets["wrong work"] += 1
        elif "preview" in reason:
            buckets["preview only"] += 1
        else:
            buckets["not accessible"] += 1
    parts = [f"{name} {value}" for name, value in buckets.items() if value]
    return len(items), parts


def counts(findings):
    occ = findings.get("occurrences", [])
    key = finding_counts.JUDGMENT_KEYS
    out = {v: 0 for v in key.values()}
    for item in occ:
        if item.get("judgment") not in key:
            fail(f"{item.get('id')}: invalid judgment {item.get('judgment')!r}")
        out[key[item["judgment"]]] += 1
    out["total"] = len(occ)
    return out


def link_line(findings):
    missing = findings.get("summary", {}).get("hyperlinks_missing", []) or []
    if not missing:
        return ""
    detail = "; ".join(
        (m if isinstance(m, str) else f"{m.get('work')}: {m.get('reason')}")
        for m in missing)
    return f"The paper was missing {len(missing)} permanent and working hyperlink(s) to accessible texts ({detail})."


def as_records(items, kind):
    """Accept the documented dict records and, defensively, plain strings."""
    out = []
    for item in items or []:
        if isinstance(item, dict):
            record = dict(item)
            if kind == "misrepresented":
                record.setdefault("source", record.get("source_key")
                                  or record.get("claim") or record.get("reason")
                                  or "")
                record.setdefault("claim", record.get("reason", ""))
                record.setdefault("evidence", record.get("reason", ""))
                record.setdefault("r_id", "")
                record.setdefault("review_section", "")
            elif kind == "unverifiable":
                record.setdefault("source", record.get("source_key", ""))
                record.setdefault("search", record.get("reason", ""))
            else:
                record.setdefault("source", record.get("source_key", ""))
                record.setdefault("evidence", record.get("reason", ""))
            out.append(record)
            continue
        text = str(item)
        match = re.match(r"([A-Za-z0-9._-]+)\s*(?:\((R\d+)\))?\s*:", text)
        key = match.group(1) if match else ""
        rid = match.group(2) if match else ""
        head, separator, tail = text.partition(": ")
        if kind == "misrepresented":
            out.append({"source": text, "source_key": key, "r_id": rid,
                        "claim": text, "evidence": text, "review_section": ""})
        elif kind == "unverifiable":
            out.append({"source": head if separator else text, "source_key": key,
                        "search": tail})
        else:
            out.append({"source": head if separator else text, "source_key": key,
                        "evidence": tail})
    return out



def _flat_text(item):
    """One review line from a findings item, which a worker may write as a dict."""
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for key in ("text", "statement", "note", "reason", "summary"):
            if item.get(key):
                return str(item[key])
        return json.dumps(item, ensure_ascii=False, sort_keys=True)
    return str(item)


def hyperlink_scope_lines(summary):
    """Scope lines from classified link states, when the findings carry them.

    Falls back to the legacy single count when the block is absent, so old
    findings render exactly as before.
    """
    links = (summary or {}).get("hyperlinks") or {}
    counts = {key: int(links.get(key) or 0) for key in link_states.STATES}
    archive = {
        state: int(links.get(f"{state}_with_archive") or 0)
        for state in ("dead", "blocked", "unreachable")
    }
    if not any(counts.values()) and not links.get("hl_total"):
        return []
    hl = links.get("hl_total")
    if hl is None:
        # HL is an APA-requirement judgment supplied by the findings. Do not
        # infer it from link states: a print work with no DOI needs no URL.
        hl = 0
    parts = [f"{counts['absent']} absent",
             f"{counts['non_linkable']} excluded as non-linkable",
             f"{counts['non_permanent']} not permanent",
             f"{counts['record_only']} record-only",
             *([f"{counts.get('invalid_identifier', 0)} invalid identifier"] if counts.get('invalid_identifier') else []),
             f"{counts['full_text']} full-text URL",
             f"{counts['unchecked']} unresolved by fetch",
             f"{counts['wrong_work']} wrong work",
             (f"fetch failures (unreachable {counts['unreachable']}; "
              f"blocked {counts['blocked']}; dead {counts['dead']})"),
             ]
    archived = [f"{state} archived {value}" for state, value in archive.items() if value]
    if archived:
        parts[-1] += "; " + ", ".join(archived)
    parts.append(f"{counts['verified']} verified")
    return ["Hyperlinks: " + "; ".join(parts) + f". HL total: {hl} (HL = distinct works missing a required DOI or URL under APA 7, or supplying a non-permanent or wrong-work one; counted once per work)."]


def _vcell(value, limit=180):
    return str(value or "").replace("|", "/").replace("\n", " ")[:limit]


def _verification_evidence(evidence):
    parts = []
    for item in evidence or []:
        source = item.get("publisher") or item.get("title") or "source"
        parts.append(
            f"“{_vcell(item.get('quote'), 220)}” — {_vcell(source, 100)}, "
            f"{_vcell(item.get('url'), 160)} (accessed {_vcell(item.get('accessed_at'), 30)})")
    return " | ".join(parts)


def verification_review_lines(block):
    """Render the separate factual-accuracy section for review.md."""
    counts = block.get("counts") or {}
    lines = ["## 4c. Uncited claim verification", "",
             "This is a separate factual-accuracy check of eligible uncited claims. "
             "It does not change Category A/B findings or source-use judgments, and "
             "a factual-accuracy finding is not evidence of misconduct.", "",
             f"Eligible claims: {counts.get('eligible', 0)}; checked: "
             f"{counts.get('checked', 0)}. Verdicts: supported {counts.get('supported', 0)}; "
             f"qualified {counts.get('qualified', 0)}; contradicted "
             f"{counts.get('contradicted', 0)}; not established "
             f"{counts.get('not_established', 0)}; not assessed "
             f"{counts.get('not_assessed', 0)}."]
    if block.get("opt_out"):
        lines += ["", "Coordinator opt-out recorded; no claims were verified."]
        lines.append("")
        return lines
    findings = block.get("findings") or []
    if findings:
        lines += ["", "### Factual-accuracy findings", "",
                  "| V | Claim | Locator | Evidence |",
                  "| --- | --- | --- | --- |"]
        for finding in findings:
            lines.append(
                f"| {_vcell(finding.get('id'), 10)} | {_vcell(finding.get('claim_id'), 20)} — "
                f"{_vcell(finding.get('text'), 220)} | "
                f"{_vcell(finding.get('reason'), 160)} | "
                f"{_verification_evidence(finding.get('evidence') or [])} |")
        lines += ["", "A factual-accuracy finding records a contradiction by independent "
                      "evidence; it does not imply intent or misconduct.", ""]
    claims = block.get("claims") or []
    qualified = [claim for claim in claims if claim.get("status") == "qualified"]
    if qualified:
        lines += ["### Qualified or limited evidence", ""]
        for claim in qualified:
            lines.append(
                f"- **{claim.get('claim_id')}** — {_vcell(claim.get('text'), 240)} — "
                f"{_vcell(claim.get('reason'), 180)} Evidence: "
                f"{_verification_evidence(claim.get('evidence') or [])}")
        lines.append("")
    not_established = [claim for claim in claims
                       if claim.get("status") == "not_established"]
    if not_established:
        lines += ["### Not established by the search", ""]
        lines.append(", ".join(
            f"{claim.get('claim_id')} ({_vcell(claim.get('reason'), 80)})"
            if claim.get("reason") else str(claim.get("claim_id"))
            for claim in not_established))
        lines.append("")
    not_assessed = [claim for claim in claims
                    if claim.get("status") == "not_assessed"]
    if not_assessed:
        lines += ["### Not assessed", ""]
        for claim in not_assessed:
            lines.append(f"- {claim.get('claim_id')}: "
                         f"{claim.get('skip_reason') or 'not_assessed'}"
                         + (f" — {_vcell(claim.get('reason'), 160)}"
                            if claim.get("reason") else ""))
        lines.append("")
    return lines


def verification_ledger_lines(block):
    counts = block.get("counts") or {}
    lines = ["", "## 4c. Uncited claim verification", "",
             f"Eligible claims: {counts.get('eligible', 0)}; contradicted: "
             f"{counts.get('contradicted', 0)}; opt-out: "
             f"{'yes' if block.get('opt_out') else 'no'}."]
    findings = block.get("findings") or []
    if findings:
        lines += ["", "| V | Claim | Claim text | Evidence |",
                  "| --- | --- | --- | --- |"]
        for finding in findings:
            lines.append(
                f"| {_vcell(finding.get('id'), 10)} | "
                f"{_vcell(finding.get('claim_id'), 20)} | "
                f"{_vcell(finding.get('text'), 240)} | "
                f"{_verification_evidence(finding.get('evidence') or [])} |")
    else:
        lines.append("No factual-accuracy findings.")
    return lines


def render_summary(*args, **kwargs):
    """The rendered summary plus the classified link block when findings carry it."""
    data = _render_summary(*args, **kwargs)
    findings = kwargs.get("findings")
    if findings is None and len(args) > 1:
        findings = args[1]
    links = ((findings or {}).get("summary") or {}).get("hyperlinks")
    if links:
        data["hyperlinks"] = links
    return data


def render_md(paper, findings, occ_counts, registry, metrics=None):
    """The review document: scope block, summary, entries, bibliography, uncited."""
    findings = findings_schema.normalize_findings(findings)
    annotated, _prior_ledger, prior_counts = prior_claims.annotate_findings(findings)
    lines = [f"# Source-use review — {paper['paper_id']}", ""]
    lines.append(f"**Paper:** {findings.get('title', '')} (`{os.path.basename(paper['path'])}`)  ")
    lines.append(f"**Paper ID:** {paper['paper_id']}  ")
    lines.append(f"**Review date:** {findings.get('date', '')}  ")
    lines.append(f"**Status:** {findings.get('status', 'complete')}  ")
    lines.append("")
    wc = findings.get("word_counts") or paper["word_counts"]
    summary = findings.get("summary", {})
    lines.append("## Review scope and counts")
    lines.append("")
    lines.append(f"Word counts: total {wc.get('total', 0)}; text {wc.get('text', 0)}; "
                 f"references {wc.get('references', 0)}.")
    if wc.get("counts_available") not in (None, True, "unknown"):
        lines.append("Counts unavailable; see the extraction export.")
    elif wc.get("counts_available") == "unknown":
        lines.append("Counts come from the pypdf fallback and may be partial.")
    lines.append(finding_counts.occurrence_line(occ_counts))
    active_works = len([w for w in findings.get("works", [])
                        if w.get("mention_type", "analyzed") != "passing"])
    lines.append(f"References: {len(findings.get('references', []))} entries. "
                 f"Works discussed: {active_works}.")
    lines.append(f"Uncited substantive passages: {prior_counts['primary_uncited']}.")
    if findings.get("abstract_attention"):
        lines.append(f"Abstract-only topical attention: {len(findings['abstract_attention'])}.")
    link_scope = hyperlink_scope_lines(summary)
    if link_scope:
        lines.extend(link_scope)
    else:
        missing, reasons = hyperlink_breakdown(findings)
        detail = f" ({'; '.join(reasons)})" if reasons else ""
        lines.append(f"Hyperlinks missing: {missing}{detail}.")
    lines.append(review_metrics.scope_line(metrics)
                 or "Review time: not recorded; tokens: not recorded.")
    lines.append("")
    lines.append("## Summary of academic-integrity findings")
    lines.append("")
    summary = findings.get("summary", {})
    groups = summary.get("groups") or []
    if groups:
        block = summary_builder.render(groups)
        if block:
            lines.extend(block.splitlines())
            lines.append("")
    else:
        if summary.get("category_a"):
            lines.append("Category A academic integrity violation: " + "; ".join(summary["category_a"]) + ".")
        if summary.get("category_b"):
            lines.append("Category B academic integrity violation: " + "; ".join(summary["category_b"]) + ".")
    correspondence = findings.get("reference_correspondence") or {}
    corr_line = reference_correspondence.summary_line(correspondence)
    if corr_line:
        lines.append(corr_line)
    nonexistent = findings.get("nonexistent", []) or []
    if nonexistent:
        refs_nonexistent = ", ".join(
            f"{item.get('r_id') or item.get('source_key', '')} "
            f"({item.get('state', '')}, {item.get('confidence', '')})"
            for item in nonexistent)
        lines.append(f"Nonexistent sources as cited: {refs_nonexistent}.")
    derived_counts = finding_counts.render_counts(findings)
    lines.append(
        f"Counts: Category A {derived_counts['A']}; "
        f"Category B {derived_counts['B']}; "
        f"uncited substantive passages {prior_counts['primary_uncited']}.")
    lines.append("")

    refs = findings.get("references", [])
    nonexistent_by_rid = {item.get("r_id"): item for item in findings.get("nonexistent", [])
                          if item.get("r_id")}

    lines.append("## 2. Numbered citation entries, in paper order")
    lines.append("")
    for occ in findings.get("occurrences", []):
        lines.append(f"### {occ['id']} — {occ.get('locator', '')} — {occ.get('marker', '')}")
        lines.append("")
        lines.append(f"**Statement:** \"{occ.get('statement', '')}\"")
        lines.append("")
        lines.append(f"**Overall judgment: {occ['judgment']}.**")
        lines.append("")
        for src in occ.get("sources", []):
            source = src.get("source_key", "source")
            if src.get("r_id"):
                source = f"{src['r_id']} ({source})"
            line = (f"- **{source} — {src.get('contribution', '')}.** "
                    f"{src.get('evidence', '')} Locator: {src.get('locator', '')}.")
            if src.get("gloss"):
                line += f" Gloss (reviewer): {src['gloss']}"
            lines.append(line)
        if occ.get("no_evidence"):
            lines.append("**No supporting evidence found for:** "
                         + "; ".join(_flat_text(item) for item in occ["no_evidence"]) + ".")
        for label in ("academic_practice", "apa"):
            for note in occ.get(label, []) or []:
                lines.append(f"**{label.replace('_', ' ').title()}:** {note}")
        if occ.get("note"):
            lines.append(f"**Note:** {occ['note']}")
        lines.append("")

    attention = findings.get("abstract_attention") or []
    if attention:
        lines.append("## 2b. Abstract-only topical attention")
        lines.append("")
        lines.append("These are report-only scope signals. The abstract is never evidence and "
                     "does not change any claim judgment.")
        lines.append("")
        for mark in attention:
            claim = mark.get("claim_span", "")
            abstract = mark.get("abstract_span", "")
            lines.append(
                f"- **{mark.get('occurrence_id', '')} / {mark.get('claim_id', '')} — "
                f"Abstract-only – Possible Topical Mismatch** "
                f"({mark.get('category', '')}). Claim: \"{claim}\"; abstract: \"{abstract}\". "
                f"{mark.get('rationale', '')}")
        lines.append("")

    lines.append("## 3. Bibliography review, in submitted order")
    lines.append("")
    for ref in refs:
        lines.append(f"### {ref['id']} — {ref.get('short', ref.get('verbatim', '')[:60])}")
        lines.append("")
        lines.append(f"**Submitted entry:** {ref['verbatim']}")
        lines.append("")
        if ref.get("resolution"):
            lines.append(f"**Resolved identity:** {ref['resolution']}")
            lines.append("")
        if ref.get("link_status"):
            lines.append(f"**Link status:** {ref['link_status']}")
            lines.append("")
        if ref.get("access_notes"):
            lines.append(f"**Access:** {ref['access_notes']}")
            lines.append("")
        finding = ref.get("note") or ""
        if ref["id"] in nonexistent_by_rid:
            item = nonexistent_by_rid[ref["id"]]
            finding = (f"Nonexistent as cited ({item.get('state', 'confirmed_absent')}, "
                       f"{item.get('confidence', 'confirmed')}). {item.get('evidence', '')}")
        if finding:
            lines.append(f"**Finding:** {finding}")
            lines.append("")
    if nonexistent_by_rid:
        lines.append("### Sources not found")
        lines.append("")
        for item in findings.get("nonexistent", []):
            if not item.get("r_id"):
                continue
            lines.append(f"- **{item['r_id']} — {item.get('source', '')}**. "
                         f"State: `{item.get('state', '')}`; confidence: "
                         f"`{item.get('confidence', '')}`. {item.get('evidence', '')}")
        lines.append("")
    def _work_row(item):
        """A works entry, tolerating a bare string a worker may have written."""
        if isinstance(item, dict):
            return item
        return {"id": "", "work": str(item), "mention_type": "analyzed"}

    work_rows = [_work_row(item) for item in findings.get("works", [])]
    analyzed_works = [work for work in work_rows
                      if work.get("mention_type", "analyzed") != "passing"]
    passing_works = findings.get("passing_mentions")
    if passing_works is None:
        passing_works = [work for work in work_rows
                         if work.get("mention_type") == "passing"]
    else:
        passing_works = [_work_row(item) for item in passing_works]
    if analyzed_works:
        lines.append("### Works discussed without a reference entry")
        lines.append("")
        for work in analyzed_works:
            lines.append(f"- **{work['id']} — {work.get('work', '')}** ({work.get('locator', '')}). "
                         f"{work.get('discussion', '')} {work.get('note', '')}")
        lines.append("")
    if passing_works:
        lines.append("### Passing mentions — no requirement")
        lines.append("")
        for work in passing_works:
            label = work.get("locator") or work.get("legacy_id") or ""
            lines.append(f"- **{label} — {work.get('work', '')}**. "
                         f"{work.get('discussion', '')}")
        lines.append("")
    lines.append("### Hyperlink audit")
    lines.append("")
    lines.append(summary.get("hyperlink_note", "Hyperlink status is recorded per reference entry."))
    lines.append("")

    lines.append("## 4. Uncited substantive passages and other attribution concerns")
    lines.append("")
    for item in annotated.get("uncited", []):
        repeat = ""
        if item.get("prior_claim_deduplicated"):
            repeat = (f" Repeat of {item.get('prior_claim_primary', '')} "
                      f"({item.get('prior_claim_disposition', '')}; locator {item.get('locator', '')}).")
        lines.append(f"- **{item['id']} — {item.get('locator', '')}.** \"{item.get('statement', '')}\" "
                     f"{item.get('source_status', '')} {item.get('search', '')} "
                     f"Category B ({item.get('type', 'uncited claim')})."
                     + (f" Claim status: {item['claim_status']}." if item.get('claim_status') else "")
                     + repeat
                     + (f" Screen: {item['screen_status']}." if item.get('screen_status') else "")
                     + (f" Cited-source candidate: {item['apparent_source_r_id']} ({item['cited_match_label']})."
                        if item.get('apparent_source_r_id') else ""))
    lines.append("")

    block = findings.get("uncited_claim_verification")
    if isinstance(block, dict):
        lines.extend(verification_review_lines(block))

    if findings.get("limitations"):
        lines.append("## 5. Limitations")
        lines.append("")
        lines.append(findings["limitations"])
        lines.append("")

    return "\n".join(lines)


IDENTITY_OUTCOME_ALIASES = {
    "confirmed_after_redirect": "confirmed",
    "confirmed_with_date_mismatch": "confirmed_with_minor_differences",
    "identity_conflict": "bibliographic_conflict",
    "not_found": "unlocated_after_search",
    "not_identified": "insufficient_metadata",
    "unconfirmed": "search_incomplete",
    "unresolved": "search_incomplete",
    "not_checked": "search_incomplete",
    "not_retrieved": "search_incomplete",
    # Worker vocabulary observed in the field; normalised to the summary enum.
    "artifact": "insufficient_metadata",
    "fragment": "insufficient_metadata",
    "mismatch": "bibliographic_conflict",
    "confirmed_at_issue_level": "confirmed",
    "confirmed_with_edition_mismatch": "confirmed_with_minor_differences",
    "confirmed_work_item_unlocated": "possible_match",
    "confirmed_work_unread": "confirmed",
    "item_identified": "confirmed",
    "not_assessed": "search_incomplete",
    "supplied_confirmed": "confirmed",
    "admitted_confirmed": "confirmed",
    "admitted_identity_only": "confirmed_with_minor_differences",
    "unverified": "unlocated_after_search",
    "unverified_bot_block": "unlocated_after_search",
    "unverified_dead_link": "unlocated_after_search",
    "unverified_redirect": "unlocated_after_search",
    "wrong_work_link": "bibliographic_conflict",
}

IDENTITY_OUTCOMES = {"confirmed", "confirmed_with_minor_differences", "possible_match",
                     "bibliographic_conflict", "nonexistent_as_cited",
                     "unlocated_after_search", "insufficient_metadata", "search_incomplete"}


RETRIEVALS = {"retrieved", "not_retrieved", "identity_only", "nonexistent", "unverifiable"}


def canonical_retrieval(value):
    if value in RETRIEVALS:
        return value
    if isinstance(value, str) and (value.startswith("retrieved") or value.startswith("shared")):
        return "retrieved"
    return "not_retrieved"


def canonical_outcome(value):
    value = IDENTITY_OUTCOME_ALIASES.get(value, value)
    return value if value in IDENTITY_OUTCOMES else "search_incomplete"


def _render_summary(paper, findings, occ_counts, registry, profile, root, metrics=None):
    findings = findings_schema.normalize_findings(findings)
    _annotated, _prior_ledger, prior_counts = prior_claims.annotate_findings(findings)
    refs = findings.get("references", [])
    by_key = {}
    cited_r = {rid for occ in findings.get("occurrences", [])
               for src in occ.get("sources", []) for rid in [src.get("r_id")] if rid}
    for ref in refs:
        key = ref.get("source_key") or ref["id"]
        rec = registry.get(key, {})
        obj = registry.get(rec.get("source_object_key"), rec) if rec else {}
        outcome = ref.get("identity_outcome")
        outcome = canonical_outcome(outcome)
        entry = by_key.setdefault(key, {
            "source_key": key,
            "source": (rec.get("identity", {}) or {}).get("verbatim") or ref.get("verbatim", ""),
            "r_ids": [], "c_ids": [], "citation_count": 0,
            "retrieval": canonical_retrieval(ref.get("retrieval") or (
                          "retrieved" if obj.get("extraction") or rec.get("extraction")
                          else "identity_only" if (obj.get("selected_representation")
                                                   or obj.get("supplied_file")
                                                   or rec.get("selected_representation")
                                                   or rec.get("supplied_file"))
                          else "not_retrieved")),
            "identity_outcome": outcome or (
                                 "confirmed" if obj.get("extraction") and not
                                 (obj.get("identity_status") == "nonexistent")
                                 else {"supplied_confirmed": "confirmed",
                                       "supplied_identity_only": "confirmed_with_minor_differences",
                                       "resolved_external": "confirmed",
                                       "nonexistent": "nonexistent_as_cited"}.get(
                                           obj.get("identity_status") or rec.get("identity_status"),
                                           "search_incomplete")),
            "search_status": ref.get("search_status", "searched"),
            "access_notes": ref.get("access_notes") or rec.get("notes", ""),
            "identifiers": {**(obj.get("identity", rec.get("identity", {})) or {}),
                            **(ref.get("identifiers") or {})},
            "edition": (obj.get("identity", {}) or {}).get("edition", ""),
        })
        entry["r_ids"].append(ref["id"])
    for occ in findings.get("occurrences", []):
        for src in occ.get("sources", []):
            key = src.get("source_key")
            if key in by_key:
                if occ["id"] not in by_key[key]["c_ids"]:
                    by_key[key]["c_ids"].append(occ["id"])
                by_key[key]["citation_count"] += 1

    misrepresented = as_records(findings.get("misrepresented", []), "misrepresented")
    nonexistent = as_records(findings.get("nonexistent", []), "nonexistent")
    unverifiable = as_records(findings.get("unverifiable", []), "unverifiable")
    folder = os.path.join(root, paper["paper_id"])
    counts = finding_counts.render_counts(findings)
    result = {
        "schema_version": "5",
        "paper_id": paper["paper_id"],
        "word_counts": findings.get("word_counts") or paper["word_counts"],
        "occurrences": occ_counts,
        "references": {
            "total": len(refs),
            "cited": len(cited_r & {r["id"] for r in refs}),
            "uncited": len({r["id"] for r in refs} - cited_r),
            "missing_links": len(findings.get("summary", {}).get("hyperlinks_missing", []) or []),
        "link_states": (findings.get("summary") or {}).get("hyperlinks"),
        },
        "works_discussed": len([w for w in findings.get("works", [])
                                if w.get("mention_type", "analyzed") != "passing"]),
        "passing_mentions": len(findings.get("passing_mentions") or
                                 [w for w in findings.get("works", [])
                                  if w.get("mention_type") == "passing"]),
        "uncited_passages": prior_counts["primary_uncited"],
        "uncited_entries": prior_counts["uncited_entries"],
        "category_a_findings": counts["A"],
        "finding_counts": counts,
        "summary_groups": (findings.get("summary") or {}).get("groups") or [],
        "derived_issue_counts": finding_counts.issue_counts(findings),
        "category_b": {
            "citation_findings": counts["B"],
            "uncited_passages": prior_counts["primary_uncited"],
            "uncited_entries": prior_counts["uncited_entries"],
            **reference_correspondence.summary_fields(
                findings.get("reference_correspondence")),
        },
        "reference_correspondence": findings.get("reference_correspondence") or {},
        "uncited_status_counts": uncited_claims.status_counts(findings),
        "cited_claim_status_counts": uncited_claims.cited_counts(findings),
        "abstract_attention": len(findings.get("abstract_attention", []) or []),
        "sources": list(by_key.values()),
        "misrepresented_sources": misrepresented,
        "nonexistent_sources": nonexistent,
        "unverifiable_sources": unverifiable,
        "adapter_failures": findings.get("adapter_failures", []) or [],
        "flags": {
            "misrepresentation": len({m.get("source_key") for m in misrepresented}) >= 3,
            "fabrication_risk": len(nonexistent) >= 2,
        },
        "review_path": os.path.join(folder, "review.md"),
        "ledger_path": os.path.join(folder, "ledger.md"),
        "status": findings.get("status", "complete"),
        "limitations": findings.get("limitations", ""),
    }
    if metrics:
        result["review_metrics"] = metrics
    block = findings.get("uncited_claim_verification")
    if isinstance(block, dict):
        result["uncited_claim_verification"] = verification_core.summary_block(block)
    return result


def render_ledger(paper, findings, occ_counts):
    def cell(value, limit=160):
        return str(value or "").replace("|", "/")[:limit]
    lines = [f"# Audit ledger — {paper['paper_id']}", "",
             f"**Paper:** {paper['path']}  ",
             f"**Word counts:** total {paper['word_counts']['total']}; "
             f"text {paper['word_counts']['text']}; references {paper['word_counts']['references']}.", "",
             "## 1. Occurrences (paper order)", "",
             "| ID | Locator | Marker | Statement | Cited R | Judgment | Academic practice | APA | Category |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for occ in findings.get("occurrences", []):
        rids = ", ".join(s.get("r_id", "") for s in occ.get("sources", []))
        lines.append(
            f"| {occ['id']} | {cell(occ.get('locator'), 40)} | {cell(occ.get('marker'), 60)} | "
            f"{cell(occ.get('statement'))} | {rids} | {occ['judgment']} | "
            f"{cell('; '.join(occ.get('academic_practice', []) or []), 100)} | "
            f"{cell('; '.join(occ.get('apa', []) or []), 100)} | "
            f"{occ.get('summary_category', 'none')} |")
    lines += ["", "## 2. References (bibliography order)", "",
              "| ID | Submitted entry | Resolved identity | Link status | Linked C | Category |",
              "| --- | --- | --- | --- | --- | --- |"]
    linked = {}
    for occ in findings.get("occurrences", []):
        for src in occ.get("sources", []):
            rid = src.get("r_id")
            if rid:
                linked.setdefault(rid, []).append(occ["id"])
    for ref in findings.get("references", []):
        lines.append(
            f"| {ref['id']} | {cell(ref['verbatim'])} | {cell(ref.get('resolution'), 120)} | "
            f"{cell(ref.get('link_status'), 80)} | {', '.join(linked.get(ref['id'], []))} | "
            f"{ref.get('category', 'none')} |")
    lines += ["", "## 3. Works discussed", "",
              "| ID | Work | Locator | R entry | C entry | Category |",
              "| --- | --- | --- | --- | --- | --- |"]
    for work in findings.get("works", []):
        lines.append(f"| {work.get('id','')} | {cell(work.get('work'))} | {cell(work.get('locator'), 40)} | "
                     f"{work.get('r_id','none')} | {work.get('c_id','none')} | {work.get('category','none')} |")
    lines += ["", "## 4. Uncited substantive passages", "",
              "| ID | Locator | Statement | Apparent source | Category |",
              "| --- | --- | --- | --- | --- |"]
    for item in findings.get("uncited", []):
        lines.append(f"| {item.get('id','')} | {cell(item.get('locator'), 40)} | "
                     f"{cell(item.get('statement'))} | {cell(item.get('source_status'), 80)} | B |")
    lines += ["", "## 4b. Abstract-only topical attention", "",
              "| C | Claim ID | Source | Category | Confidence | Rationale |",
              "| --- | --- | --- | --- | --- | --- |"]
    for mark in findings.get("abstract_attention", []) or []:
        lines.append(f"| {cell(mark.get('occurrence_id'), 20)} | {cell(mark.get('claim_id'), 20)} | "
                     f"{cell(mark.get('source_key'), 80)} | {cell(mark.get('category'), 40)} | "
                     f"{cell(mark.get('confidence'), 10)} | {cell(mark.get('rationale'))} |")
    block = findings.get("uncited_claim_verification")
    if isinstance(block, dict):
        lines.extend(verification_ledger_lines(block))
    lines += ["", "## 5. Pending items", ""]
    pending = findings.get("pending", []) or []
    if pending:
        for item in pending:
            lines.append(f"- {item}")
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def paper_profile_for(root, paper):
    """The document profile for this exact paper file, from cache or fresh."""
    paper_path = paper.get("path", "")
    cache_path = os.path.join(root, "_work", paper.get("paper_id", ""), "profile.json")
    stored = load(cache_path, {})
    try:
        digest = file_digest.sha256_file(paper_path)
    except OSError:
        return stored.get("profile") or {}
    if stored.get("sha256") == digest:
        return stored.get("profile") or {}
    try:
        profile = document_profile.paper_profile(paper_path)
    except Exception:
        return {}
    if profile:
        try:
            json.dump({"sha256": digest, "profile": profile},
                      open(cache_path, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
        except OSError:
            pass
    return profile


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--paper", required=True)
    ap.add_argument("--findings", required=True)
    ap.add_argument("--inventory", default="",
                    help="validated inventory.json to reconcile IDs against")
    ap.add_argument("--metrics", default="",
                    help="review_metrics.json to use instead of the sidecar")
    ap.add_argument("--strict-inventory", action="store_true",
                    help="validate the inventory against the prepared candidates")
    ap.add_argument("--reconcile-summary", action="store_true",
                    help="rebuild summary issue lists from derived findings before validation")
    ap.add_argument("--require-gate", action="store_true",
                    help="require a complete reading-gate report for every occurrence")
    ap.add_argument("--require-fresh-task", action="store_true",
                    help="refuse rendering when the task is stale against its sources")
    args = ap.parse_args()
    if args.strict_inventory and not args.inventory:
        ap.error("--strict-inventory requires --inventory")
    root = os.path.abspath(args.batch)
    work = batch_paths.artifact(os.path.join(root, "_work"), args.paper)
    paper = load(os.path.join(work, "paper.json"))
    if not paper:
        raise SystemExit("paper.json missing; run prepare_batch.py")
    findings = load(args.findings)
    if args.strict_inventory and not isinstance(findings, dict):
        fail("cannot read judgment records")
    if (isinstance(findings.get("findings"), dict)
            and "occurrences" not in findings):
        findings = findings["findings"]
    summary = findings.setdefault("summary", {})
    # Raw audit rows are authoritative over a possibly stale summary block
    # (R172); fall back to the stored block only when no rows were saved.
    observations = link_states.load_cached(root, args.paper) or summary.get("hyperlinks")
    if observations:
        derived = finding_counts.render_counts(findings)["HL"]
        # The link audit is the floor: a work shown missing, non-permanent or
        # wrong cannot have an HL total below that count, even when the worker
        # recorded no (or fewer) HL findings.
        # "absent" is not an APA link requirement: a print work with no DOI
        # needs neither DOI nor URL, and a database article needs no URL. The
        # floor therefore covers only states that are link defects in
        # themselves, and the worker's HL judgment governs missing links.
        floor = sum(int(observations.get(key, 0) or 0) for key in
                    ("non_permanent", "wrong_work"))
        summary["hyperlinks"] = {**observations, "hl_total": max(derived, floor)}
    inventory = load(args.inventory, {}) if args.inventory else None
    task = load(os.path.join(work, "task.json"), {})
    if args.require_fresh_task and task:
        import audit_task_freshness

        stale = audit_task_freshness.stale_task(root, task)
        if stale:
            fail("stale task: " + "; ".join(stale))
    if args.strict_inventory:
        from validate_inventory import validate as validate_inventory

        candidates = load(os.path.join(work, "candidates.json"))
        if not candidates or not task:
            fail("candidates.json and task.json are required for strict rendering")
        if not isinstance(inventory, dict) or not inventory:
            fail("cannot read the adjudicated inventory")
        result = validate_inventory(candidates, inventory, strict=True)
        if not result["ok"]:
            fail("inventory: " + "; ".join(result["errors"]))
    if args.require_gate:
        gate = load(os.path.join(work, "reading-gate.json"), {}) or {}
        if not gate or gate.get("schema") != reading_gate_core.VERSION:
            fail("reading gate report missing or has the wrong schema")
        gate_ids = {item.get("occurrence") for item in gate.get("occurrences", []) or []}
        finding_ids = {item.get("id") for item in findings.get("occurrences", []) or []}
        missing = sorted(finding_ids - gate_ids)
        if missing:
            fail("reading gate missing occurrence(s): " + ", ".join(missing))
    registry_early = load(os.path.join(root, "source_registry.json"), {}).get("works", {})
    findings, _nonexistence_changes = fabrication.propagate_nonexistence(findings, registry_early)
    try:
        import reference_audit
        source_texts = reference_audit.source_texts_for(root, findings)
    except Exception:  # noqa: BLE001 - optional full-text cross-link
        source_texts = {}
    correspondence = reference_correspondence.audit(findings, inventory, task,
                                                    source_texts=source_texts)
    findings = reference_correspondence.apply_to_findings(findings, correspondence)
    findings = findings_schema.normalize_findings(findings)
    findings = uncited_claims.annotate_findings(findings)
    findings, _chronology_changes = chronology.annotate_findings(findings, registry_early)
    findings = evaluative.audit_findings(findings)
    cached_report = link_states.load_cached_report(root, args.paper)
    if cached_report:
        rows = link_states.map_rows_to_references(
            cached_report.get("rows", []), findings.get("references", []))
        findings = link_states.apply_invalid_identifier_findings(findings, rows)
    if args.reconcile_summary:
        summary = findings.setdefault("summary", {})
        if not summary.get("groups"):
            derived = finding_counts.issue_counts(findings)
            summary["category_a"] = list(derived["A"]["issues"].keys())
            summary["category_b"] = list(derived["B"]["issues"].keys())
    retrieval_attempt.normalize_data(findings)
    validate(findings, inventory, task)
    if args.inventory:
        reconcile(findings, inventory)
        cited = {occ["id"]: occ["cited_r_ids"] for occ in inventory.get("occurrences", [])
                 if "cited_r_ids" in occ}
        for occ in findings.get("occurrences", []):
            if occ["id"] in cited:
                occ.setdefault("cited_r_ids", cited[occ["id"]])
        persist_findings(work, findings)
    registry = registry_early
    profile = paper_profile_for(root, paper)
    occ_counts = counts(findings)
    metrics = (load(args.metrics) if args.metrics
               else review_metrics.load_metrics(root, args.paper)) or {}
    folder = batch_paths.paper_folder(root, args.paper)
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, "review.md"), "w", encoding="utf-8").write(
        render_md(paper, findings, occ_counts, registry, metrics))
    open(os.path.join(folder, "ledger.md"), "w", encoding="utf-8").write(
        render_ledger(paper, findings, occ_counts))
    json.dump(render_summary(paper, findings, occ_counts, registry, profile, root, metrics),
              open(os.path.join(folder, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"paper": args.paper, "occurrences": occ_counts,
                      "references": len(findings.get("references", [])),
                      "review": os.path.join(folder, "review.md")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
