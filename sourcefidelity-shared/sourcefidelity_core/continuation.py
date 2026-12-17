"""R149/R171 continuation checks against the full extracted source.

R181 supplies clause scopes; this module builds a check for every substantive
U against adjoining citations in both directions and verifies the claim against
the whole source text (not just a selected evidence window). Dates, numbers and
named entities are searchable anchors, so a lexically dissimilar following
citation is still checked.
"""
from __future__ import annotations

import re

VERSION = "continuation-v1"

_YEAR = re.compile(r"\b(?:1[6-9]|20)\d{2}\b")
_MONEY = re.compile(r"[$€£]\s?\d[\d.,]*(?:\s?(?:million|billion|thousand))?", re.I)
_NUMBER = re.compile(r"\b\d[\d.,]*(?:\s?(?:%|million|billion|thousand))?", re.I)
_PROPER = re.compile(r"\b(?:[A-Z][A-Za-z'’\-]+(?:\s+[A-Z][A-Za-z'’\-]+)*)\b")
_STOP = {
    "this", "that", "these", "those", "with", "from", "into", "about", "after",
    "before", "while", "where", "when", "which", "their", "there", "they",
    "have", "been", "were", "will", "would", "could", "should", "being",
    "also", "more", "most", "such", "than", "then", "only", "over", "under",
    "between", "through", "during", "within", "without", "against", "because",
    "however", "although", "while", "whereas", "therefore", "thus", "film",
    "the", "and", "but", "for", "not", "are", "was", "its",
}


def _norm(text):
    return " ".join(str(text or "").casefold().split())


def claim_terms(text):
    """Content terms including years/numbers (R149 must not drop dates)."""
    raw = str(text or "")
    anchors = []
    for pattern in (_YEAR, _MONEY, _NUMBER):
        for match in pattern.finditer(raw):
            value = match.group(0).strip().strip(".,;:()")
            if value and value not in anchors:
                anchors.append(value)
    for match in _PROPER.finditer(raw):
        value = match.group(0).strip(".,;:()")
        if len(value.split()) >= 2 and value not in anchors:
            anchors.append(value)
    content = []
    for word in re.findall(r"[A-Za-z][A-Za-z'’\-]{2,}", raw):
        low = word.casefold()
        if low not in _STOP and low not in content:
            content.append(low)
    return {"anchors": anchors, "terms": content}


def _sentence_spans(text):
    # Lightweight, offset-preserving sentence/window boundaries for evidence.
    spans, start = [], 0
    for match in re.finditer(r"(?<=[.!?])\s+|\n{1,}", text or ""):
        end = match.start()
        if text[start:end].strip():
            spans.append((start, end))
        start = match.end()
    if text[start:].strip():
        spans.append((start, len(text)))
    return spans


def _sentences(text):
    return [text[a:b].strip() for a, b in _sentence_spans(text)]


def verify_text(claim_text, source_text):
    """Verify one U claim against one complete source text.

    Returns covered/new_content/unresolved with evidence sentences. A source
    check never requires lexical overlap between the U and the adjoining cited
    sentence; it searches the source for the claim's own anchors and terms.
    """
    if not str(source_text or "").strip():
        return {"state": "unresolved", "reason": "source_text_missing",
                "evidence": [], "anchors_found": [], "terms_found": []}
    source = _norm(source_text)
    extracted = claim_terms(claim_text)
    anchors = extracted["anchors"]
    terms = extracted["terms"]
    anchors_found = [a for a in anchors if _norm(a) in source]
    terms_found = [t for t in terms if t in source]
    covered = False
    if anchors:
        covered = len(anchors_found) == len(anchors) and (bool(terms_found) or not terms)
    else:
        covered = len(terms_found) >= 2 or (bool(terms) and " ".join(terms) in source)
    if covered:
        sentences = _sentences(source_text)
        evidence = [s for s in sentences
                    if any(_norm(a) in _norm(s) for a in anchors_found)
                    or any(t in _norm(s) for t in terms_found)][:3]
        if not evidence:
            evidence = sentences[:2]
        return {"state": "covered", "reason": "full_source_match",
                "evidence": evidence, "anchors_found": anchors_found,
                "terms_found": terms_found}
    return {"state": "new_content", "reason": "full_source_checked_no_match",
            "evidence": [], "anchors_found": anchors_found,
            "terms_found": terms_found}


def _source_text(source_texts, key):
    if not source_texts:
        return ""
    value = source_texts.get(key)
    if isinstance(value, list):
        return "\n".join(str(part) for part in value if part)
    if isinstance(value, dict):
        return "\n".join(str(value.get(field) or "") for field in ("text", "full_text", "content"))
    return str(value or "")


def build_checks(scopes, uncited, citation_sources=None):
    """Build preceding/following checks for every U with an adjacent citation.

    `scopes` may be one R181 result or a list of results/scopes. `citation_sources`
    maps citation id to one or more source keys; scope citations may also carry
    source_keys directly.
    """
    all_scopes = []
    if isinstance(scopes, dict):
        scopes = [scopes]
    for item in scopes or []:
        if isinstance(item, dict) and "scopes" in item:
            all_scopes.extend(item.get("scopes") or [])
        elif isinstance(item, dict):
            all_scopes.append(item)
    by_paragraph = {}
    for scope in all_scopes:
        by_paragraph.setdefault(scope.get("paragraph_id", ""), []).append(scope)
    for rows in by_paragraph.values():
        rows.sort(key=lambda row: (row.get("clause_span", [0, 0])[0], row.get("scope_id", "")))
    checks = []
    for u in uncited or []:
        paragraph_id = u.get("paragraph_id", "")
        rows = by_paragraph.get(paragraph_id, [])
        scope_id = u.get("scope_id")
        index = next((i for i, row in enumerate(rows) if row.get("scope_id") == scope_id), None)
        if index is None:
            start = u.get("start")
            if isinstance(start, int):
                index = next((i for i, row in enumerate(rows)
                              if row.get("clause_span", [0, 0])[0] <= start <= row.get("clause_span", [0, 0])[1]), None)
        if index is None:
            continue
        scope = rows[index]
        if scope.get("coverage") == "direct":
            continue
        directions = []
        if scope.get("citations"):
            directions.append((scope.get("direction") or "preceding_citation_to_u",
                               scope["citations"], "scope"))
        # Adjoining citations are checked in both directions even when the
        # lexical scan would not have suggested a continuation.
        if index > 0 and rows[index - 1].get("citations"):
            directions.append(("u_to_following_citation" if False else "preceding_citation_to_u",
                               rows[index - 1]["citations"], "previous_clause"))
        if index + 1 < len(rows) and rows[index + 1].get("citations"):
            directions.append(("u_to_following_citation",
                               rows[index + 1]["citations"], "next_clause"))
        seen = set()
        for direction, citations, origin in directions:
            ids = tuple(sorted(str(c.get("id") or "") for c in citations))
            if not ids or ids in seen:
                continue
            seen.add(ids)
            source_keys = []
            for citation in citations:
                cid = str(citation.get("id") or "")
                keys = citation.get("source_keys") or []
                if isinstance(keys, str):
                    keys = [keys]
                if not keys and citation_sources:
                    mapped = citation_sources.get(cid) or citation_sources.get(citation.get("source_key") or "")
                    keys = mapped if isinstance(mapped, list) else ([mapped] if mapped else [])
                for key in keys:
                    if key and key not in source_keys:
                        source_keys.append(str(key))
            terms = claim_terms(u.get("text") or u.get("statement") or "")
            checks.append({
                "check_id": f"{u.get('id') or u.get('u_id') or paragraph_id}:{direction}:{origin}",
                "u_id": str(u.get("id") or u.get("u_id") or ""),
                "paragraph_id": paragraph_id,
                "direction": direction,
                "origin": origin,
                "citation_ids": list(ids),
                "source_keys": source_keys,
                "text": u.get("text") or u.get("statement") or "",
                "anchors": terms["anchors"],
                "terms": terms["terms"],
            })
    return checks


def verify_checks(checks, source_texts):
    """Verify built checks against full source texts keyed by citation/source key."""
    results = []
    for check in checks or []:
        texts = []
        missing = []
        keys = list(check.get("source_keys") or []) or list(check.get("citation_ids") or [])
        for key in keys:
            text = _source_text(source_texts, key)
            if text:
                texts.append((key, text))
            else:
                missing.append(key)
        if not texts:
            results.append({**check, "state": "unresolved",
                            "reason": "source_text_missing",
                            "source_checked": [], "evidence": []})
            continue
        matched = None
        checked = []
        for key, text in texts:
            verdict = verify_text(check.get("text", ""), text)
            verdict["source_key"] = key
            checked.append(verdict)
            if verdict["state"] == "covered" and matched is None:
                matched = verdict
        if matched is not None:
            state = "covered"
            evidence = matched.get("evidence", [])
            reason = matched.get("reason", "")
        else:
            state = "new_content"
            evidence = []
            reason = "full_source_checked_no_match"
        results.append({**check, "state": state, "reason": reason,
                        "source_checked": [item["source_key"] for item in checked],
                        "missing_sources": missing,
                        "evidence": evidence,
                        "source_results": checked})
    return results


def apply_results(uncited, results):
    """Attach continuation findings to U records without deleting any U."""
    by_u = {}
    for result in results or []:
        by_u.setdefault(result.get("u_id"), []).append(result)
    updated = []
    for item in uncited or []:
        row = dict(item)
        related = by_u.get(str(row.get("id") or row.get("u_id") or ""), [])
        row["continuation_checks"] = related
        covered = [r for r in related if r.get("state") == "covered"]
        checked = [r for r in related if r.get("state") == "new_content"]
        if covered:
            row["continuation_result"] = "covered"
            row["continuation_evidence"] = covered[0].get("evidence", [])
        elif related and not checked:
            row["continuation_result"] = "unresolved"
        elif checked:
            row["continuation_result"] = "new_content"
        else:
            row["continuation_result"] = "no_adjacent_citation"
        updated.append(row)
    return updated
