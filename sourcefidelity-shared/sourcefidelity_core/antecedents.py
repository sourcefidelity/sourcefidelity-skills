"""P2.1 simplified exact-span antecedent resolver for leading continuations."""
from __future__ import annotations

import re

VERSION = "antecedent-resolver-v1"
_LEAD = re.compile(
    r"^\s*(?P<det>This|These|Such|That|Those|The)\s+"
    r"(?P<np>[A-Za-z][A-Za-z'’\-]*(?:\s+[A-Za-z][A-Za-z'’\-]*){0,3})\b")
_EXPLETIVE = re.compile(
    r"^\s*It\s+(?:is|was|seems|appeared|appears|has been|can be|would be|"
    r"should be|remains|follows)\b", re.I)
_NP = re.compile(
    r"\b(?P<det>the|a|an|this|these|those|such|every|each)\s+"
    r"(?P<np>[A-Za-z][A-Za-z'’\-]*(?:\s+[A-Za-z][A-Za-z'’\-]*){0,4})", re.I)
_STOP = {"the", "a", "an", "this", "these", "those", "such", "that", "which",
         "and", "or", "of", "to", "in", "on", "for", "with", "from", "by", "as"}


def _clean_np(value):
    words = str(value or "").split()
    return words[0].strip(".,;:") if words else ""


def _head(value):
    return _clean_np(value).casefold()


def _number(value):
    word = str(value or "").casefold().rstrip(".,;:")
    return "plural" if word.endswith("s") and not word.endswith("ss") else "singular"


def _nouns(sentence):
    out = []
    for match in _NP.finditer(str(sentence or "")):
        raw = match.group("np")
        first = _clean_np(raw)
        if not first or first.casefold() in _STOP:
            continue
        start = match.start("np")
        out.append({"text": first, "start": start, "end": start + len(first),
                    "head": first.casefold(), "number": _number(first),
                    "determiner": match.group("det").casefold()})
    return out


def _split_sentences(text):
    from .sentence_split import source_sentence_spans
    return [(start, end, text[start:end]) for start, end in source_sentence_spans(text)]


def resolve(paragraph_text, paragraph_id="P1"):
    """Return antecedent resolutions for leading continuation sentences."""
    sentences = _split_sentences(str(paragraph_text or ""))
    cache = {}
    results = []
    for index, (start, end, sentence) in enumerate(sentences):
        body = sentence.strip()
        offset = sentence.find(body)
        if _EXPLETIVE.match(body):
            results.append({"paragraph_id": paragraph_id, "sentence": body,
                            "start": start + offset, "end": end,
                            "status": "expletive", "antecedent": "",
                            "antecedent_start": -1, "antecedent_end": -1,
                            "head": "", "number": "", "chain_depth": 0})
            continue
        lead = _LEAD.match(body)
        if not lead:
            continue
        det = lead.group("det").casefold()
        phrase = _clean_np(lead.group("np"))
        head = _head(phrase)
        if det in ("this", "that"):
            number = "singular"
        elif det in ("these", "those"):
            number = "plural"
        else:
            number = _number(phrase)
        found = None
        for back in range(index - 1, -1, -1):
            prior = sentences[back]
            candidates = _nouns(prior[2])
            matches = [item for item in candidates if item["head"] == head]
            if not matches and det in ("this", "these", "such", "that", "those"):
                matches = [item for item in candidates
                           if number == "unknown" or item["number"] == number]
            if matches:
                item = matches[-1]
                found = {"sentence_index": back, "antecedent": item["text"],
                         "antecedent_start": prior[0] + item["start"],
                         "antecedent_end": prior[0] + item["end"],
                         "head": item["head"], "number": item["number"],
                         "chain_depth": index - back}
                break
        if found is None:
            results.append({"paragraph_id": paragraph_id, "sentence": body,
                            "start": start + offset, "end": end,
                            "status": "unresolved", "antecedent": "",
                            "antecedent_start": -1, "antecedent_end": -1,
                            "head": head, "number": number, "chain_depth": 0,
                            "surface": lead.group(0).strip()})
        else:
            results.append({"paragraph_id": paragraph_id, "sentence": body,
                            "start": start + offset, "end": end,
                            "status": "resolved", "surface": lead.group(0).strip(),
                            **found})
    return results
