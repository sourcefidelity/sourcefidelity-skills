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
from sourcefidelity_core import apa_title_case  # noqa: E402

RENDER = os.path.join(HERE, "render_review.py")
WORD_FLOOR = 12
ACCEPTED_HEADINGS = {"references", "reference list", "works cited", "bibliography"}
CANDIDATE_KINDS = ("body-title-roman", "reference-missing-italic-element",
                   "reference-hanging-indent-absent", "reference-heading-wording",
                   "reference-duplicate", "reference-alphabetisation",
                   "citation-ampersand-form", "citation-et-al-form",
                   "citation-initials", "citation-punctuation",
                   "reference-doi-omission", "reference-author-omission",
                   "reference-title-case")


def norm(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def title_variants(value):
    text = str(value or "").strip().strip("“”\"'‘’")
    text = re.sub(r"\s*\([^)]*\d{4}[^)]*\)", "", text)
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


_COMMON_TITLE_WORDS = {
    "it", "her", "him", "his", "she", "he", "they", "them", "we", "us", "you", "me",
    "up", "no", "so", "all", "one", "two", "new", "old", "man", "men", "life",
    "love", "war", "home", "room", "car", "day", "night", "time", "way", "world",
}
_NONWORK_DESCRIPTOR = re.compile(
    r"\b(?:platform|streaming service|service|company|corporation|studio|"
    r"publisher|distributor|website|retailer|store|exhibition|event|convention|"
    r"franchise|brand|film series|book series|media franchise|transmedia|"
    r"spin-off games|comic books?|film versions?)\b", re.I)
_WORK_DESCRIPTOR = re.compile(
    r"\b(?:film|movie|novel|book|game|video game|tabletop|album|episode|"
    r"tv series|television series|animated series|series|documentary|show|"
    r"programme|program|play|musical|comic|manga|expansion)\b", re.I)
_NONWORK_DISCUSSION = re.compile(
    r"(?:\b(?:platform|service|company|corporation|website|retailer|store|"
    r"distributor|exhibition|event|convention)\b|not\s+(?:an?\s+)?(?:analysed\s+)?"
    r"(?:media\s+)?work)", re.I)
_HARD_NONWORK_DISCUSSION = re.compile(
    r"not\s+an?\s+analysed\s+media\s+work|no\s+analysis\s+of\s+the\s+platform|"
    r"distribution\s+platform|platform\s+listings\s+are\s+cited\s+sources|"
    r"service,\s*not\s+an?\s+analysed\s+media\s+work", re.I)
_NONWORK_TITLE_SHAPE = re.compile(
    r"^(?:upcoming|untitled)\b|\b(?:spin-off games|comic books?|film versions?)\s*$|"
    r"\.(?:com|org|net|co\.uk)\b", re.I)


def _descriptor(raw):
    """Non-year parenthetical descriptors from a work string."""
    parts = re.findall(r"\(([^)]*)\)", str(raw or ""))
    return " ".join(part for part in parts
                    if not re.fullmatch(r"\s*(?:19|20)\d{2}\s*", part))


def _title_entries(findings):
    """All inventoried title entries with scope/trust metadata.

    R174/R175: analysed works, passing mentions and legacy work records are
    all scanned. Descriptors such as "(platform)" or "(transmedia franchise)"
    are not individual work titles; unknown passing mentions still need a
    local individual-work cue so a company/person name is not flagged.
    """
    entries = {}
    for key in ("works", "passing_mentions", "works_discussed", "title_mentions"):
        for item in findings.get(key, []) or []:
            if not isinstance(item, dict):
                continue
            raw = next((str(item.get(field) or "") for field in
                        ("title", "work", "name") if item.get(field)), "")
            if not raw:
                continue
            descriptor = _descriptor(raw)
            mention_type = str(item.get("mention_type") or "").casefold()
            analyzed = key == "works" and mention_type != "passing"
            if _NONWORK_DESCRIPTOR.search(descriptor):
                continue
            discussion = str(item.get("discussion") or item.get("reason") or item.get("note") or "")
            if _HARD_NONWORK_DISCUSSION.search(discussion):
                continue
            if (not _WORK_DESCRIPTOR.search(descriptor)
                    and not _WORK_DESCRIPTOR.search(discussion)
                    and _NONWORK_DISCUSSION.search(discussion)):
                continue
            for title in title_variants(raw):
                if len(title) < 2 or _NONWORK_TITLE_SHAPE.search(title):
                    continue
                row = entries.setdefault(title.casefold(), {
                    "title": title, "trusted": False, "work_descriptor": False,
                    "has_year": False})
                row["trusted"] = row["trusted"] or analyzed
                row["work_descriptor"] = row["work_descriptor"] or bool(
                    _WORK_DESCRIPTOR.search(descriptor))
                row["has_year"] = row["has_year"] or bool(
                    re.search(r"\(\s*(?:19|20)\d{2}\b", raw))
    return list(entries.values())


def _works(findings):
    """The inventoried title list (kept for callers/tests)."""
    return [row["title"] for row in _title_entries(findings)]


def _individual_cue(context):
    return bool(re.search(
        r"\b(?:film|movie|novel|book|game|video game|tabletop|album|episode|"
        r"tv series|television series|animated series|series|documentary|show|"
        r"programme|program|play|musical|comic|manga|directed by|starring|"
        r"released|premiered|published|box[ -]?office|soundtrack|screenplay|"
        r"animated)\b|\b(?:19|20)\d{2}\b", str(context or ""), re.I))


_ORG_NAME = re.compile(
    r"\b(?:studios?|pictures|films?|entertainment|corporation|corp\.?|company|"
    r"co\.?|inc\.?|ltd\.?|records|networks?|television|tv|media|publishing|"
    r"press|university|productions?|group|holdings|enterprises|foundation|"
    r"institute|association|agency|platform|service)\s*$", re.I)
_ROLE_AFTER = re.compile(
    r"^\s*(?:,?\s*)?(?:directed|wrote|produced|created|starred|argued|said|says|"
    r"notes|noted|states|stated|reported|explained|founded|leads|runs|is\s+an?\s+"
    r"(?:author|director|scholar|researcher|professor|ceo|founder|actor|actress))\b",
    re.I)
_ROLE_BEFORE = re.compile(
    r"(?:directed\s+by|written\s+by|produced\s+by|according\s+to|by|director|"
    r"author|scholar|researcher|professor|actor|actress|founder|ceo|president|"
    r"chair)\s+(?:the\s+)?$", re.I)


def _nonwork_name_occurrence(entry, text, start, end):
    """Company/person passing mentions are not work titles."""
    if entry.get("trusted"):
        return False
    title = entry["title"]
    if _ORG_NAME.search(title):
        return True
    before = text[max(0, start - 40):start]
    after = text[end:end + 40]
    return bool(_ROLE_BEFORE.search(before) or _ROLE_AFTER.search(after))


def _passing_context_ok(entry, context):
    """Passing mentions need a work cue unless their descriptor says work type."""
    if entry.get("trusted") or entry.get("work_descriptor") or entry.get("has_year"):
        return True
    return _individual_cue(context)

def _franchise_label_occurrence(title, text, start, end):
    """True when the title names the franchise/series rather than a work."""
    tail = text[end:end + 60]
    return bool(re.match(
        r"\s*(?:['’]s\s+)?(?:franchise|series|trilogy|saga|brand|film series|"
        r"movie series|entries|installments?|instalments?)\b", tail, re.I))


def _short_title_context_ok(title, context, following=""):
    """Guard short/common titles against ordinary prose and pronouns."""
    if len(title) >= 5:
        return True
    if title.casefold() in _COMMON_TITLE_WORDS:
        # A common-word title is only credible with a strong work cue and not
        # as a sentence pronoun ("It was released ...").
        if re.match(r"\s+(?:was|is|has|had|would|can|could|will|may|might|did|does|"
                    r"appears|seems|became|went|made|grossed|earned)\b", following, re.I):
            return False
        return bool(re.search(
            r"\b(?:film|movie|novel|book|game|video game|album|documentary|"
            r"directed by|starring|released|premiered|box[ -]?office|soundtrack)\b|"
            r"\(\s*(?:19|20)\d{2}\s*(?:film|movie|novel|game)?\s*\)", context, re.I))
    return bool(re.search(
        r"\b(?:film|movie|novel|book|game|video game|album|documentary|"
        r"directed by|starring|released|premiered|box[ -]?office|soundtrack)\b|"
        r"\b(?:19|20)\d{2}\b", context, re.I))


def _is_heading(text):
    text = norm(text)
    return bool(text) and len(text.split()) <= 8 and not re.search(r"[.!?]$", text)


def dedupe_candidates(candidates):
    """Drop exact duplicate formatting candidates and renumber F IDs."""
    unique, seen = [], set()
    for item in candidates or []:
        key = (item.get("kind"), item.get("paragraph_id"), item.get("span"),
               item.get("text"), item.get("observed"))
        if key in seen:
            continue
        seen.add(key)
        unique.append({**item, "id": f"F{len(unique) + 1}"})
    return unique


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

    def add(kind, paragraph, span, expected, observed, detail="", **extra):
        if kind not in CANDIDATE_KINDS:
            raise ValueError(f"unknown formatting candidate kind: {kind}")
        candidates.append({
            "id": f"F{len(candidates) + 1}", "kind": kind,
            "paragraph_id": paragraph.get("id", ""), "span": span,
            "text": expected, "observed": observed, "detail": detail,
            **extra,
        })

    # Longest titles claim their spans first so "Saw X" is one candidate, not
    # also a short "Saw" hit; short titles still catch standalone occurrences.
    claimed = {}
    entries = sorted(_title_entries(findings), key=lambda row: len(row["title"]), reverse=True)
    for entry in entries:
        title = entry["title"]
        flags = 0 if len(title) < 5 else re.I
        pattern = re.compile(r"(?<!\w)" + re.escape(title) + r"(?!\w)", flags)
        for para in body:
            text = para.get("text", "")
            if para.get("id") == "P1" or _is_heading(text):
                continue
            pid = para.get("id", "")
            for found in pattern.finditer(text):
                if any(a < found.end() and found.start() < b
                       for a, b in claimed.get(pid, [])):
                    continue
                context = text[max(0, found.start() - 120):found.end() + 120]
                if _franchise_label_occurrence(title, text, found.start(), found.end()):
                    continue
                if _nonwork_name_occurrence(entry, text, found.start(), found.end()):
                    continue
                if not _passing_context_ok(entry, context):
                    continue
                if not _short_title_context_ok(title, context,
                                               text[found.end():found.end() + 40]):
                    continue
                if not title_scope.flaggable(title, context):
                    continue
                claimed.setdefault(pid, []).append((found.start(), found.end()))
                italic = _italic_span(para.get("runs", []), found.start(), found.end())
                if italic is False:
                    add("body-title-roman", para, found.group(0), title, "roman",
                        "individual work title in body prose")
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

    finding_references = findings.get("references") or []
    ref_id_by_text = {}
    for ref in finding_references:
        if isinstance(ref, dict):
            ref_id_by_text.setdefault(norm(ref.get("verbatim")).casefold(), []).append(
                ref.get("id", ""))
    ref_proper = set()
    for ref in finding_references:
        if not isinstance(ref, dict):
            continue
        before_year = re.split(r"\((?:19|20)\d{2}", str(ref.get("verbatim") or ""), 1)[0]
        ref_proper |= {word.casefold() for word in re.findall(r"[A-Z][a-z]{2,}", before_year)}
    seen_refs = {}
    ref_texts = []
    for para in refs:
        text = norm(para.get("text"))
        if not text:
            continue
        ref_queue = ref_id_by_text.get(text.casefold(), [])
        ref_id = ref_queue.pop(0) if ref_queue else ""
        key = re.sub(r"\W+", "", text.casefold())
        if key in seen_refs:
            first = seen_refs[key]
            add("reference-duplicate", para, text[:100], first["text"], text[:100],
                f"duplicate reference entry: {first['r_id'] or first['paragraph_id']} "
                f"and {ref_id or para.get('id', '')}",
                related_paragraph_id=first["paragraph_id"],
                r_ids=[first["r_id"], ref_id])
        else:
            seen_refs[key] = {"text": text[:100], "paragraph_id": para.get("id", ""),
                              "r_id": ref_id}
            ref_texts.append((text, para))
        # P1.3: title-case detector for non-film reference entries only.
        try:
            import resolve_dois
            parsed = resolve_dois.parse_reference(text)
            kind = resolve_dois.entry_kind(text, parsed)
        except Exception:  # noqa: BLE001
            parsed, kind = {"title": ""}, ""
        title = str(parsed.get("title") or "")
        if kind in ("article", "book") and title:
            item = apa_title_case.candidate(title, ref_proper)
            if item:
                add(item["kind"], para, title[:120], item["text"], item["observed"],
                    item["detail"])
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

    candidates = dedupe_candidates(candidates)
    works = list(findings.get("works") or []) + list(findings.get("passing_mentions") or [])
    return {"paper_id": paper_id, "available": True, "candidates": candidates,
            "body_checked": bool(works), "findings_works": len(works),
            "title_inventory": _works(findings),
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


def dispose(pid, root, dry_run=False, render=True):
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
    formatting_by_id = {rec.get("id"): rec for rec in existing_formatting
                        if rec.get("id")}
    confirmed = collections.defaultdict(list)
    already = {}
    for item in candidates:
        fid = item.get("id")
        kind = item.get("kind", "")
        if kind in ("body-title-roman", "reference-hanging-indent-absent",
                    "reference-heading-wording"):
            match_kind, container = _existing_semantic_match(
                item, findings, existing_lines, existing_formatting)
            if (match_kind == "formatting"
                    and isinstance(container, dict)
                    and container.get("id") == fid):
                # A previous formatting_apply pass wrote this seed record.
                # Recompute it from the current candidate instead of treating
                # our own output as an existing manual finding.
                match_kind = None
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
        record = {"id": fid, "kind": item.get("kind", ""),
                  "category": "A" if line else "none",
                  "issue_type": line or item.get("kind", ""),
                  "paragraph_id": item.get("paragraph_id", ""),
                  "span": item.get("span", ""),
                  "text": item.get("text", ""), "disposition": disposition}
        if fid in formatting_by_id:
            formatting_by_id[fid].clear()
            formatting_by_id[fid].update(record)
        else:
            formatting.append(record)
            formatting_by_id[fid] = record
    render_status = "skipped"
    if not dry_run:
        artifacts = [str(findings_path)]
        if render:
            artifacts += [os.path.join(root, pid, "review.md"),
                          os.path.join(root, pid, "ledger.md"),
                          os.path.join(root, pid, "summary.json")]

        def mutate():
            artifact_transaction.write_json(str(findings_path), findings)
            if render:
                rendered = render_paper(root, pid)
                if getattr(rendered, "returncode", 1) != 0:
                    detail = (getattr(rendered, "stderr", "") or
                              getattr(rendered, "stdout", "") or "render failed")
                    raise RuntimeError(detail[-300:])

        artifact_transaction.apply(artifacts, mutate)
        render_status = "ok" if render else "deferred"
    return {"paper": pid, "candidates": len(candidates),
            "confirmed": sum(1 for value in dispositions.values()
                             if value.get("disposition") == "confirmed"),
            "rejected": sum(1 for value in dispositions.values()
                            if value.get("disposition") == "rejected"),
            "added": len(additions), "render": render_status}
