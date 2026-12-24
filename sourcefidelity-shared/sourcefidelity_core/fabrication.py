"""R187/R188/R194: propagate registry nonexistence into findings and report data.

A confirmed-absent work becomes a Category A+B finding, a source-level record
and an occurrence-level Not Supported judgment; a probable no-record-located
web work remains visible as a nonexistence record without overstating the
occurrence judgment.
"""
from __future__ import annotations

from .claim_index import normal_text

VERSION = "nonexistence-propagation-v1"
CONFIRMED = {"confirmed_absent"}
PROBABLE = {"not_found_after_search"}
TEXT = "nonexistent source as cited"


def _ref_keys(ref):
    keys = set()
    if ref.get("source_key"):
        keys.add(str(ref["source_key"]))
    return keys


def _matching_refs(findings, key, work):
    refs = []
    identity = (work or {}).get("identity") or {}
    target = normal_text(identity.get("verbatim") or identity.get("title") or "")
    for ref in (findings or {}).get("references", []) or []:
        if not isinstance(ref, dict):
            continue
        if key in _ref_keys(ref):
            refs.append(ref)
            continue
        if target and normal_text(ref.get("verbatim") or "") == target:
            refs.append(ref)
    return refs


def _merge_category(existing, additions):
    parts = []
    raw = str(existing or "").replace(" ", "").upper()
    for part in raw.split("+"):
        if part and part not in parts:
            parts.append(part)
    for part in additions:
        if part not in parts:
            parts.append(part)
    order = [part for part in ("A", "B", "HL") if part in parts]
    order += [part for part in parts if part not in order]
    return "+".join(order)


def _append_issue(item, field, value):
    current = item.get(field)
    if isinstance(current, str):
        current = [current] if current.strip() else []
    else:
        current = list(current or [])
    if value not in current:
        current.append(value)
    item[field] = current


def propagate_nonexistence(findings, registry):
    """Return (updated findings copy, changes) from registry nonexistence blocks."""
    source = findings or {}
    updated = {**source}
    updated["references"] = [dict(item) if isinstance(item, dict) else item
                             for item in source.get("references", []) or []]
    updated["occurrences"] = [dict(item) if isinstance(item, dict) else item
                              for item in source.get("occurrences", []) or []]
    updated["nonexistent"] = [dict(item) if isinstance(item, dict) else item
                              for item in source.get("nonexistent", []) or []]
    existing_r_ids = {item.get("r_id") for item in updated["nonexistent"]
                      if isinstance(item, dict)}
    existing_keys = {item.get("source_key") for item in updated["nonexistent"]
                     if isinstance(item, dict)}
    changes = []
    works = (registry or {}).get("works", registry or {})
    for key, work in works.items():
        if not isinstance(work, dict):
            continue
        block = work.get("nonexistence") or {}
        state = block.get("state")
        if state not in CONFIRMED | PROBABLE:
            continue
        refs = _matching_refs(updated, key, work)
        if not refs:
            continue
        for ref in refs:
            r_id = ref.get("id", "")
            if r_id in existing_r_ids or key in existing_keys:
                continue
            identity = block.get("identity") or work.get("identity") or {}
            updated["nonexistent"].append({
                "r_id": r_id,
                "source_key": key,
                "source": ref.get("verbatim") or identity.get("verbatim") or identity.get("title") or "",
                "state": state,
                "confidence": block.get("confidence", "probable"),
                "identity": identity,
                "routes": block.get("routes", []),
                "decisive_signals": block.get("decisive_signals", []),
                "evidence": block.get("notes", state),
                "journal_check": block.get("journal_check", {}),
            })
            existing_r_ids.add(r_id)
            existing_keys.add(key)
            changes.append({"r_id": r_id, "source_key": key, "state": state})
            _append_issue(ref, "academic_practice", TEXT)
            if state in CONFIRMED:
                ref["category"] = _merge_category(ref.get("category"), ["A", "B"])
                _append_issue(ref, "apa", "reference does not exist as cited")
        if state not in CONFIRMED:
            continue
        cited_ids = {ref.get("id") for ref in refs}
        for occ in updated["occurrences"]:
            if not isinstance(occ, dict):
                continue
            cited = set(occ.get("cited_r_ids") or [])
            cited |= {src.get("r_id") for src in occ.get("sources") or []
                      if isinstance(src, dict) and src.get("r_id")}
            if not (cited & cited_ids):
                continue
            academic = occ.get("academic_practice") or []
            if isinstance(academic, str):
                academic = [academic]
            if occ.get("judgment") == "Not Supported" and TEXT in academic:
                continue
            prior = occ.get("judgment")
            if prior and prior != "Not Supported":
                occ["prior_judgment"] = prior
            occ["judgment"] = "Not Supported"
            if not occ.get("sources"):
                # A fresh bounded review has no direct-worker source record.
                # Keep the nonexistence finding self-consistent so it can render.
                first_r = sorted(cited & cited_ids)[0] if cited & cited_ids else ""
                occ["sources"] = [{
                    "source_key": key, "r_id": first_r,
                    "contribution": "The cited work does not exist as cited, so no passage can establish the claim",
                    "evidence": block.get("notes") or state,
                    "locator": "registry nonexistence block",
                }]
            occ["summary_category"] = _merge_category(occ.get("summary_category"), ["A", "B"])
            _append_issue(occ, "academic_practice", TEXT)
            _append_issue(occ, "apa", "nonexistent reference")
            changes.append({"occurrence": occ.get("id"), "judgment": "Not Supported",
                            "r_id": sorted(cited & cited_ids)[0] if cited & cited_ids else ""})
    return updated, changes
