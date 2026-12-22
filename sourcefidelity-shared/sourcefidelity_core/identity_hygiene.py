"""P2.7 identity hygiene: ISBN checks, arXiv routing and provider consensus."""
from __future__ import annotations

import re

VERSION = "identity-hygiene-v1"
_ARXIV = re.compile(r"(?:arXiv\s*:\s*|arxiv\.org/(?:abs|pdf)/)?"
                    r"((?:\d{4}\.\d{4,5})|(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}))(?:v\d+)?", re.I)


def normalize_isbn(value):
    return re.sub(r"[\s-]", "", str(value or "")).upper()


def valid_isbn(value):
    """Validate an ISBN-10 or ISBN-13 checksum after stripping separators."""
    isbn = normalize_isbn(value)
    if len(isbn) == 10:
        if not re.fullmatch(r"\d{9}[\dX]", isbn):
            return False
        total = sum((10 - index) * (10 if char == "X" else int(char))
                    for index, char in enumerate(isbn))
        return total % 11 == 0
    if len(isbn) == 13:
        if not isbn.isdigit():
            return False
        total = sum((1 if index % 2 == 0 else 3) * int(char)
                    for index, char in enumerate(isbn))
        return total % 10 == 0
    return False


def arxiv_id(text):
    """Extract an arXiv identifier from a title, URL or reference string."""
    match = _ARXIV.search(str(text or ""))
    return match.group(1) if match else ""


def clean_title(title):
    """Remove a trailing/embedded arXiv identifier from a title."""
    value = str(title or "")
    value = re.sub(r"\s*[\[(]?\s*(?:arXiv\s*:\s*)?(?:https?://arxiv\.org/(?:abs|pdf)/)?"
                   r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?"
                   r"\s*[\])]?\s*$", "", value, flags=re.I)
    return value.strip(" .,;:")


def provider_route(identifier):
    """arXiv identifiers route to DataCite; DOIs route to Crossref."""
    text = str(identifier or "")
    if arxiv_id(text) and "arxiv" in text.casefold():
        return "datacite"
    if re.search(r"10\.\d{4,9}/", text):
        return "crossref"
    return ""


def consensus(records):
    """Compare provider records: agree on identity fields or stay distinct."""
    rows = [record for record in records or [] if isinstance(record, dict)]
    if len(rows) < 2:
        return {"status": "insufficient", "disagreements": [],
                "evidence": rows}
    fields = {"title": lambda r: re.sub(r"[^a-z0-9]+", " ", str(
                  (r.get("identity") or r).get("title") or r.get("title") or "").casefold()).strip(),
              "author": lambda r: re.sub(r"[^a-z]+", " ", str(
                  (r.get("identity") or r).get("author") or r.get("author") or "").casefold()).strip(),
              "year": lambda r: str((r.get("identity") or r).get("year") or r.get("year") or "")}
    disagreements = []
    for field, getter in fields.items():
        values = {getter(row) for row in rows if getter(row)}
        if len(values) > 1:
            disagreements.append({"field": field, "values": sorted(values)})
    return {"status": "agree" if not disagreements else "distinct",
            "disagreements": disagreements, "evidence": rows}
