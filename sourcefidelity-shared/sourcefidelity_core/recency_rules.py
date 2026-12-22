"""P1.5 recency and literature-claim rule helpers."""
from __future__ import annotations

import re

VERSION = "recency-rules-v1"
_WINDOW = re.compile(r"\b(?:last|past|previous|over the last|within the last)\s+"
                     r"(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+years?\b", re.I)
_SINCE = re.compile(r"\bsince\s+(?P<year>(?:19|20)\d{2})\b", re.I)
_VAGUE = re.compile(r"\b(?:recent(?:ly)?|in recent years|recent studies|newer research)\b", re.I)
_PREVALENCE = re.compile(r"\b(?:most|majority|nearly all|almost all|widely|the bulk of|"
                         r"a growing body of|overwhelming)\b", re.I)
_EXAMPLES = re.compile(r"\b(?:for example|for instance|such as|e\.g\.|examples?|several|"
                       r"a number of|some)\b", re.I)
_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
            "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def claimed_window(text, current_year=2026):
    """Return an explicit recency window (start/end) or None for vague/no claim."""
    text = str(text or "")
    match = _WINDOW.search(text)
    if match:
        raw = match.group("n").casefold()
        amount = _NUMBERS.get(raw) or int(raw) if raw.isdigit() else _NUMBERS.get(raw, 0)
        end = int(current_year)
        return {"kind": "years", "years": amount, "start": end - amount,
                "end": end, "text": match.group(0)}
    match = _SINCE.search(text)
    if match:
        return {"kind": "since", "start": int(match.group("year")),
                "end": int(current_year), "text": match.group(0)}
    return None


def is_vague(text):
    return bool(_VAGUE.search(str(text or "")) and not claimed_window(text))


def assess(text, cited_years=(), current_year=2026, example_count=None):
    """Assess recency and prevalence wording against cited work dates."""
    text = str(text or "")
    years = [int(year) for year in cited_years
             if str(year).isdigit() and 1900 <= int(year) <= current_year + 1]
    window = claimed_window(text, current_year)
    result = {"schema": VERSION, "window": window, "outside_window": [],
              "prevalence": "", "findings": []}
    if window is not None:
        result["outside_window"] = sorted(year for year in years
                                          if year < window["start"] or year > window["end"])
        if result["outside_window"]:
            result["findings"].append({
                "type": "recency_window_mismatch",
                "window": window, "years": result["outside_window"]})
    if _PREVALENCE.search(text):
        examples = example_count if example_count is not None else len(years)
        if _EXAMPLES.search(text) or examples <= 3:
            result["prevalence"] = "insufficient_examples_for_prevalence"
            result["findings"].append({
                "type": "prevalence_claim_not_supported_by_examples",
                "example_count": examples,
                "note": "examples can illustrate but cannot verify prevalence"})
        else:
            result["prevalence"] = "review_required"
    elif is_vague(text):
        result["prevalence"] = "vague_recency_no_mismatch"
    return result
