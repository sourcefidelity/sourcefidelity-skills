"""R137 audit catalogue-only provider-conflict records without auto-removal."""
from __future__ import annotations

import re

VERSION = "provider-conflict-audit-v1"
_AUTHORITATIVE = re.compile(
    r"\bdoi\b|different work|wrong work|publisher|table of contents|\btoc\b|"
    r"issue|isbn|contents listing|registered to", re.I)
_CATALOGUE = re.compile(r"\bkind\b|\bpages?\b|work[- ]kind|chapter|book|article|"
                        r"provider|catalogue", re.I)


def _edition_relation(record):
    edition = record.get("edition_relation")
    if edition:
        return edition
    identity = record.get("identity") or {}
    provider = record.get("provider") or {}
    cited_year = str(record.get("year") or identity.get("year") or "")
    provider_year = str(record.get("provider_year") or provider.get("year") or "")
    if cited_year and provider_year and cited_year != provider_year:
        return "different_edition"
    return "same_or_unknown_edition"


def assess(record):
    """Classify one provider-conflict record for review; never remove a finding."""
    record = record or {}
    conflicts = record.get("kind_conflict") or record.get("provider_conflict") or []
    if isinstance(conflicts, str):
        conflicts = [conflicts]
    conflicts = [str(item) for item in conflicts if str(item).strip()]
    if not conflicts:
        return None
    extraction = record.get("extraction") or ""
    supplied = bool(record.get("supplied_file") or record.get("selected_representation")
                    or "supplied" in str(record.get("identity_status") or "").casefold())
    adequate = bool(extraction) and supplied and not record.get("extraction_incomplete")
    authoritative = [item for item in conflicts if _AUTHORITATIVE.search(item)]
    edition = _edition_relation(record)
    if authoritative and not record.get("copy_resolves_conflict"):
        status = "confirmed_contradiction"
    elif adequate:
        status = "catalogue_conflict_with_adequate_supplied_copy"
    else:
        status = "single_catalogue_conflict_unresolved"
    return {"schema": VERSION, "status": status, "conflicts": conflicts,
            "evidence_tier": ("authoritative" if authoritative else
                              "catalogue_only" if any(_CATALOGUE.search(item) for item in conflicts)
                              else "unclassified"),
            "edition_relation": edition,
            "supplied_extraction": bool(extraction),
            "supplied_copy": supplied,
            "adequate_supplied_copy": adequate,
            "cited_form": {"work_kind": record.get("work_kind", ""),
                           "form_issue": record.get("form_issue", ""),
                           "restrict_pages": bool(record.get("restrict_pages"))},
            "action": "review", "remove_finding": False,
            "reason": ("adequate supplied copy can test the catalogue conflict"
                       if status == "catalogue_conflict_with_adequate_supplied_copy"
                       else "single catalogue conflict remains unresolved"
                       if status == "single_catalogue_conflict_unresolved"
                       else "authoritative contradiction remains Category A")}


def audit(records):
    rows = []
    for key, record in (records or {}).items():
        row = assess(record)
        if row is not None:
            row["source_key"] = key
            rows.append(row)
    return {"schema": VERSION, "rows": rows,
            "counts": {"conflicts": len(rows),
                       "adequate_copy": sum(1 for row in rows
                                            if row["status"] == "catalogue_conflict_with_adequate_supplied_copy"),
                       "unresolved": sum(1 for row in rows
                                         if row["status"] == "single_catalogue_conflict_unresolved"),
                       "confirmed": sum(1 for row in rows
                                        if row["status"] == "confirmed_contradiction")}}
