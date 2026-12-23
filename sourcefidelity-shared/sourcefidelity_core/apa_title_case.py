"""P1.3 reference title-case candidate with proper-noun abstention."""
from __future__ import annotations

import re

VERSION = "apa-title-case-v1"
DEFAULT_PROPER = {
    "american", "british", "chinese", "english", "european", "french", "german",
    "roman", "greek", "christian", "jewish", "african", "asian", "hollywood",
    "disney", "marvel", "internet", "world", "war", "united", "states",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
}


def is_title_case(title, proper_nouns=()):
    """True when a reference title uses title case beyond proper nouns."""
    words = re.findall(r"[A-Za-z][A-Za-z'’\-]*", str(title or ""))
    if len(words) < 4:
        return False
    proper = {str(word).casefold() for word in proper_nouns}
    proper |= DEFAULT_PROPER
    stop = {"a", "an", "and", "at", "by", "for", "from", "in", "of", "on", "or",
            "the", "to", "with", "as", "is"}
    eligible = [word for word in words[1:] if word.casefold() not in proper
                and word.casefold() not in stop]
    if len(eligible) < 3:
        return False
    capitalised = [word for word in eligible if word[:1].isupper()]
    return len(capitalised) >= 3 and len(capitalised) / len(eligible) >= 0.6


def candidate(title, proper_nouns=()):
    if not is_title_case(title, proper_nouns):
        return None
    return {"kind": "reference-title-case", "text": "sentence case title",
            "observed": title, "detail": "reference title uses title case beyond proper nouns"}
