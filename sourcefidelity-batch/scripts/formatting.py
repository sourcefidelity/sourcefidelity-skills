#!/usr/bin/env python3
"""Formatting domain for one paper.

    audit(paper_id, root) -> {candidates, counts, available}
    dispose(paper_id, root, dry_run=False) -> {confirmed, rejected, added}

The two CLIs are adapters over this module. Candidate kinds exist once; the
findings write goes through the artifact transaction; DOCX observation and the
renderer stay at the edges.
"""
from __future__ import annotations

import collections
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sourcefidelity-review", "scripts")
SHARED = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sourcefidelity-shared")
for path in (HERE, REVIEW, SHARED):
    if path not in sys.path:
        sys.path.insert(0, path)
import docx_text  # noqa: E402
from sourcefidelity_core import artifact_transaction  # noqa: E402
from sourcefidelity_core import title_scope  # noqa: E402
from sourcefidelity_core import metadata_omissions  # noqa: E402
from sourcefidelity_core import pdf_reference_layout  # noqa: E402

RENDER = os.path.join(HERE, "render_review.py")
WORD_FLOOR = 12
ACCEPTED_HEADINGS = {"references", "reference list", "works cited", "bibliography"}
CANDIDATE_KINDS = ("body-title-roman", "reference-missing-italic-element",
                   "reference-hanging-indent-absent", "reference-heading-wording",
                   "reference-duplicate", "reference-alphabetisation",
                   "citation-ampersand-form", "citation-et-al-form",
                   "citation-initials", "citation-punctuation",
                   "reference-doi-omission", "reference-author-omission")


def norm(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def title_variants(value):
    text = re.sub(r"\s*\([^)]*\d{4}[^)]*\)", "", str(value or ""))
    text = re.sub(r"\s*\([^)]*\)\s*$", "", text).strip(" .,:;")
    if not text:
        return []
    return [text]


def _offsets(runs):
    out, at = [], 0
    for run in runs:
        out.append((at, at + len(run["text"]), run))
        at += len(run["text"])
    return out


def _italic_span(runs, start, end):
    spans = [(a, b, r) for a, b, r in _offsets(runs) if a < end and b > start]
    if not spans:
        return None
    return all(run.get("italic") for _a, _b, run in spans)


def _body_and_refs(data, heading):
    paragraphs = data.get("paragraphs") or []
    idx = None
    for i, para in enumerate(paragraphs):
        if norm(para.get("text")).casefold().rstrip(":") == norm(heading).casefold().rstrip(":"):
            idx = i
            break
    return (paragraphs if idx is None else paragraphs[:idx],
            [] if idx is None else paragraphs[idx + 1:])


def _works(findings):
    """Analysed and passing work titles (R174); scope filtering happens per mention."""
    titles = []
    items = list(findings.get("works", []) or []) + list(findings.get("passing_mentions", []) or [])
    for item in items:
        if not isinstance(item, dict):
            continue
        for key in ("title", "work", "name"):
            if item.get(key):
                titles.extend(title_variants(item[key]))
    return [t for t in dict.fromkeys(titles) if len(t) >= 5]


def _is_heading(text):
    text = norm(text)
    return bool(text) and len(text.split()) <= 8 and not re.search(r"[.!?]$", text)


def audit(paper_id, root):
    work = pathlib.Path(root) / "_work" / paper_id
    paper = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    masked = pathlib.Path(root) / paper_id / "paper-masked.docx"
    path_value = paper.get("path", "")
    path = masked if masked.exists() else (pathlib.Path(path_value) if path_value else None)
    if path is None or not path.exists():
        return {"paper_id": paper_id, "available": False, "candidates": [],
                "counts": {}, "reason": "no DOCX"}
    # DOCX uses paragraph/run data; PDF uses text-native style spans only
    # (never OCR-only style inference). Other formats remain unavailable.
    if path.suffix.casefold() not in (".docx", ".pdf"):
        return {"paper_id": paper_id, "available": False, "candidates": [],
                "counts": {}, "reason": "no DOCX/PDF run data"}
    if path.suffix.casefold() == ".pdf":
        result = pdf_reference_layout.audit(str(path), paper_id)
        result["body_checked"] = False
        return result
    try:
        data = docx_text.build(path)
    except Exception as exc:  # corrupted DOCX; one paper cannot abort the audit
        return {"paper_id": paper_id, "available": False, "candidates": [],
                "counts": {}, "reason": f"unreadable DOCX: {type(exc).__name__}"}
    findings_path = work / "findings.json"
    findings = json.loads(findings_path.read_text(encoding="utf-8")) if findings_path.exists() else {}
    body, refs = _body_and_refs(data, paper.get("reference_heading", "References"))
    candidates = []

    def add(kind, paragraph, span, expected, observed, detail=""):
        if kind not in CANDIDATE_KINDS:
            raise ValueError(f"unknown formatting candidate kind: {kind}")
        candidates.append({
            "id": f"F{len(candidates) + 1}", "kind": kind,
            "paragraph_id": paragraph.get("id", ""), "span": span,
            "text": expected, "observed": observed, "detail": detail,
        })

    for title in _works(findings):
        pattern = re.compile(re.escape(title), re.I)
        for para in body:
            text = para.get("text", "")
            if para.get("id") == "P1" or _is_heading(text):
                continue
            for found in pattern.finditer(text):
                context = text[max(0, found.start() - 120):found.end() + 120]
                if not title_scope.flaggable(title, context):
                    continue
                italic = _italic_span(para.get("runs", []), found.start(), found.end())
                if italic is False:
                    add("body-title-roman", para, found.group(0), title, "roman",
                        "analysed work title in body prose")
                elif italic is None:
                    add("body-title-roman", para, found.group(0), title, "unknown",
                        "no run formatting for the span")

    for para in refs:
        text = norm(para.get("text"))
        if not text or len(text) < 20:
            continue
        runs = para.get("runs", [])
        if runs and not any(run.get("italic") for run in runs):
            add("reference-missing-italic-element", para, text[:120], "italic element", "roman",
                "reference entry has no italic run")
        indent = para.get("indent") or {}
        if "hanging" not in indent:
            add("reference-hanging-indent-absent", para, text[:80], "hanging indent",
                json.dumps(indent or {}), "reference entry has no hanging indent")

    seen_refs = {}
    ref_texts = []
    for para in refs:
        text = norm(para.get("text"))
        if not text:
            continue
        key = re.sub(r"\W+", "", text.casefold())
        if key in seen_refs:
            add("reference-duplicate", para, text[:100], seen_refs[key], text[:100],
                "duplicate reference entry")
        else:
            seen_refs[key] = text[:100]
            ref_texts.append((text, para))
    for index in range(1, len(ref_texts)):
        if ref_texts[index][0].casefold() < ref_texts[index - 1][0].casefold():
            add("reference-alphabetisation", ref_texts[index][1],
                ref_texts[index][0][:100], "alphabetical order",
                ref_texts[index - 1][0][:100], "reference list is not alphabetised")
    try:
        registry = json.loads((pathlib.Path(root) / "source_registry.json").read_text(
            encoding="utf-8")).get("works", {})
    except (OSError, ValueError):
        registry = {}
    for para in refs:
        text = norm(para.get("text"))
        if not text:
            continue
        source_key = para.get("source_key") or ""
        record = registry.get(source_key) or {}
        if not record:
            record = next((rec for rec in registry.values()
                           if norm(rec.get("identity", {}).get("verbatim", "")) == text), {})
        for item in metadata_omissions.candidates(
                {"verbatim": text, "source_key": source_key,
                 "work_kind": para.get("work_kind") or record.get("work_kind", ""),
                 "url": para.get("url") or "",
                 "link_status": para.get("link_status") or ""}, record):
            candidates.append({
                "id": f"F{len(candidates) + 1}", "kind": item["kind"],
                "paragraph_id": para.get("id", ""), "span": text[:120],
                "text": item["text"], "observed": item["observed"],
                "detail": item["detail"], "inspected_record": item["inspected_record"],
            })
    cite_path = work / "candidates.json"
    if cite_path.exists():
        citations = (json.loads(cite_path.read_text(encoding="utf-8")) or {}).get("citations") or []
        for citation in citations:
            marker = norm(citation.get("marker", ""))
            if re.search(r"\([^)]*\b(?:and|&)\b[^)]*\d{4}", marker):
                if " and " in marker:
                    add("citation-ampersand-form", {"id": citation.get("paragraph_id", "")},
                        marker, "&", "and", "parenthetical citation uses 'and'")
            if re.search(r"\bet\.?\s+al\b", marker, re.I) and not re.search(r"\bet\. al\.", marker):
                add("citation-et-al-form", {"id": citation.get("paragraph_id", "")},
                    marker, "et al.", marker, "et al. form incomplete")
            if re.search(r"\([A-Z]\.\s*[A-Z]?[a-z]+", marker):
                add("citation-initials", {"id": citation.get("paragraph_id", "")},
                    marker, "surname only", marker, "initial inside in-text citation")
            if re.search(r"\s+[.,;:]\s*\)", marker):
                add("citation-punctuation", {"id": citation.get("paragraph_id", "")},
                    marker, "clean punctuation", marker, "stray punctuation before closing parenthesis")

    heading = paper.get("reference_heading", "")
    if heading and norm(heading).casefold().rstrip(":") not in ACCEPTED_HEADINGS:
        add("reference-heading-wording", {"id": "HEAD", "text": heading}, heading,
            "References", heading, "non-standard reference heading")

    works = list(findings.get("works") or []) + list(findings.get("passing_mentions") or [])
    return {"paper_id": paper_id, "available": True, "candidates": candidates,
            "body_checked": bool(works), "findings_works": len(works),
            "counts": {"candidates": len(candidates),
                       "body_title_roman": sum(1 for c in candidates if c["kind"] == "body-title-roman"),
                       "reference": sum(1 for c in candidates if c["kind"].startswith("reference"))}}



def block_path(root, pid):
    return pathlib.Path(root) / "_work" / pid / "formatting.json"


def read_block(root, pid):
    """Read and validate one paper's formatting candidate block."""
    try:
        block = json.loads(block_path(root, pid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(block, dict):
        return {}
    block["candidates"] = [item for item in block.get("candidates") or []
                           if isinstance(item, dict)
                           and item.get("kind") in CANDIDATE_KINDS]
    return block


def write_block(root, pid, block):
    work = pathlib.Path(root) / "_work" / pid
    work.mkdir(parents=True, exist_ok=True)
    block_path(root, pid).write_text(
        json.dumps(block, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return block


def write_audit(root, pid, block):
    """Write the audit block for one paper under _work."""
    return write_block(root, pid, block)


def _paragraph_words(root, pid):
    path = pathlib.Path(root) / "_work" / pid / "candidates.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {p.get("id"): len(re.findall(r"\S+", p.get("text", "")))
            for p in data.get("paragraphs", []) or []}


def render_paper(root, pid):
    """Render the paper after the findings write; return the process result."""
    return subprocess.run([sys.executable, "-I", RENDER, "--batch", root, "--paper", pid,
                           "--inventory", os.path.join(root, pid, "inventory.json"),
                           "--findings", os.path.join(root, "_work", pid, "findings.json"),
                           "--strict-inventory", "--require-gate"],
                          check=False, capture_output=True, text=True)


def _semantic_text(value):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold())).strip()


def _existing_semantic_match(item, findings, existing_lines, existing_formatting):
    """Return (kind, container) for a semantically equivalent existing finding."""
    text = _semantic_text(item.get("text", ""))
    if not text:
        return None, None
    for rec in existing_formatting:
        kind_ok = rec.get("kind") == item.get("kind") or not rec.get("kind")
        if (kind_ok and _semantic_text(rec.get("text")) == text
                and rec.get("paragraph_id") == item.get("paragraph_id")):
            return "formatting", rec
    for line in existing_lines:
        if text in _semantic_text(line):
            return "summary", line
    for container in (findings.get("occurrences") or []) + (findings.get("references") or []):
        if not isinstance(container, dict):
            continue
        for field in ("academic_practice", "apa"):
            values = container.get(field) or []
            if isinstance(values, str):
                values = [values]
            for issue in values:
                if text in _semantic_text(issue):
                    return "issue", container
    return None, None


def dispose(pid, root, dry_run=False):
    work = pathlib.Path(root) / "_work" / pid
    block = read_block(root, pid)
    candidates = block.get("candidates") or []
    if not candidates:
        return {"paper": pid, "candidates": 0}
    findings_path = work / "findings.json"
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    words = _paragraph_words(root, pid)
    dispositions = findings.setdefault("formatting_dispositions", {})
    summary = findings.setdefault("summary", {})
    existing_lines = list(summary.get("category_a") or [])
    formatting = findings.setdefault("formatting", [])
    existing_formatting = [rec for rec in formatting if isinstance(rec, dict)]
    confirmed = collections.defaultdict(list)
    already = {}
    for item in candidates:
        fid = item.get("id")
        kind = item.get("kind", "")
        if kind in ("body-title-roman", "reference-hanging-indent-absent",
                    "reference-heading-wording"):
            match_kind, container = _existing_semantic_match(
                item, findings, existing_lines, existing_formatting)
            if match_kind:
                already[fid] = (match_kind, container)
    for item in candidates:
        fid = item.get("id")
        kind = item.get("kind", "")
        if fid in already:
            match_kind, container = already[fid]
            if match_kind == "formatting":
                dispositions[fid] = {
                    "disposition": "merged_into", "merged_into": container.get("id", ""),
                    "reason": "equivalent formatting finding already recorded"}
                locators = container.setdefault("locators", [])
                if item.get("paragraph_id") and item["paragraph_id"] not in locators:
                    locators.append(item["paragraph_id"])
            else:
                dispositions[fid] = {
                    "disposition": "already_reported", "category": "A",
                    "reason": "equivalent formatting finding already reported"}
            continue
        if kind == "body-title-roman":
            if item.get("paragraph_id") == "P1":
                dispositions[fid] = {"disposition": "rejected",
                                     "reason": "title page, not running prose"}
            elif words.get(item.get("paragraph_id"), 0) >= WORD_FLOOR:
                dispositions[fid] = {"disposition": "confirmed", "category": "A",
                                     "reason": "analysed title in body prose is roman"}
                confirmed[("title", item.get("text", ""))].append(item.get("paragraph_id", ""))
            else:
                dispositions[fid] = {"disposition": "rejected",
                                     "reason": "title page or heading, not running prose"}
        elif kind == "reference-hanging-indent-absent":
            dispositions[fid] = {"disposition": "confirmed", "category": "A",
                                 "reason": "reference entry has no hanging indent"}
            confirmed[("indent", "")].append(item.get("paragraph_id", ""))
        elif kind == "reference-heading-wording":
            dispositions[fid] = {"disposition": "confirmed", "category": "A",
                                 "reason": "non-standard reference heading"}
            confirmed[("heading", item.get("text", ""))].append("")
        else:
            dispositions[fid] = {"disposition": "rejected",
                                 "reason": "element-level review required; not confirmed deterministically"}
    existing = list(summary.get("category_a") or [])
    additions = []
    lines_by_key = {}
    for (kind, text), paragraphs in confirmed.items():
        if kind == "title":
            where = ", ".join(sorted(set(paragraphs)))
            line = f"Body title not italicised: “{text}” ({where})"
        elif kind == "indent":
            where = ", ".join(sorted(set(paragraphs)))
            line = f"Reference entries lack a hanging indent ({where})"
        else:
            line = f"Reference heading wording: “{text}”"
        lines_by_key[(kind, text)] = line
        additions.append(line)
    for line in additions:
        if line not in existing:
            existing.append(line)
    summary["category_a"] = existing
    for item in candidates:
        fid = item.get("id")
        if fid in already:
            continue
        disposition = dispositions.get(fid, {})
        line = ""
        if item.get("kind") == "body-title-roman" and disposition.get("category") == "A":
            line = lines_by_key.get(("title", item.get("text", "")), "")
        elif item.get("kind") == "reference-hanging-indent-absent" and disposition.get("category") == "A":
            line = lines_by_key.get(("indent", ""), "")
        elif item.get("kind") == "reference-heading-wording" and disposition.get("category") == "A":
            line = lines_by_key.get(("heading", item.get("text", "")), "")
        formatting.append({"id": fid, "kind": item.get("kind", ""),
                           "category": "A" if line else "none",
                           "issue_type": line or item.get("kind", ""),
                           "paragraph_id": item.get("paragraph_id", ""),
                           "text": item.get("text", ""), "disposition": disposition})
    render_status = "skipped"
    if not dry_run:
        artifacts = [str(findings_path),
                     os.path.join(root, pid, "review.md"),
                     os.path.join(root, pid, "ledger.md"),
                     os.path.join(root, pid, "summary.json")]

        def mutate():
            artifact_transaction.write_json(str(findings_path), findings)
            rendered = render_paper(root, pid)
            if getattr(rendered, "returncode", 1) != 0:
                detail = (getattr(rendered, "stderr", "") or
                          getattr(rendered, "stdout", "") or "render failed")
                raise RuntimeError(detail[-300:])

        artifact_transaction.apply(artifacts, mutate)
        render_status = "ok"
    return {"paper": pid, "candidates": len(candidates),
            "confirmed": sum(1 for value in dispositions.values()
                             if value.get("disposition") == "confirmed"),
            "rejected": sum(1 for value in dispositions.values()
                            if value.get("disposition") == "rejected"),
            "added": len(additions), "render": render_status}


