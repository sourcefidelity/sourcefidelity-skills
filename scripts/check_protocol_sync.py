#!/usr/bin/env python3
"""Check shared review-protocol paragraphs across the three skills.

    python scripts/check_protocol_sync.py

The review protocol is canonical for shared method. Batch and reappraisal may
add local sections, but the shared paragraphs checked here must match exactly.
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "review": ROOT / "sourcefidelity-review/REVIEW_PROTOCOL.md",
    "batch": ROOT / "sourcefidelity-batch/REVIEW_PROTOCOL.md",
    "reappraise": ROOT / "sourcefidelity-reappraise/REVIEW_PROTOCOL.md",
}
MARKERS = [
    "**Check a supplied DOI before the landing page.**",
    "**Challenge fallback.**",
    "**Route budget for a closed-access work.**",
]

def paragraph(text, marker):
    start = text.find(marker)
    if start < 0:
        return ""
    end = text.find("\n\n", start)
    return text[start:end if end >= 0 else len(text)].strip()

def digest(text):
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()[:16]

def main():
    texts = {name: path.read_text(encoding="utf-8") for name, path in FILES.items()}
    errors = []
    for marker in MARKERS:
        ref = paragraph(texts["review"], marker)
        if not ref:
            errors.append(f"review protocol missing {marker}")
            continue
        for name in ("batch", "reappraise"):
            got = paragraph(texts[name], marker)
            if not got:
                errors.append(f"{name} protocol missing {marker}")
            elif digest(got) != digest(ref):
                errors.append(f"{name} protocol differs at {marker}")
    if errors:
        print("\n".join(errors))
        return 1
    print("protocol sync: ok")
    return 0

if __name__ == "__main__":
    sys.exit(main())
