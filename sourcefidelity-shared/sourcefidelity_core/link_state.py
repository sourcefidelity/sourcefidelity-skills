"""R184 link-state schema and reconciliation order.

Raw observations become one final state in a fixed order:
raw fetch/identifier observation -> identifier validity -> DOI/identity
classification -> canonical reference status. Archive availability is separate
and never upgrades a dead/blocked link to verified.
"""
from __future__ import annotations

from .contracts import LINK_STATES, LinkStateRecord, LINK_STATE_VERSION

VERSION = "link-state-v1"

_DEAD_HTTP = {"404", "410"}
_RECORD_ONLY = {"record-only", "record_only", "doi_redirect", "crossref_chooser"}
_WRONG = {"wrong-work", "wrong_work", "misattributed"}
_BLOCKED = {"blocked", "login-page", "login"}
_UNREACHABLE = {"unreachable", "tls", "timeout", "dns", "ssl_error"}


def is_crossref_chooser(url):
    """True for a DOI redirect that lands on a Crossref chooser/record page."""
    lowered = str(url or "").casefold()
    return ("chooser.crossref.org" in lowered
            or "crossref.org/chooser" in lowered
            or "crossref.org/doi/" in lowered
            or "/chooser?" in lowered)


def classify_row(row):
    """Return (primary_state, classification, evidence) for one raw audit row."""
    row = row or {}
    identifier_valid = row.get("identifier_valid")
    if row.get("invalid_identifier") or identifier_valid is False:
        return "invalid_identifier", "invalid_identifier", {"invalid_identifier": True}
    link_class = str(row.get("link_class") or "").strip().lower()
    fetch = str(row.get("fetch_state") or (row.get("fetch") or {}).get("state") or "").strip().lower()
    http = str(row.get("http_status") or "").strip()
    doi_state = str(row.get("doi_state") or row.get("doi_status") or "").strip().lower()
    if doi_state in _RECORD_ONLY or link_class in _RECORD_ONLY:
        return "record_only", "doi_redirect", {"doi_state": doi_state or link_class}
    if link_class in _WRONG or row.get("wrong_work"):
        return "wrong_work", "wrong_work", {}
    if link_class == "not-linkable":
        return "non_linkable", "non_linkable", {}
    if link_class == "absent":
        return "absent", "absent", {}
    if link_class == "non-permanent":
        return "non_permanent", "non_permanent", {}
    if link_class == "record-only":
        return "record_only", "record_only", {}
    if link_class in ("full-text", "full_text", "doi", "permanent"):
        if fetch in _UNREACHABLE:
            return "unreachable", fetch, {"fetch_state": fetch}
        if fetch in _BLOCKED:
            return "blocked", fetch, {"fetch_state": fetch}
        if fetch == "dead" or http in _DEAD_HTTP:
            return "dead", "http_404" if http in _DEAD_HTTP else "dead", {"http_status": http}
        if fetch == "ok":
            return "verified", "ok", {}
        if link_class in ("full-text", "full_text"):
            return "verified", "full_text", {}
        return "unchecked", "", {}
    return "unchecked", "", {}


def reconcile_row(row):
    """Normalize one raw row into an R184 link-state record."""
    row = row or {}
    primary, classification, evidence = classify_row(row)
    archive = row.get("archive") or {}
    if not isinstance(archive, dict):
        archive = {"value": archive}
    archive = dict(archive)
    if row.get("archive_url") and not archive.get("url"):
        archive["url"] = row["archive_url"]
    if row.get("archive_state") and not archive.get("state"):
        archive["state"] = row["archive_state"]
    if row.get("content_retrievable") is not None:
        archive["content_retrievable"] = bool(row["content_retrievable"])
    record = LinkStateRecord(
        row_id=str(row.get("row_id") or row.get("id") or ""),
        reference_id=str(row.get("reference_id") or row.get("r_id") or ""),
        primary_state=primary,
        final_state=primary,
        url=str(row.get("url") or ""),
        archive=archive,
        classification=classification,
        evidence={**evidence, "raw_fetch": (row.get("fetch") or {}).get("state") or row.get("fetch_state") or ""},
    ).as_dict()
    return record


def count_states(rows):
    """Count final states and archive subsets; archive never changes primary state."""
    counts = {state: 0 for state in LINK_STATES}
    archive = {
        "dead_with_archive": 0, "dead_without_archive": 0,
        "blocked_with_archive": 0, "blocked_without_archive": 0,
        "unreachable_with_archive": 0, "unreachable_without_archive": 0,
    }
    for row in rows or []:
        record = row if row.get("schema") == LINK_STATE_VERSION else reconcile_row(row)
        state = record.get("primary_state") or "unchecked"
        counts[state] = counts.get(state, 0) + 1
        if state in ("dead", "blocked", "unreachable"):
            has_archive = bool(record.get("archive") and record["archive"].get("url"))
            counts[f"{state}_with_archive"] = counts.get(f"{state}_with_archive", 0) + int(has_archive)
            counts[f"{state}_without_archive"] = counts.get(f"{state}_without_archive", 0) + int(not has_archive)
            archive[f"{state}_with_archive"] += int(has_archive)
            archive[f"{state}_without_archive"] += int(not has_archive)
    return {
        "schema": VERSION,
        "archive": archive,
        **counts,
    }


def reconcile(raw_rows):
    """Reconcile a report's raw rows into records, counts and an ordered trace."""
    records = [reconcile_row(row) for row in (raw_rows or [])]
    return {
        "schema": VERSION,
        "order": ["raw", "identifier_validity", "doi_identity", "canonical_reference", "counts"],
        "records": records,
        "counts": count_states(records),
    }
