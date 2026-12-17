"""R148 PDF extraction completeness audit."""
from __future__ import annotations

import csv
import json
import os
import re

VERSION = "pdf-completeness-v1"
PAGE_MARK = re.compile(r"^=== PDF p(\d+) \| printed p([^|]*)\|", re.M)


def audit(extraction_dir, pdf_path=None):
    """Audit an extraction directory for missing/empty pages or truncated text."""
    extraction_dir = str(extraction_dir)
    text_path = os.path.join(extraction_dir, "text.txt")
    pages_path = os.path.join(extraction_dir, "pages.csv")
    meta_path = os.path.join(extraction_dir, "meta.json")
    try:
        text = open(text_path, encoding="utf-8", errors="replace").read()
    except OSError:
        text = ""
    marks = [int(match.group(1)) for match in PAGE_MARK.finditer(text)]
    marks_set = set(marks)
    rows = []
    try:
        with open(pages_path, encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    except OSError:
        rows = []
    try:
        meta = json.loads(open(meta_path, encoding="utf-8").read())
    except (OSError, ValueError):
        meta = {}
    expected = int(meta.get("page_count") or len(rows) or (max(marks) if marks else 0))
    empty_pages = [int(row.get("pdf_page") or 0) for row in rows
                   if not str(row.get("chars") or "").strip()
                   or int(str(row.get("chars") or "0").strip() or 0) <= 0]
    if not rows:
        empty_pages = sorted(set(range(1, expected + 1)) - marks_set)
    expected_range = set(range(1, expected + 1))
    row_pages = {int(row.get("pdf_page") or 0) for row in rows}
    missing_pages = sorted((expected_range - marks_set) |
                           ((expected_range - row_pages) if rows else set()))
    duplicate_pages = sorted({page for page in marks if marks.count(page) > 1})
    actual_pdf_pages = None
    if pdf_path:
        try:
            from pypdf import PdfReader
            actual_pdf_pages = len(PdfReader(pdf_path).pages)
        except Exception:
            actual_pdf_pages = None
    if actual_pdf_pages is not None and actual_pdf_pages > expected:
        missing_pages = sorted(set(missing_pages) | set(range(expected + 1, actual_pdf_pages + 1)))
        expected = actual_pdf_pages
    gaps = []
    if missing_pages:
        gaps.append(f"{len(missing_pages)} page(s) missing from extraction text")
    if empty_pages:
        gaps.append(f"{len(empty_pages)} page(s) have no extracted characters")
    if duplicate_pages:
        gaps.append(f"duplicate page marker(s): {duplicate_pages}")
    if not text.strip():
        gaps.append("extraction text is empty")
    if not gaps:
        status = "complete"
    elif marks and (len(missing_pages) + len(empty_pages)) < max(1, expected):
        status = "partial"
    else:
        status = "incomplete"
    return {
        "schema": VERSION,
        "status": status,
        "expected_pages": expected,
        "actual_pdf_pages": actual_pdf_pages,
        "page_rows": len(rows),
        "markers": len(marks),
        "coverage": round(len(marks_set & set(range(1, expected + 1))) / max(1, expected), 3),
        "missing_pages": missing_pages,
        "empty_pages": empty_pages,
        "duplicate_pages": duplicate_pages,
        "chars": len(text),
        "gaps": gaps,
    }
