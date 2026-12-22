"""P2.4 PDF reference-layout evidence from text-native spans only."""
from __future__ import annotations

import re

VERSION = "pdf-reference-layout-v1"
_HEADING = re.compile(r"^\s*(references|reference list|works cited|bibliography)\s*$", re.I)
_ENTRY_START = re.compile(r"^\s*(?:[A-Z][A-Za-z'’\-]+,\s+[A-Z]\.|\(?\d{4}\)?\.)")

def _italic(span):
    flags = int(span.get("flags") or 0)
    font = str(span.get("font") or "").casefold()
    return bool(flags & 2) or "italic" in font or "oblique" in font


def audit_pages(pages, paper_id=""):
    """Inspect page span records and return formatting candidates for references."""
    lines = []
    for page in pages or []:
        for line in page.get("lines") or []:
            spans = [span for span in line.get("spans") or [] if str(span.get("text") or "").strip()]
            text = "".join(str(span.get("text") or "") for span in spans).strip()
            if not text or not spans:
                continue
            first = spans[0].get("bbox") or [0, 0, 0, 0]
            lines.append({"text": text, "spans": spans, "x0": float(first[0]),
                          "y0": float(first[1])})
    heading_index = None
    for index, line in enumerate(lines):
        if _HEADING.match(line["text"]):
            heading_index = index
            break
    if heading_index is None:
        return {"paper_id": paper_id, "available": False, "candidates": [],
                "reason": "no references heading found in text-native spans",
                "counts": {"candidates": 0}}
    entries, current = [], []
    for line in lines[heading_index + 1:]:
        if _ENTRY_START.match(line["text"]) and current:
            entries.append(current)
            current = []
        current.append(line)
    if current:
        entries.append(current)
    candidates = []
    for entry in entries:
        text = " ".join(line["text"] for line in entry).strip()
        if len(text) < 20:
            continue
        spans = [span for line in entry for span in line["spans"]]
        if not any(_italic(span) for span in spans):
            candidates.append({
                "kind": "reference-missing-italic-element",
                "paragraph_id": f"PDF-REF-{len(candidates) + 1}",
                "span": text[:120], "text": "italic element", "observed": "roman",
                "detail": "no italic span found in text-native PDF reference entry"})
        if len(entry) >= 2:
            first_x = entry[0]["x0"]
            continuation = min(line["x0"] for line in entry[1:])
            if continuation - first_x < 5:
                candidates.append({
                    "kind": "reference-hanging-indent-absent",
                    "paragraph_id": f"PDF-REF-{len(candidates) + 1}",
                    "span": text[:80], "text": "hanging indent",
                    "observed": f"continuation x0 {continuation:.1f} vs first {first_x:.1f}",
                    "detail": "no rightward continuation indent in text-native PDF spans"})
    return {"paper_id": paper_id, "available": True, "candidates": candidates,
            "reason": "", "counts": {"candidates": len(candidates),
                                     "reference": len(candidates)}}


def audit(path, paper_id=""):
    """Read text-native spans from a PDF and audit reference layout."""
    try:
        import pymupdf
        document = pymupdf.open(str(path))
    except Exception as exc:  # noqa: BLE001
        return {"paper_id": paper_id, "available": False, "candidates": [],
                "reason": f"PDF style spans unavailable ({type(exc).__name__})",
                "counts": {"candidates": 0}}
    pages = []
    try:
        for page in document:
            data = page.get_text("dict")
            pages.append({"lines": data.get("blocks", [])})
    finally:
        document.close()
    # flatten blocks into text lines
    flattened = []
    for page in pages:
        lines = []
        for block in page.get("lines") or []:
            if "lines" in block:
                lines.extend(block.get("lines") or [])
        flattened.append({"lines": lines})
    if not any(page["lines"] for page in flattened):
        return {"paper_id": paper_id, "available": False, "candidates": [],
                "reason": "no text-native spans; OCR-only style inference is not allowed",
                "counts": {"candidates": 0}}
    return audit_pages(flattened, paper_id)
