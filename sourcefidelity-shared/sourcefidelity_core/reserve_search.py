"""P3.1 reserve-passage search before accepting a negative claim-level verdict."""
from __future__ import annotations

import re

from .sentence_split import source_sentence_spans

VERSION = "reserve-search-v1"
_STOP = set("the a an and or of to in on for that this these those with by as from at is are was were be been being has have had not but it its their there which who whom whose what when where why how than then also such can could may might will would should do does did more most many much some any all each other into within about over under between among through during before after above below up down out off again further once here both few own same so too very just only rather quite".split())


def _terms(text):
    return [word for word in re.findall(r"[a-z][a-z0-9'’-]{2,}", str(text or "").lower())
            if word not in _STOP]


def _usable(sentence):
    compact = re.sub(r"\s+", " ", sentence).strip()
    if len(compact) < 30 or len(compact.split()) < 6:
        return False
    if compact.count(" ") > len(compact) * 0.35:
        return False
    if "http" in compact.lower() or "doi.org" in compact.lower():
        return False
    return sum(1 for word in compact.split() if len(word) == 1) <= 2


def ranked_reserve_passages(full_text, claim, selected_texts=(), limit=6):
    """Rank unused sentences by claim-term overlap, dropping OCR/page noise.

    This is the R205 evidence-coverage pass: a Qualified/negative first verdict
    may be caused by the initial packet missing a relevant passage rather than
    by the claim being unsupported.
    """
    claim_terms = _terms(claim)
    if not claim_terms:
        return []
    claim_set = set(claim_terms)
    claim_bigrams = set(zip(claim_terms, claim_terms[1:]))
    selected_norm = re.sub(r"\s+", " ", " ".join(str(t or "") for t in selected_texts)).lower()
    rows = []
    for index, paragraph in enumerate(_paragraphs(full_text)):
        for start, end in source_sentence_spans(paragraph):
            sentence = paragraph[start:end].strip()
            compact = re.sub(r"\s+", " ", sentence).strip()
            if not _usable(compact) or compact.lower() in selected_norm:
                continue
            words = _terms(compact)
            shared = claim_set & set(words)
            if not shared:
                continue
            bigrams = len(claim_bigrams & set(zip(words, words[1:])))
            rows.append((len(shared) * 2 + bigrams * 2, len(shared),
                         index, start, sentence))
    rows.sort(key=lambda row: (row[0], row[1]), reverse=True)
    result = []
    for number, row in enumerate(rows[:limit], start=1):
        result.append({"passage_id": f"reserve-ranked-{number}",
                       "text": row[4], "paragraph_index": row[2], "start": row[3],
                       "score": row[0]})
    return result


def _paragraphs(text):
    return [part.strip() for part in re.split(r"\n\s*\n+", str(text or "")) if part.strip()]


def reserve_passages(full_text, selected_texts=(), limit=6):
    """Return unselected passages from a full-text source (bounded)."""
    selected = " ".join(str(text or "") for text in selected_texts)
    selected_norm = re.sub(r"\s+", " ", selected)
    out = []
    for index, paragraph in enumerate(_paragraphs(full_text)):
        if not paragraph:
            continue
        compact = re.sub(r"\s+", " ", paragraph)
        if compact and compact in selected_norm:
            continue
        for start, end in source_sentence_spans(paragraph):
            sentence = paragraph[start:end].strip()
            if len(sentence.split()) < 6:
                continue
            if sentence in selected_norm:
                continue
            out.append({"passage_id": f"reserve-{index}-{len(out) + 1}",
                        "text": sentence, "paragraph_index": index,
                        "start": start, "end": end})
            if len(out) >= limit:
                return out
    return out


def wider_search(claim, full_text, selected_texts=(), verifier=None, max_passages=6):
    """Look once at unused passages after a negative first selection.

    `verifier(claim, passage)` returns a verdict dict or truthy evidence.
    """
    reserve = reserve_passages(full_text, selected_texts, limit=max_passages)
    result = {"schema": VERSION, "wider_search_required": bool(reserve),
              "wider_search_status": "not_needed" if not reserve else "searched",
              "wider_search_extra_calls": 0, "wider_search_passages": reserve,
              "wider_search_evidence": [], "wider_search_limitation": ""}
    if not reserve:
        result["wider_search_limitation"] = "no unused passages remain; negative kept"
        return result
    if verifier is None:
        return result
    result["wider_search_extra_calls"] = 1
    for passage in reserve:
        verdict = verifier(claim, passage)
        if verdict:
            result["wider_search_status"] = "flipped_support"
            result["wider_search_evidence"].append({
                "passage_id": passage["passage_id"], "text": passage["text"],
                "verdict": verdict if not isinstance(verdict, dict) else verdict})
            break
    if result["wider_search_status"] == "searched":
        result["wider_search_status"] = "negative_after_wider_search"
    return result
