"""R144/R145 multi-source citation grouping and duplicate-occurrence checks."""
from __future__ import annotations

import re

VERSION = "multi-source-v1"
_CLAUSE_CUT = re.compile(r";|,\s+(?i:while|whereas|but|although|though)\b")
_VERB = re.compile(r"\b(?:argues?|claims?|states?|finds?|shows?|notes?|defines?|examines?|"
                   r"reports?|suggests?|explains?|contends?|observes?|writes?|says?|"
                   r"discusses?|describes?|identifies?)\b", re.I)


def _norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold())).strip()


def _token_set(text):
    return {word for word in _norm(text).split() if len(word) > 2}


def _near_identical(left, right, threshold=0.8):
    a, b = _token_set(left), _token_set(right)
    if not a or not b:
        return _norm(left) == _norm(right)
    return len(a & b) / len(a | b) >= threshold


def _cited_ids(citation):
    ids = list(citation.get("likely_r_ids") or citation.get("cited_r_ids") or [])
    for member in citation.get("reference_members") or []:
        if member.get("r_id") and member["r_id"] not in ids:
            ids.append(member["r_id"])
    return ids


def _independent(sentence, markers):
    """True when citations sit in separate clauses with their own attribution."""
    if len(markers) < 2:
        return False
    cuts = [match.start() for match in _CLAUSE_CUT.finditer(sentence or "")]
    if not cuts:
        return False
    positions = [sentence.find(marker) for marker in markers if marker]
    positions = [position for position in positions if position >= 0]
    if len(positions) < 2:
        return False
    # A clause boundary between the first and last citation is independent when
    # each side has its own attribution verb.
    for cut in cuts:
        if positions[0] < cut < positions[-1]:
            left = sentence[:cut]
            right = sentence[cut:]
            if _VERB.search(left) and _VERB.search(right):
                return True
    return False


def group_citations(citations, paragraphs=None):
    """Group citations sharing one sentence/attribution scope into occurrences."""
    paragraphs = {row.get("id"): row.get("text", "") for row in (paragraphs or [])}
    groups = {}
    order = []
    for citation in citations or []:
        if not isinstance(citation, dict) or not citation.get("id"):
            continue
        pid = citation.get("paragraph_id", "")
        sentence = citation.get("sentence") or paragraphs.get(pid, "") or citation.get("marker", "")
        key = (pid, _norm(sentence))
        if key not in groups:
            order.append(key)
            groups[key] = {"paragraph_id": pid, "sentence": sentence, "citations": []}
        groups[key]["citations"].append(citation)
    occurrences = []
    for key in order:
        entry = groups[key]
        pid = entry["paragraph_id"]
        sentence = entry["sentence"]
        text = paragraphs.get(pid, "") or sentence
        citations = entry["citations"]
        markers = [c.get("marker", "") for c in citations]
        if len(citations) > 1 and _independent(sentence, markers):
            for citation in citations:
                occurrences.append({
                    "id": f"C{len(occurrences) + 1}",
                    "candidate_id": citation["id"],
                    "candidate_ids": [citation["id"]],
                    "paragraph_id": pid,
                    "marker": citation.get("marker", ""),
                    "statement": sentence or text,
                    "cited_r_ids": _cited_ids(citation),
                    "citation_markers": [citation.get("marker", "")],
                })
            continue
        cited = []
        for citation in citations:
            for rid in _cited_ids(citation):
                if rid not in cited:
                    cited.append(rid)
        starts = [c.get("start") for c in citations if isinstance(c.get("start"), int)]
        ends = [c.get("end") for c in citations if isinstance(c.get("end"), int)]
        marker = markers[0] if len(markers) == 1 else ""
        if len(citations) > 1:
            if starts and ends:
                marker = text[min(starts):max(ends)] or sentence
            else:
                marker = sentence or " ".join(markers)
        occurrences.append({
            "id": f"C{len(occurrences) + 1}",
            "candidate_id": citations[0]["id"],
            "candidate_ids": [c["id"] for c in citations],
            "paragraph_id": pid,
            "marker": marker,
            "statement": sentence or text,
            "cited_r_ids": cited,
            "citation_markers": markers,
        })
    return occurrences

def validate_occurrences(occurrences):
    """R145: duplicate statements with different cited IDs need a merge/split note."""
    errors = []
    rows = [occ for occ in occurrences or [] if isinstance(occ, dict)]
    for i, left in enumerate(rows):
        for right in rows[i + 1:]:
            if _near_identical(left.get("statement"), right.get("statement")):
                left_ids, right_ids = set(left.get("cited_r_ids") or []), set(right.get("cited_r_ids") or [])
                if left_ids != right_ids:
                    explained = any(
                        item.get("merged_into") or item.get("split_rationale")
                        or item.get("split_reason") or item.get("merged_from")
                        for item in (left, right))
                    if not explained:
                        errors.append(
                            f"{left.get('id')}/{right.get('id')}: near-identical statements "
                            f"with different cited_r_ids need merged_into or split_rationale")
    return errors
