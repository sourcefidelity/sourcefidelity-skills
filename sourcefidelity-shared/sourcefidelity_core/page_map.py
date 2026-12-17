#!/usr/bin/env python3
"""Page-level text extraction and printed-folio mapping for a PDF.

Use: python3 -I page_map.py PDF [--json OUT]

Returns per-page text, character counts and any printed folio visible on the
page (arabic or roman). The folio is read from the first/last non-empty lines,
never assumed from the PDF index. `infer_offset` reports a constant offset only
when the folios support one; otherwise it stays null and pages keep their own
folio where found.

This module is read-only: it never writes into the PDF or its directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

try:
    from . import script_detect
except ImportError:  # direct script use
    import script_detect


# Windows pipes stdout through the ANSI code page, which cannot encode CJK
# paths, names or quoted passages; emit UTF-8 so a redirected run cannot fail.
def _utf8_streams():
    """Reconfigure stdout/stderr to UTF-8 where the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_streams()


ARABIC_RE = re.compile(r"^\s*(\d{1,4})\s*$")
ARABIC_LEAD_RE = re.compile(r"^\s*(\d{1,4})\s+\S")
ARABIC_TRAIL_RE = re.compile(r"\S\s+(\d{1,4})\s*$")
ARABIC_COPY_RE = re.compile(r"^\s*(\d{1,4})\s*©")
ROMAN_RE = re.compile(r"^\s*([ivxlcdm]{1,7})\s*$", re.I)
ROMAN_LEAD_RE = re.compile(r"^\s*([ivxlcdm]{1,7})\s+\S", re.I)
ROMAN_TRAIL_RE = re.compile(r"\S\s+([ivxlcdm]{1,7})\s*$", re.I)
ROMAN_VALUE = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def roman_to_int(text):
    total = 0
    prev = 0
    for ch in reversed(text.lower()):
        val = ROMAN_VALUE.get(ch, 0)
        if val == 0:
            return None
        total += -val if val < prev else val
        prev = max(prev, val)
    return total or None


def folio_from_lines(lines):
    """Return (folio_string, kind, value) for a visible folio, else (None, None, None).

    Only the lines handed in are inspected (the page's first six and last four),
    so a number in the body is not mistaken for a folio. Running heads such as
    "500 Media, Culture and Society" or "Introduction 21" are accepted. A
    chapter-opening line "37© The Author(s)..." carries the folio before the
    copyright symbol.
    """
    if lines:
        first = lines[0].strip()
        match = ARABIC_COPY_RE.match(first)
        if match:
            return match.group(1), "arabic", int(match.group(1))
    for line in lines:
        stripped = line.strip()
        if not stripped or len(stripped) > 12:
            continue
        m = ARABIC_RE.match(stripped)
        if m:
            return stripped, "arabic", int(m.group(1))
        m = ROMAN_RE.match(stripped)
        if m and len(stripped) > 1:
            value = roman_to_int(m.group(1))
            if value:
                return stripped.lower(), "roman", value
    for line in lines:
        stripped = line.strip()
        if not stripped or len(stripped) > 90:
            continue
        # A running head can carry the chapter number at the start and the
        # printed folio at the end ("1 Introduction ... 25"). Prefer the
        # trailing number; an even-page head ("24 V. Calder") has only the
        # leading number, which the next test catches.
        for regex, kind in ((ARABIC_TRAIL_RE, "arabic"), (ARABIC_LEAD_RE, "arabic")):
            m = regex.search(stripped)
            if m:
                return m.group(1), kind, int(m.group(1))
        for regex, kind in ((ROMAN_TRAIL_RE, "roman"), (ROMAN_LEAD_RE, "roman")):
            m = regex.search(stripped)
            if m and len(m.group(1)) > 1:
                value = roman_to_int(m.group(1))
                if value:
                    return m.group(1).lower(), kind, value
    return None, None, None


def page_lines(text):
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _pymupdf_texts(path):
    """Optional native text from PyMuPDF; empty when unavailable or unreadable."""
    try:
        import pymupdf
    except ImportError:
        return []
    try:
        document = pymupdf.open(path)
        try:
            return [page.get_text() or "" for page in document]
        finally:
            document.close()
    except Exception:
        return []


def _choose_text(pypdf_text, pymupdf_text):
    """Prefer a CJK-capable extraction when pypdf returns Latin/garbled text."""
    if not pymupdf_text:
        return pypdf_text, "pypdf"
    pypdf_language = script_detect.detect(pypdf_text)["language"]
    alt_language = script_detect.detect(pymupdf_text)["language"]
    native_scripts = ("zh", "ja", "ko", "cyrillic", "arabic", "hebrew",
                      "devanagari", "thai")
    if alt_language in native_scripts and pypdf_language not in native_scripts:
        return pymupdf_text, "pymupdf"
    return pypdf_text, "pypdf"


def read_pages(path):
    """Return page text and folios, preferring a CJK-capable extraction.

    pypdf is the required path. When PyMuPDF is available it supplies text for
    pages where pypdf fails (AES PDFs) or returns Latin/garbled text for a CJK
    page; folio detection and page counts stay identical.
    """
    source_texts = []
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        source_texts = [page.extract_text() or "" for page in reader.pages]
    except Exception:
        source_texts = []
    alternatives = _pymupdf_texts(path)
    if not source_texts and not alternatives:
        raise ValueError("no PDF text extraction path available")
    if not source_texts:
        source_texts = alternatives
        alternatives = []
    pages = []
    for index, pypdf_text in enumerate(source_texts, 1):
        alt = alternatives[index - 1] if index - 1 < len(alternatives) else ""
        text, extractor = _choose_text(pypdf_text, alt)
        lines = page_lines(text)
        head = lines[:6]
        tail = lines[-4:] if len(lines) > 4 else lines
        folio, kind, value = folio_from_lines(head + tail)
        words = len(re.findall(r"\S+", text))
        native = script_detect.native_usable(text)
        pages.append({
            "pdf_page": index,
            "text": text,
            "chars": len(text.strip()),
            "words": words,
            "native_usable": native,
            "language": script_detect.detect(text)["language"],
            "source": "native" if native else "none",
            "confidence": 1.0 if native else 0.0,
            "extractor": extractor,
            "folio": folio,
            "folio_kind": kind,
            "folio_value": value,
        })
    return pages


def infer_offset(pages):
    """Return {arabic_offset, coverage, corroborated, method} for an offset.

    Coverage is the share of observed arabic folios that agree with the mode.
    One observation agrees with itself, so corroboration needs at least two.
    """
    deltas = {}
    for page in pages:
        if page.get("folio_kind") == "arabic" and page.get("folio_value"):
            delta = page["pdf_page"] - page["folio_value"]
            deltas[delta] = deltas.get(delta, 0) + 1
    total = sum(deltas.values())
    if not total:
        return {"arabic_offset": None, "coverage": 0.0, "observed": 0,
                "corroborated": False, "method": "no arabic folios"}
    delta, count = max(deltas.items(), key=lambda kv: kv[1])
    corroborated = count >= 2 and count / total >= 0.8
    return {
        "arabic_offset": delta,
        "coverage": round(count / total, 3),
        "observed": total,
        "corroborated": corroborated,
        "method": f"mode of pdf_page - folio over {total} folios",
        "deltas": dict(sorted(deltas.items())),
    }


def folio_validation(pages):
    """Check observed arabic folios against PDF page order (R195).

    Duplicate, non-monotonic or inconsistent page/folio deltas mean the OCR /
    extracted folios are unreliable; outcomes should not be used to conclude
    that a cited page range is absent.
    """
    observed = [(int(page.get("pdf_page") or 0), int(page.get("folio_value") or 0))
                for page in (pages or [])
                if page.get("folio_kind") == "arabic" and page.get("folio_value")]
    reasons = []
    values = [value for _, value in observed]
    if len(values) != len(set(values)):
        reasons.append("duplicate_folios")
    if any(b <= a for a, b in zip(values, values[1:])):
        reasons.append("non_monotonic_folios")
    deltas = [pdf - value for pdf, value in observed]
    if len(deltas) >= 2:
        counts = {}
        for delta in deltas:
            counts[delta] = counts.get(delta, 0) + 1
        mode = max(counts, key=counts.get)
        if any(abs(delta - mode) > 5 for delta in deltas):
            reasons.append("inconsistent_page_folio_deltas")
    return {
        "status": "unreliable" if reasons else "ok",
        "reasons": reasons,
        "observed": len(observed),
        "folios": values,
    }


def assign_printed(pages, offset, validation=None):
    """Label each page's printed number and where it came from.

    A folio visible on the page always wins. An inferred number is written only
    when the offset is corroborated; ambiguous pages stay explicitly unmapped.
    """
    reliable = bool(offset.get("corroborated")) and offset.get("arabic_offset") is not None
    shift = offset.get("arabic_offset") or 0
    validation = validation or folio_validation(pages)
    if validation.get("status") == "unreliable":
        reliable = reliable and bool(offset.get("corroborated"))
    for page in pages:
        has_folio = bool(page.get("folio")) and page.get("folio_kind") in ("arabic", "roman")
        page["folio_rejected"] = validation.get("status") == "unreliable"
        if validation.get("status") == "unreliable":
            if reliable:
                candidate = page["pdf_page"] - shift
                page["printed"] = str(candidate) if candidate >= 1 else ""
                page["printed_source"] = "inferred" if page["printed"] else "unmapped"
            else:
                page["printed"] = ""
                page["printed_source"] = "unmapped"
        elif has_folio:
            page["printed"] = page["folio"]
            page["printed_source"] = "observed"
        elif reliable:
            candidate = page["pdf_page"] - shift
            page["printed"] = str(candidate) if candidate >= 1 else ""
            page["printed_source"] = "inferred" if page["printed"] else "unmapped"
        else:
            page["printed"] = ""
            page["printed_source"] = "unmapped"
    return pages


def build(path):
    pages = read_pages(path)
    offset = infer_offset(pages)
    validation = folio_validation(pages)
    assign_printed(pages, offset, validation)
    return {
        "pdf": path,
        "sha256": sha256_file(path),
        "page_count": len(pages),
        "offset": offset,
        "page_map_status": validation["status"],
        "folio_validation": validation,
        "pages": pages,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pdf")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    data = build(args.pdf)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(text)
        print(f"wrote {args.json} ({data['page_count']} pages; offset {data['offset']})")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
