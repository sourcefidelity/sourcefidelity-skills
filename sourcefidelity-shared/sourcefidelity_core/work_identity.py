"""R183 work-identity and alias contract.

One work object for citation keys, aliases, supplied copies and extraction.
Edition-sensitive matching keeps a different edition visible instead of
silently merging it with another copy.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from .contracts import WorkIdentity, WORK_IDENTITY_VERSION

VERSION = "work-identity-v1"

_DOI = re.compile(r"10\.\d{4,9}/[^\s\"'<>]+", re.I)
_SPACE = re.compile(r"\s+")
_PUNCT = re.compile(r"[^a-z0-9]+")
_EDITION = re.compile(
    r"\b(\d+\s*(?:st|nd|rd|th)\s+ed(?:ition)?|rev(?:ised)?\s+ed(?:ition)?|"
    r"second\s+edition|first\s+edition|new\s+edition|paperback|hardback|ebook|"
    r"online\s+first|preprint|reprint)\b", re.I)
_CONTENT_TYPE = re.compile(
    r"\b(article|journal|book|chapter|report|thesis|conference|web|webpage|"
    r"news|magazine|press\s+release|prospectus|filing)\b", re.I)


def normal_doi(value):
    value = str(value or "").strip()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.I)
    match = _DOI.search(value)
    return match.group(0).rstrip(".,;:)").lower() if match else ""


def normal_title(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    value = _PUNCT.sub(" ", value)
    return _SPACE.sub(" ", value).strip()


def edition_of(value):
    match = _EDITION.search(str(value or ""))
    return _SPACE.sub(" ", match.group(0).casefold()).strip() if match else ""


def content_type_of(value):
    match = _CONTENT_TYPE.search(str(value or ""))
    return _SPACE.sub(" ", match.group(0).casefold()).strip() if match else ""


def title_author_year(title, author="", year=""):
    """Stable key for works without a DOI: normalized title + first author + year."""
    author_key = _PUNCT.sub(" ", str(author or "").casefold()).split()
    first = author_key[-1] if author_key else ""
    material = "|".join((normal_title(title), first, str(year or "").strip()))
    digest = hashlib.sha1(material.encode("utf-8")).hexdigest()[:12]
    return f"work:{digest}"


def build_work_identity(citation_keys=None, *, doi="", title="", author="", year="",
                        aliases=None, edition_relation="", supplied_copies=None,
                        extraction=None, provenance=None, content_type="",
                        edition=""):
    """Build one canonical work record; DOI wins over title/author/year identity."""
    doi_key = normal_doi(doi)
    if doi_key:
        work_id = f"doi:{doi_key}"
    elif title:
        work_id = title_author_year(title, author, year)
    else:
        keys = sorted({str(key) for key in (citation_keys or []) if key})
        if not keys:
            raise ValueError("work identity needs a DOI, title or citation key")
        work_id = "key:" + hashlib.sha1("|".join(keys).encode("utf-8")).hexdigest()[:12]
    relation = edition_relation or ("different_edition" if edition_of(edition) and edition_of(edition) not in ("", "first edition") else "")
    identity = WorkIdentity(
        work_id=work_id,
        citation_keys=sorted({str(key) for key in (citation_keys or []) if key}),
        aliases=sorted({str(alias) for alias in (aliases or []) if alias}),
        edition_relation=relation,
        supplied_copies=list(supplied_copies or []),
        extraction=dict(extraction or {}),
        provenance={"content_type": content_type or content_type_of(title),
                    "edition": edition or edition_of(title),
                    **dict(provenance or {})},
    ).as_dict()
    identity["doi"] = doi_key
    identity["normalized_title"] = normal_title(title)
    identity["year"] = str(year or "")
    identity["author"] = str(author or "")
    return identity


def merge_work_identities(left, right):
    """Merge two compatible records; conflicting DOIs never merge silently."""
    left_doi, right_doi = normal_doi(left.get("doi")), normal_doi(right.get("doi"))
    if left_doi and right_doi and left_doi != right_doi:
        return {
            "merged": False,
            "conflict": "different_doi",
            "left": left.get("work_id"),
            "right": right.get("work_id"),
        }
    left_edition = left.get("provenance", {}).get("edition") or ""
    right_edition = right.get("provenance", {}).get("edition") or ""
    if left_edition and right_edition and left_edition != right_edition:
        return {
            "merged": False,
            "conflict": "different_edition",
            "left": left.get("work_id"),
            "right": right.get("work_id"),
        }
    work_id = left.get("work_id") or right.get("work_id")
    merged = dict(left)
    merged.update({
        "schema": WORK_IDENTITY_VERSION,
        "work_id": work_id,
        "citation_keys": sorted(set(left.get("citation_keys", [])) | set(right.get("citation_keys", []))),
        "aliases": sorted(set(left.get("aliases", [])) | set(right.get("aliases", []))),
        "supplied_copies": list(left.get("supplied_copies", [])) + list(right.get("supplied_copies", [])),
        "work_ids": sorted({x for x in (left.get("work_id"), right.get("work_id")) if x}),
    })
    return {"merged": True, "work_id": work_id, "identity": merged}


def citation_map(identities):
    """Map every citation key and alias to one work id."""
    mapping = {}
    for identity in identities or []:
        work_id = identity.get("work_id")
        if not work_id:
            continue
        for key in identity.get("citation_keys", []) + identity.get("aliases", []):
            mapping.setdefault(str(key), work_id)
    return mapping
