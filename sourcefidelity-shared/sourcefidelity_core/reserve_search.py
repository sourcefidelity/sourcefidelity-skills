"""P3.1 reserve-passage search before accepting a negative claim-level verdict."""
from __future__ import annotations

import re

from .sentence_split import source_sentence_spans

VERSION = "reserve-search-v1"
_STOP = set("the a an and or of to in on for that this these those with by as from at is are was were be been being has have had not but it its their there which who whom whose what when where why how than then also such can could may might will would should do does did more most many much some any all each other into within about over under between among through during before after above below up down out off again further once here both few own same so too very just only rather quite".split())


def _terms(text):
    raw = re.findall(r"[a-z][a-z0-9'’-]{2,}|\d+(?:[.,]\d+)?%?", str(text or "").lower())
    out = []
    for word in raw:
        if word in _STOP:
            continue
        word = word.replace("’", "'")
        word = re.sub(r"ization$", "isation", word)
        word = re.sub(r"izing$", "ising", word)
        word = re.sub(r"ized$", "ised", word)
        word = re.sub(r"ize$", "ise", word)
        if word.isalpha() and len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


def _claim_weights(claim_terms, sentences):
    """IDF-like weights; early claim terms and numbers matter more."""
    df = {}
    for terms in sentences:
        for term in set(terms):
            df[term] = df.get(term, 0) + 1
    total = max(1, len(sentences))
    first_pos = {}
    for pos, term in enumerate(claim_terms):
        first_pos.setdefault(term, pos)
    weights = {}
    for term in set(claim_terms):
        if term[0].isdigit():
            base = 4.0
        elif any(ch.isupper() for ch in term):
            base = 2.5
        else:
            base = 0.5 + min(8.0, (total / (1.0 + df.get(term, 0))) ** 0.5)
        position = first_pos.get(term, 99)
        weights[term] = base * (1.75 if position < 8 else (1.0 if position < 14 else 0.6))
    return weights


def _context(sentences, index, limit=1000):
    """Sentence plus enough neighbours to keep a claim's facts together."""
    start = max(0, index - 1)
    end = min(len(sentences), index + 2)
    text = " ".join(row[0] for row in sentences[start:end])
    while len(text) > limit and end - start > 1:
        if index - start >= end - index:
            start += 1
        else:
            end -= 1
        text = " ".join(row[0] for row in sentences[start:end])
    return text, sentences[start][1], sentences[end - 1][2]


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
    """Find claim-relevant full-text passages with lookup-style phrase/number matching.

    R206 upgrade: unlike a bag-of-words rank, this rewards claim-specific terms,
    numerals, proper nouns and exact n-grams; penalises index pages and questions;
    and returns a bounded sentence window so nearby facts stay together.
    """
    claim_terms = _terms(claim)
    if not claim_terms:
        return []
    selected_norm = re.sub(r"\s+", " ", " ".join(str(t or "") for t in selected_texts)).lower()
    sentence_rows = []
    for paragraph_index, paragraph in enumerate(_paragraphs(full_text)):
        for start, end in source_sentence_spans(paragraph):
            sentence = re.sub(r"\s+", " ", paragraph[start:end]).strip()
            if not _usable(sentence) or sentence.lower() in selected_norm:
                continue
            terms = _terms(sentence)
            if terms:
                sentence_rows.append((sentence, paragraph_index, start, end, terms))
    if not sentence_rows:
        return []
    weights = _claim_weights(claim_terms, [row[4] for row in sentence_rows])
    claim_set = set(claim_terms)
    claim_bigrams = set(zip(claim_terms, claim_terms[1:]))
    claim_trigrams = set(zip(claim_terms, claim_terms[1:], claim_terms[2:]))
    claim_proper = {word.lower() for word in re.findall(r"\b[A-Z][A-Za-z0-9'’-]+\b", str(claim))}
    numeric = {term for term in claim_set if term[0].isdigit()}
    rows = []
    for index, (sentence, paragraph_index, start, end, terms) in enumerate(sentence_rows):
        # Cover/title/front-matter blocks are mostly capitalised names or labels.
        all_caps = len(re.findall(r"\b[A-Z]{3,}\b", sentence))
        lowercase = len(re.findall(r"\b[a-z]{3,}\b", sentence))
        if all_caps >= 3 and all_caps >= lowercase:
            continue
        term_set = set(terms)
        shared = claim_set & term_set
        if not shared:
            continue
        weighted = sum(weights[term] for term in shared)
        bigrams = len(claim_bigrams & set(zip(terms, terms[1:])))
        trigrams = len(claim_trigrams & set(zip(terms, terms[1:], terms[2:])))
        nums = len(numeric & term_set)
        proper = len(claim_proper & term_set)
        definition = len(re.findall(r"\b(?:is|are|refers to|means|involves|consists of|defined as|owns|process of|term)\b", sentence, re.I))
        # Index/table/navigation lines are not prose evidence, even when they
        # contain the claim words; titles and cataloguing pages are also noise.
        index_like = (sentence.lstrip().lower().startswith(("see ", "see also"))
                      or len(re.findall(r"\b\d+\s*[-–]\s*\d+\b", sentence)) >= 2
                      or len(re.findall(r"\b\d{1,3}\b", sentence)) >= 7
                      or (sentence.count(",") >= 8
                          and len(re.findall(r"\b\d", sentence)) >= 4))
        title_like = bool(re.search(r"library of congress|cataloging-in-publication|"
                                    r"all rights reserved|isbn\b", sentence, re.I))
        navigation = sentence.lstrip().lower().startswith(("subscribe", "sign in",
                                                           "share this", "advertisement"))
        question = sentence.rstrip().endswith("?")
        if index_like:
            continue
        score = (weighted * 5.0 + bigrams * 3.0 + trigrams * 5.0 + nums * 5.0 +
                 proper * 1.5 + min(definition, 2) * 1.5 -
                 (20.0 if title_like else 0.0) - (20.0 if navigation else 0.0) -
                 (3.0 if question else 0.0))
        rows.append((score, weighted, paragraph_index, index, sentence, start, end, terms))
    rows.sort(key=lambda row: (row[0], row[1], -row[3]), reverse=True)
    # Keep the strongest sentence per paragraph first, then other strong ones.
    ordered = sorted(rows, key=lambda row: (row[0], row[1]), reverse=True)
    result = []
    chosen = set()
    for row in ordered:
        score, weighted, paragraph_index, index, sentence, start, end, terms = row
        if index in chosen:
            continue
        # Neighbouring sentences can be selected as context; skip a later row that
        # is already inside an earlier chosen window.
        if any(abs(index - other) <= 1 and pair[0] == paragraph_index
               for pair in chosen for other in [pair[1]]):
            continue
        chosen.add((paragraph_index, index))
        para_items = [(item[0], item[2], item[3]) for item in sentence_rows
                      if item[1] == paragraph_index]
        para_index = sum(1 for item in sentence_rows
                         if item[1] == paragraph_index and item[2] < start)
        window, window_start, window_end = _context(para_items, para_index)
        if window.lower() in selected_norm:
            continue
        result.append({"passage_id": f"reserve-ranked-{len(result) + 1}",
                       "text": window, "paragraph_index": paragraph_index,
                       "start": window_start, "end": window_end, "score": round(score, 2),
                       "matched_sentence": sentence})
        if len(result) >= limit:
            break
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
