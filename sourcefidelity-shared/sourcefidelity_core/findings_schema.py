"""R170 nested findings normalisation and required-field validation."""
from __future__ import annotations

VERSION = "findings-schema-v1"
MISSING = "[missing field: {}]"


def _fallback(record, field, sources, marker=None):
    if str(record.get(field) or "").strip():
        return record
    for source in sources:
        value = record.get(source)
        if value not in (None, ""):
            record[field] = value
            return record
    record[field] = marker or MISSING.format(field)
    return record


def normalize_findings(findings):
    """Return a copy with legacy nested fields mapped to canonical names."""
    updated = {**(findings or {})}
    uncited = []
    for item in updated.get("uncited", []) or []:
        if not isinstance(item, dict):
            uncited.append(item)
            continue
        row = dict(item)
        _fallback(row, "statement", ("text",))
        _fallback(row, "locator", ("paragraph_id",), marker="")
        uncited.append(row)
    updated["uncited"] = uncited
    for key in ("works", "passing_mentions"):
        rows = []
        for item in updated.get(key, []) or []:
            if not isinstance(item, dict):
                rows.append(item)
                continue
            row = dict(item)
            _fallback(row, "work", ("title", "name"))
            _fallback(row, "discussion", ("note", "reason"), marker="")
            rows.append(row)
        updated[key] = rows
    return updated


def validate_nested(findings):
    """Errors for nested records that still lack required canonical fields."""
    errors = []
    for item in (findings or {}).get("uncited", []) or []:
        if not isinstance(item, dict):
            errors.append("uncited entry must be an object")
            continue
        statement = str(item.get("statement") or "").strip()
        if not statement or statement.startswith("[missing field:"):
            errors.append(f"{item.get('id', '?')}: uncited statement missing")
        if not str(item.get("locator") or item.get("paragraph_id") or "").strip():
            errors.append(f"{item.get('id', '?')}: uncited locator missing")
    for key in ("works", "passing_mentions"):
        for item in (findings or {}).get(key, []) or []:
            if not isinstance(item, dict):
                errors.append(f"{key} entry must be an object")
                continue
            work = str(item.get("work") or item.get("title") or "").strip()
            if not work or work.startswith("[missing field:"):
                errors.append(f"{item.get('id', '?')}: {key} work/title missing")
    for item in (findings or {}).get("occurrences", []) or []:
        if isinstance(item, dict) and item.get("sources") is not None \
                and not isinstance(item.get("sources"), list):
            errors.append(f"{item.get('id', '?')}: sources must be a list")
        if isinstance(item, dict) and item.get("claim_coverage") is not None \
                and not isinstance(item.get("claim_coverage"), list):
            errors.append(f"{item.get('id', '?')}: claim_coverage must be a list")
    return errors
