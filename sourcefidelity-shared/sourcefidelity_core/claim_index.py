"""R182 claim index and normalization layer.

One normalized claim representation used by R161/R165/R193/R196 and the R193
prior-claim ledger. Claims with the same entity, predicate, value, date,
polarity and source keys receive the same key; locators and wording do not
create a second claim.
"""
from __future__ import annotations

import re
import unicodedata
from collections import OrderedDict

VERSION = "claim-index-v1"

_MONTHS = {
    "jan": "01", "january": "01", "feb": "02", "february": "02",
    "mar": "03", "march": "03", "apr": "04", "april": "04",
    "may": "05", "jun": "06", "june": "06", "jul": "07", "july": "07",
    "aug": "08", "august": "08", "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10", "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}
_DATE_RE = re.compile(r"\b((?:1[6-9]|20)\d{2})(?:[-/](\d{1,2})(?:[-/](\d{1,2}))?)?\b")
_NUMBER_RE = re.compile(r"(?<=\d),(?=\d{3}\b)")
_PUNCT = re.compile(r"[\"'“”‘’`.,;:!?()\[\]{}<>]+")
_SPACE = re.compile(r"\s+")


def normal_text(value):
    """Casefold, NFKC-normalize and collapse punctuation/whitespace."""
    value = unicodedata.normalize("NFKC", str(value or ""))
    value = value.casefold().replace("—", "-").replace("–", "-")
    value = _PUNCT.sub(" ", value)
    return _SPACE.sub(" ", value).strip()


def normalize_date(value):
    """Return YYYY, YYYY-MM or YYYY-MM-DD where the string supports it."""
    value = str(value or "").strip()
    if not value:
        return ""
    match = _DATE_RE.search(value)
    if match:
        year, month, day = match.group(1), match.group(2), match.group(3)
        if month:
            month = month.zfill(2)
            if not 1 <= int(month) <= 12:
                return year
            if day:
                day = day.zfill(2)
                if not 1 <= int(day) <= 31:
                    return f"{year}-{month}"
                return f"{year}-{month}-{day}"
            return f"{year}-{month}"
        return year
    # "17 January 2025" / "January 17, 2025"
    low = value.casefold()
    year_match = re.search(r"\b((?:1[6-9]|20)\d{2})\b", low)
    if year_match:
        year = year_match.group(1)
        for name, month in _MONTHS.items():
            if re.search(rf"\b{name}\b", low):
                day = re.search(r"\b(\d{1,2})\b", low.replace(year, " "))
                return f"{year}-{month}" + (f"-{day.group(1).zfill(2)}" if day else "")
    return ""


def normalize_value(value):
    value = normal_text(value)
    value = _NUMBER_RE.sub("", value)
    return value


def normalize_claim(claim):
    """Return a normalized claim view; explicit fields win, text is fallback."""
    if not isinstance(claim, dict):
        claim = {"text": str(claim or "")}
    entity = normal_text(claim.get("entity") or "")
    predicate = normal_text(claim.get("predicate") or "")
    value = normalize_value(claim.get("value") or "")
    date = normalize_date(claim.get("date") or "")
    polarity = normal_text(claim.get("polarity") or "positive") or "positive"
    if polarity in ("neg", "negative", "no", "not"):
        polarity = "negative"
    source_keys = sorted({normal_text(key) for key in (claim.get("source_keys") or []) if key})
    text = normal_text(claim.get("text") or "")
    normalized = {
        "claim_id": str(claim.get("claim_id") or claim.get("id") or ""),
        "text": text,
        "entity": entity,
        "predicate": predicate,
        "value": value,
        "date": date,
        "polarity": polarity,
        "source_keys": source_keys,
        "locator": str(claim.get("locator") or ""),
        "confidence": float(claim.get("confidence", 1.0) if claim.get("confidence") is not None else 1.0),
    }
    return normalized


def claim_key(claim, include_source=True):
    """Stable key for duplicate matching.

    Empty entity/predicate/value/date claims fall back to normalized text so
    two unrelated empty records do not collapse together.
    """
    norm = normalize_claim(claim)
    structured = bool(norm["entity"] or norm["predicate"] or norm["value"] or norm["date"])
    parts = [norm["entity"], norm["predicate"], norm["value"], norm["date"], norm["polarity"]]
    if include_source:
        parts.append(",".join(norm["source_keys"]))
    if structured:
        return "struct:" + "|".join(parts)
    return "text:" + norm["text"]


def same_claim(left, right, include_source=True):
    return claim_key(left, include_source=include_source) == claim_key(right, include_source=include_source)


def cluster_claims(claims, include_source=True):
    """Group claims by key, preserving first-seen primary order."""
    groups = OrderedDict()
    for index, claim in enumerate(claims or []):
        norm = normalize_claim(claim)
        key = claim_key(claim, include_source=include_source)
        row = groups.setdefault(key, {
            "key": key,
            "claim_ids": [],
            "primary_id": "",
            "duplicates": [],
            "locators": [],
            "source_keys": norm["source_keys"],
        })
        claim_id = norm["claim_id"] or f"claim-{index + 1}"
        if not row["primary_id"]:
            row["primary_id"] = claim_id
        else:
            row["duplicates"].append(claim_id)
        row["claim_ids"].append(claim_id)
        if norm["locator"] and norm["locator"] not in row["locators"]:
            row["locators"].append(norm["locator"])
    entries = list(groups.values())
    for number, row in enumerate(entries, 1):
        row["cluster_id"] = f"CL-{number:03d}"
    return entries


def build_claim_index(claims, include_source=True):
    entries = cluster_claims(claims, include_source=include_source)
    return {
        "schema": VERSION,
        "claims": len(claims or []),
        "clusters": len(entries),
        "duplicates": sum(len(row["duplicates"]) for row in entries),
        "entries": entries,
    }


def find_matches(claim, index, include_source=True, min_confidence=0.5):
    """Return prior cluster entries matching a claim; low-confidence claims do not match."""
    norm = normalize_claim(claim)
    if norm["confidence"] < min_confidence:
        return []
    key = claim_key(claim, include_source=include_source)
    return [entry for entry in (index or {}).get("entries", []) if entry.get("key") == key]
