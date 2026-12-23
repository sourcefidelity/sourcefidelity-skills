"""R131 internal consistency checks for uncited factual passages.

This compares only the paper's own cited evidence and other passages; it is a
citation/consistency check, never an external truth verdict or a misconduct
flag by itself.
"""
from __future__ import annotations

import re

VERSION = "internal-consistency-v1"
_NUMBER = re.compile(
    r"(?P<currency>[$£€])?\s*(?P<value>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>million|billion|thousand|%|percent|hours?|minutes?|seconds?|"
    r"tickets?|people|users?|households?|words?|pages?|years?)?", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def _kind(unit):
    unit = (unit or "").casefold().rstrip("s")
    if unit in ("million", "billion", "thousand"):
        return "amount"
    if unit in ("%", "percent"):
        return "percent"
    if unit in ("hour", "minute", "second"):
        return "duration"
    if unit in ("ticket", "people", "user", "household", "word", "page", "year"):
        return "count"
    return "number"


def facts(text):
    """Extract numeric facts with their temporal and unit anchors."""
    sentence_text = str(text or "")
    out = []
    for match in _NUMBER.finditer(sentence_text):
        value = match.group("value")
        unit = (match.group("unit") or "").casefold().rstrip("s")
        if not unit and not match.group("currency"):
            continue
        if unit in ("million", "billion", "thousand") and match.group("currency"):
            unit = unit
        window = sentence_text[max(0, match.start() - 80):match.end() + 80]
        years = _YEAR.findall(window)
        year = years[0] if years else ""
        out.append({"value": float(value), "raw": match.group(0).strip(),
                    "unit": unit, "kind": _kind(unit),
                    "currency": match.group("currency") or "",
                    "year": year})
    return out


def _key(fact):
    return (fact["kind"], fact["unit"], fact["year"])


def check(statement, cited_sources=(), other_passages=()):
    """Compare one uncited claim with cited-source and paper-internal facts."""
    claim_facts = facts(statement)
    cited = [source if isinstance(source, str) else source.get("text", "")
             for source in cited_sources or []]
    internal = [source if isinstance(source, str) else source.get("text", "")
                for source in other_passages or []]
    cited_facts = [fact for text in cited for fact in facts(text)]
    internal_facts = [fact for text in internal for fact in facts(text)]
    result = {"schema": VERSION, "status": "unsupported_internal_only",
              "claim_facts": claim_facts, "matches": [], "conflicts": [],
              "note": "citation-consistency check only; not a truth verdict"}
    if not claim_facts:
        result["status"] = "not_checkable"
        return result
    by_key = {}
    for fact in cited_facts:
        by_key.setdefault(_key(fact), []).append(("cited", fact))
    for fact in internal_facts:
        by_key.setdefault(_key(fact), []).append(("internal", fact))
    for claim in claim_facts:
        pool = by_key.get(_key(claim), [])
        for origin, fact in pool:
            item = {"origin": origin, "claim": claim["raw"], "observed": fact["raw"],
                    "value": fact["value"]}
            if fact["value"] == claim["value"]:
                result["matches"].append(item)
            else:
                result["conflicts"].append(item)
    if result["conflicts"]:
        cited_conflict = any(item["origin"] == "cited" for item in result["conflicts"])
        result["status"] = ("contradicts_cited" if cited_conflict
                            else "internally_inconsistent")
    elif result["matches"]:
        result["status"] = "consistent"
    return result


def annotations(uncited, cited_sources=(), other_passages=()):
    """R131 annotations for a list of uncited records."""
    rows = []
    for item in uncited or []:
        statement = item.get("statement") or item.get("text") or ""
        row = check(statement, cited_sources, other_passages)
        row["u_id"] = item.get("id", "")
        rows.append(row)
    return rows
