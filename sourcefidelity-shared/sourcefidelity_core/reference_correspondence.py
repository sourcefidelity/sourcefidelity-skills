"""R150–R153 reference-list correspondence audit.

Compares reference entries with the resolved citation-to-reference mapping
using alias-aware grouping, distinguishes uncited references, citations without
reference entries and unresolved mappings, and optionally cross-links U
passages to uncited reference full text without changing B counts.
"""
from __future__ import annotations

from .claim_index import normal_text, normalize_date, normalize_value
from .continuation import claim_terms, verify_text

VERSION = "reference-correspondence-v1"


def _ref_key(ref):
    if ref.get("source_key"):
        return "key:" + str(ref["source_key"])
    return "ref:" + normal_text(ref.get("verbatim") or ref.get("id") or "")


def _groups(refs):
    groups = {}
    for ref in refs or []:
        if not isinstance(ref, dict) or not ref.get("id"):
            continue
        key = _ref_key(ref)
        group = groups.setdefault(key, {"key": key, "r_ids": [], "source_keys": [],
                                         "refs": [], "verbatim": ref.get("verbatim", "")})
        group["r_ids"].append(ref["id"])
        if ref.get("source_key"):
            group["source_keys"].append(ref["source_key"])
        group["refs"].append(ref)
        if not group["verbatim"]:
            group["verbatim"] = ref.get("verbatim", "")
    return groups


def _inventory_occurrences(inventory):
    by_id, by_candidate = {}, {}
    for occ in (inventory or {}).get("occurrences", []) or []:
        if not isinstance(occ, dict):
            continue
        if occ.get("id"):
            by_id[occ["id"]] = occ
        if occ.get("candidate_id"):
            by_candidate[occ["candidate_id"]] = occ
    return by_id, by_candidate


def _task_citations(task):
    return {cite.get("id"): cite for cite in
            (task or {}).get("candidates", {}).get("citations", []) or []
            if isinstance(cite, dict) and cite.get("id")}


def audit(findings, inventory=None, task=None, source_texts=None):
    """Return an R150–R153 correspondence report for one paper."""
    findings = findings or {}
    refs = findings.get("references") or (inventory or {}).get("references") or []
    groups = _groups(refs)
    occ_by_id, occ_by_candidate = _inventory_occurrences(inventory)
    task_cites = _task_citations(task)
    cited_groups = set()
    possible_groups = set()
    unresolved = []
    citations_without = []
    for occ in findings.get("occurrences", []) or []:
        if not isinstance(occ, dict):
            continue
        inv = occ_by_id.get(occ.get("id")) or {}
        cited = list(occ.get("cited_r_ids") or inv.get("cited_r_ids") or [])
        for src in occ.get("sources") or []:
            if isinstance(src, dict) and src.get("r_id") and src["r_id"] not in cited:
                cited.append(src["r_id"])
        candidate_id = inv.get("candidate_id") or ""
        cite = task_cites.get(candidate_id) or {}
        candidate_ids = list(cite.get("candidate_r_ids") or [])
        members = cite.get("reference_members") or []
        for member in members:
            if member.get("r_id") and member["r_id"] not in cited:
                cited.append(member["r_id"])
            candidate_ids.extend(member.get("candidate_r_ids") or [])
        candidate_ids = list(dict.fromkeys(candidate_ids))
        touched = {gkey for gkey, group in groups.items()
                   for rid in cited + candidate_ids if rid in group["r_ids"]}
        if cited:
            cited_groups.update(touched)
            possible_groups.update(touched)
            continue
        if len(candidate_ids) > 1:
            possible_groups.update(touched)
            unresolved.append({"id": occ.get("id"), "marker": occ.get("marker", ""),
                               "candidate_r_ids": candidate_ids,
                               "reason": "ambiguous_reference_mapping"})
            continue
        if len(candidate_ids) == 1:
            possible_groups.update(touched)
            cited_groups.update(touched)  # unique candidate resolves to its group
            continue
        citations_without.append({"id": occ.get("id"), "locator": occ.get("locator", ""),
                                  "marker": occ.get("marker", ""),
                                  "reason": "citation_without_reference"})
    uncited = []
    for key, group in groups.items():
        if key in cited_groups or key in possible_groups:
            continue
        uncited.append({
            "key": key,
            "r_ids": group["r_ids"],
            "r_id": group["r_ids"][0],
            "source_keys": group["source_keys"],
            "source_key": group["source_keys"][0] if group["source_keys"] else "",
            "verbatim": group["verbatim"],
            "issue_type": "uncited_reference",
            "category": "B",
            "description": "reference entry is never cited in the text",
        })
    # R153: full-text-only cross-link from U passages to uncited entries.
    crosslinks = []
    if source_texts and uncited:
        for u in findings.get("uncited", []) or []:
            if not isinstance(u, dict):
                continue
            text = u.get("statement") or u.get("text") or ""
            best = None
            for entry in uncited:
                for rid in entry["r_ids"]:
                    source = source_texts.get(rid) or source_texts.get(entry["source_key"])
                    if isinstance(source, list):
                        source = "\n".join(str(part) for part in source if part)
                    if not source:
                        continue
                    verdict = verify_text(text, str(source))
                    if verdict["state"] == "covered" and best is None:
                        best = {"u_id": u.get("id"), "r_id": rid,
                                "source_key": entry["source_key"],
                                "evidence": verdict.get("evidence", []),
                                "coverage_confidence": "full_text_match",
                                "status": "uncited_reference_match"}
            if best:
                crosslinks.append(best)
    counts = {
        "uncited_references": len(uncited),
        "citations_without_references": len(citations_without),
        "unresolved": len(unresolved),
        "reference_findings": len(uncited) + len(citations_without),
    }
    findings_out = (
        [{"category": "B", "issue_type": "uncited_reference",
          "description": entry["description"],
          "r_ids": entry["r_ids"], "source_key": entry["source_key"],
          "evidence": entry["verbatim"]} for entry in uncited]
        + [{"category": "B", "issue_type": "citation_without_reference",
            "description": "in-text citation has no matching reference entry",
            "c_id": item["id"], "evidence": item["marker"]}
           for item in citations_without])
    return {
        "schema": VERSION,
        "counts": counts,
        "uncited_references": uncited,
        "citations_without_references": citations_without,
        "unresolved": unresolved,
        "crosslinks": crosslinks,
        "findings": findings_out,
    }


def apply_to_findings(findings, report):
    """Attach correspondence metadata and R153 cross-links to findings."""
    updated = dict(findings or {})
    updated["reference_correspondence"] = report
    by_u = {row["u_id"]: row for row in report.get("crosslinks", []) or []}
    uncited = []
    for item in updated.get("uncited", []) or []:
        if not isinstance(item, dict):
            uncited.append(item)
            continue
        row = dict(item)
        link = by_u.get(row.get("id"))
        if link:
            row["apparent_uncited_r_id"] = link["r_id"]
            row["uncited_reference_match"] = True
            row["uncited_reference_evidence"] = link.get("evidence", [])
            row["uncited_reference_locator"] = link.get("source_key", "")
            row["uncited_reference_confidence"] = link.get("coverage_confidence", "")
        uncited.append(row)
    updated["uncited"] = uncited
    return updated


def summary_fields(report):
    counts = (report or {}).get("counts") or {}
    return {
        "uncited_references": int(counts.get("uncited_references") or 0),
        "citations_without_references": int(counts.get("citations_without_references") or 0),
        "unresolved": int(counts.get("unresolved") or 0),
        "reference_findings": int(counts.get("reference_findings") or 0),
    }


def summary_line(report):
    fields = summary_fields(report)
    if not (fields["uncited_references"] or fields["citations_without_references"]
            or fields["unresolved"]):
        return ""
    parts = []
    if fields["uncited_references"]:
        parts.append(f"{fields['uncited_references']} uncited reference(s)")
    if fields["citations_without_references"]:
        parts.append(f"{fields['citations_without_references']} citation(s) without reference entries")
    if fields["unresolved"]:
        parts.append(f"{fields['unresolved']} unresolved reference mapping(s)")
    return "Category B reference-list correspondence: " + "; ".join(parts) + "."
