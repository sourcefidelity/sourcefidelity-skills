"""P2.2 structural citation-marker census."""
from __future__ import annotations

import re

VERSION = "citation-census-v1"
_PAREN = re.compile(r"\(([^()]{0,300}?(?:19|20)\d{2}[a-z]?[^()]*)\)")
_YEAR = re.compile(r"(?:19|20)\d{2}[a-z]?")
_NARRATIVE = re.compile(
    r"\b([A-Z][A-Za-z'’\-]+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z'’\-]+))?)"
    r"\s*\(((?:19|20)\d{2}[a-z]?)\)")


def markers(paragraph_id, text):
    """Return every structurally visible marker with distinct spans."""
    text = str(text or "")
    out = []
    narrative_rows = []
    narrative_ranges = []
    for match in _NARRATIVE.finditer(text):
        narrative_rows.append({"id": "", "paragraph_id": paragraph_id,
                               "marker": match.group(0), "start": match.start(),
                               "end": match.end(), "kind": "narrative"})
        narrative_ranges.append((match.start(), match.end()))
    for match in _PAREN.finditer(text):
        if any(start <= match.start() < end for start, end in narrative_ranges):
            continue
        paren_ranges = [(match.start(), match.end())]
        inner = match.group(1)
        offset = 0
        for part in inner.split(";"):
            start = offset
            offset += len(part) + 1
            if not _YEAR.search(part):
                continue
            marker = part.strip(" ,")
            if not marker:
                continue
            lead = len(part) - len(part.lstrip(" ,"))
            bare_start = match.start(1) + start + lead
            out.append({"id": f"M{len(out) + 1}", "paragraph_id": paragraph_id,
                        "marker": marker, "start": bare_start,
                        "end": bare_start + len(marker),
                        "kind": "parenthetical"})
    out.extend(narrative_rows)
    out.sort(key=lambda row: (row["start"], row["end"]))
    for index, row in enumerate(out, 1):
        row["id"] = f"M{index}"
    return out


def _norm(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def reconcile(census, citations):
    """Attach a disposition to each marker; unmatched markers stay unresolved."""
    citations = list(citations or [])
    resolved = 0
    for row in census:
        match = None
        for citation in citations:
            if citation.get("paragraph_id") != row.get("paragraph_id"):
                continue
            marker = _norm(citation.get("marker", ""))
            own = _norm(row.get("marker", ""))
            if not marker or not own:
                continue
            overlap = (row.get("start", 0) < citation.get("end", 0)
                       and citation.get("start", 0) < row.get("end", 0))
            if own == marker or own in marker or marker in own or overlap:
                match = citation
                break
        if match is not None:
            row["disposition"] = "resolved"
            row["citation_id"] = match.get("id", "")
            resolved += 1
        else:
            row["disposition"] = "unresolved"
            row["citation_id"] = ""
    return {"schema": VERSION, "markers": census,
            "counts": {"markers": len(census), "resolved": resolved,
                       "unresolved": len(census) - resolved}}


def validate(census):
    errors = []
    if not isinstance(census, dict) or "markers" not in census:
        return ["citation census missing markers"]
    count = len(census.get("markers") or [])
    if (census.get("counts") or {}).get("markers") != count:
        errors.append("citation census counts do not match markers")
    for row in census.get("markers") or []:
        if row.get("disposition") not in ("resolved", "unresolved"):
            errors.append(f"citation marker {row.get('id')}: missing disposition")
        if row.get("disposition") == "resolved" and not row.get("citation_id"):
            errors.append(f"citation marker {row.get('id')}: resolved without citation_id")
    return errors
