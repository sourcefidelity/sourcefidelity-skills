"""P2.3 truncated-PDF and two-up/N-up layout assessment."""
from __future__ import annotations

import re

VERSION = "pdf-layout-audit-v1"
_PARTIAL = re.compile(r"\b(?:draft|partial|preview|uncorrected proof|not for distribution|"
                      r"sample pages?|excerpt only)\b", re.I)
_TOC_LINE = re.compile(r"(.+?)(?:\.{2,}|…+|\s{2,})\s*(\d{1,4})\s*$")
_BACK = re.compile(r"\b(references|bibliography|works cited|index|appendix|appendices)\b", re.I)


def assessment(text, page_count=0, printed_pages=(), last_page_text=""):
    """Return page-level completeness evidence and a status token."""
    text = str(text or "")
    page_count = int(page_count or 0)
    gaps = []
    if _PARTIAL.search(text[:20000]):
        gaps.append("partial/draft marker")
    toc_pages = []
    for line in text.splitlines()[:400]:
        match = _TOC_LINE.match(line.strip())
        if match and len(match.group(1).strip()) >= 3:
            try:
                toc_pages.append(int(match.group(2)))
            except ValueError:
                pass
    beyond = sorted({page for page in toc_pages if page_count and page > page_count})
    if beyond:
        gaps.append(f"TOC page(s) beyond PDF page count: {beyond[:6]}")
    printed = sorted(int(page) for page in printed_pages or [] if str(page).isdigit())
    missing_printed = []
    if len(printed) >= 2:
        missing_printed = sorted(set(range(printed[0], printed[-1] + 1)) - set(printed))
    if missing_printed:
        gaps.append(f"printed-page gaps: {missing_printed[:12]}")
    tail = str(last_page_text or text[-3000:])
    back_matter = bool(_BACK.search(tail))
    status = "incomplete_or_truncated" if gaps else "complete"
    return {"schema": VERSION, "status": status, "gaps": gaps,
            "toc_pages": toc_pages[:50], "toc_beyond_page_count": beyond,
            "printed_page_gaps": missing_printed, "back_matter": back_matter,
            "page_count": page_count}


def detect_two_up(pages):
    """Detect two-up pages from line geometry and map logical pages or limit."""
    pages = list(pages or [])
    flagged = []
    for index, page in enumerate(pages, 1):
        lines = page.get("lines") or []
        width = float(page.get("width") or 0)
        height = float(page.get("height") or 0)
        if not lines or width <= 0:
            continue
        boxes = []
        for line in lines:
            bbox = line.get("bbox") or (line.get("span") or {}).get("bbox")
            if bbox and len(bbox) >= 4:
                boxes.append(bbox)
        if len(boxes) < 4:
            continue
        middle = width / 2
        left = [box for box in boxes if float(box[2]) <= middle + width * 0.05]
        right = [box for box in boxes if float(box[0]) >= middle - width * 0.05]
        wide = [box for box in boxes if float(box[0]) < middle - width * 0.1
                and float(box[2]) > middle + width * 0.1]
        if len(left) >= 2 and len(right) >= 2 and len(wide) <= max(1, len(boxes) // 5):
            text = " ".join(str(line.get("text") or "") for line in lines)
            folios = re.findall(r"\b(\d{1,4})\b", text[:200])
            mapping = [int(folios[0]), int(folios[1])] if len(folios) >= 2 else []
            flagged.append({"pdf_page": page.get("pdf_page", index),
                            "logical_pages": mapping,
                            "mapping_available": bool(mapping),
                            "limitation": ("" if mapping else
                                           "two-up layout; logical page mapping unavailable")})
    return {"schema": VERSION, "two_up": bool(flagged), "pages": flagged,
            "limitation": ("" if not flagged else
                           "; ".join(sorted({row["limitation"] for row in flagged
                                             if row["limitation"]})))}
