"""P1.4 required DOI/author omission candidates from verified metadata."""
from __future__ import annotations

import re

VERSION = "metadata-omissions-v1"
_DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+")
_AUTHOR = re.compile(r"(?:^|[.;]\s*)(?:[A-Z][A-Za-z'’-]+,\s*(?:[A-Z]\.\s*)+|[A-Z][A-Za-z'’-]+\s+[A-Z]\.)")
_CONFLICT = ("conflict", "unresolved", "possible", "unverified", "incomplete",
             "insufficient", "ambiguous")


def _verified(record):
    if not isinstance(record, dict):
        return False
    status = " ".join(str(record.get(field) or "") for field in
                      ("identity_status", "doi_status", "author_status", "status")).casefold()
    if any(word in status for word in _CONFLICT):
        return False
    identity = record.get("identity") or {}
    if status.strip():
        return True
    return record.get("verified") is True or bool(identity.get("doi"))


def candidates(reference, record):
    """Return omission candidates for one reference and its inspected record."""
    reference = reference or {}
    record = record or {}
    if not _verified(record):
        return []
    identity = record.get("identity") or {}
    text = str(reference.get("verbatim") or reference.get("text") or "")
    kind = str(reference.get("work_kind") or record.get("work_kind") or
               identity.get("work_kind") or "").casefold()
    article = kind in ("journal_article", "journal-article", "article", "journal") or bool(
        reference.get("journal") or identity.get("journal"))
    inspected = {"source_key": record.get("source_key", reference.get("source_key", "")),
                 "identity": {key: identity.get(key) for key in
                              ("title", "author", "doi", "year", "journal") if identity.get(key)},
                 "identity_status": record.get("identity_status", ""),
                 "doi_status": record.get("doi_status", ""),
                 "record_sha256": record.get("record_sha256", "")}
    out = []
    has_doi = bool(_DOI.search(text) or reference.get("doi"))
    has_author = bool(_AUTHOR.search(text) or reference.get("author"))
    working_link = bool(reference.get("url") or
                        str(reference.get("link_status") or "").casefold() in
                        ("working", "ok", "live", "confirmed", "reachable"))
    if (article and identity.get("doi") and not has_doi and working_link):
        out.append({"kind": "reference-doi-omission", "text": text[:120],
                    "observed": "no DOI",
                    "detail": "verified registry DOI omitted from a linked reference",
                    "inspected_record": inspected})
    if article and identity.get("author") and not has_author:
        out.append({"kind": "reference-author-omission", "text": text[:120],
                    "observed": "no author",
                    "detail": "verified registry author omitted from journal reference",
                    "inspected_record": inspected})
    return out
