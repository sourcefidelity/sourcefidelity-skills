"""R138/R139 supplied-copy sharing and pre-worker source-binding audit."""
from __future__ import annotations

import re

from .work_identity import normal_title, normal_doi, edition_of
from . import course_urls

VERSION = "source-binding-v1"


def _key(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def work_signature(identity):
    identity = identity or {}
    return {
        "title": normal_title(identity.get("title") or identity.get("container_title") or ""),
        "author": _key(identity.get("author") or ""),
        "year": str(identity.get("year") or "").strip(),
        "doi": normal_doi(identity.get("doi") or identity.get("url") or ""),
    }


def same_work(left, right, allow_year_gap=True):
    """True when two identities describe the same work, respecting edition caveats."""
    a, b = work_signature(left), work_signature(right)
    if a["doi"] and b["doi"]:
        return a["doi"] == b["doi"]
    if not a["title"] or a["title"] != b["title"]:
        return False
    if a["author"] and b["author"]:
        at, bt = a["author"].split(), b["author"].split()
        if at and bt and at[0] != bt[0] and a["author"] != b["author"]:
            return False
    if a["year"] and b["year"]:
        if a["year"] != b["year"]:
            return not allow_year_gap or abs(int(a["year"]) - int(b["year"])) <= 1 if (
                a["year"].isdigit() and b["year"].isdigit()) else False
    return True


def edition_relation(left, right):
    a, b = work_signature(left), work_signature(right)
    if a["year"] and b["year"] and a["year"] != b["year"]:
        return "different_edition"
    ea = edition_of((left or {}).get("edition") or "")
    eb = edition_of((right or {}).get("edition") or "")
    if ea and eb and ea != eb:
        return "different_edition"
    return "same_edition"


def has_copy(record):
    return bool(record.get("extraction") or record.get("open_text")
                or record.get("selected_representation") or record.get("supplied_file"))


def audit_task(task, registry):
    """List task sources with no extraction that have an equivalent supplied copy."""
    works = (registry or {}).get("works", registry or {})
    missed = []
    for rid, source in (task or {}).get("sources", {}).items():
        if not isinstance(source, dict) or has_copy(source):
            continue
        identity = source.get("identity") or {}
        key = source.get("source_key") or ""
        # A course-platform URL may carry the work identity in its filename.
        course = course_urls.parse(source.get("url") or identity.get("url") or "",
                                    context=identity.get("title") or "")
        if course.get("course_platform"):
            guess = {"title": course.get("title_hint") or identity.get("title") or "",
                     "author": course.get("author") or identity.get("author") or "",
                     "year": course.get("year") or identity.get("year") or ""}
            if guess["title"] and not identity.get("title"):
                identity = {**identity, **guess}
        # The source object itself may carry the copy under another registry key.
        candidates = []
        for other_key, record in works.items():
            if not isinstance(record, dict) or not has_copy(record):
                continue
            if other_key == key or record.get("source_key") == key:
                continue
            object_key = record.get("source_object_key")
            if object_key and (object_key == key
                               or object_key == source.get("source_object_key")):
                candidates.append((other_key, record, "same_object_key"))
            elif same_work(identity, record.get("identity") or {}):
                candidates.append((other_key, record,
                                   edition_relation(identity, record.get("identity") or {})))
        if candidates:
            other_key, record, relation = candidates[0]
            missed.append({
                "r_id": rid, "source_key": key, "candidate_key": other_key,
                "edition_relation": relation,
                "course_platform": course.get("course_platform", False),
                "course_url": course.get("url", ""),
                "fallback_source_key": other_key,
                "copy": (record.get("extraction") or record.get("open_text")
                         or record.get("selected_representation") or record.get("supplied_file")),
                "reason": "missed_supplied_copy",
            })
    return missed


def audit(root, paper_id=None):
    """Audit all work tasks (or one paper) against the source registry."""
    import json
    import os
    import pathlib
    root = pathlib.Path(root)
    try:
        registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        registry = {}
    papers = []
    for folder in sorted((root / "_work").glob("P*")):
        if paper_id and folder.name != paper_id:
            continue
        task_path = folder / "task.json"
        try:
            task = json.loads(task_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        missed = audit_task(task, registry)
        papers.append({"paper_id": folder.name, "missed": missed,
                       "count": len(missed)})
    return {"schema": VERSION, "papers": papers,
            "missed": sum(paper["count"] for paper in papers)}
