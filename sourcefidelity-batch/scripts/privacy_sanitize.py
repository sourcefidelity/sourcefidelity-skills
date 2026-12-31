#!/usr/bin/env python3
"""Create sanitized, anonymous copies of papers for a batch review.

    python3 -I privacy_sanitize.py --papers DIR --out ROOT [--map FILE]

The batch review pipeline must use these copies as its canonical inputs.
For each source paper the sanitizer:

- removes leading cover-sheet blocks and leading image-only cover pages;
- strips document metadata, thumbnails, and header/footer text;
- removes repeated running headers/footers from PDF pages and blanks a
  furniture-only image cover page;
- assigns a non-identifying paper ID (P01, P02, ...);
- stores the original-file to paper-ID mapping outside ROOT (default:
  ROOT.parent/ROOT.name.identity-map.json), with owner-only permissions;
- writes ROOT/privacy_report.json, which contains no original identities.

It refuses to mark the run as clean when residual identity markers or known
identity tokens remain in the sanitized text.  The original files are never
modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import redact_identity as ri  # noqa: E402
import word_count as wc  # noqa: E402

W = wc.W
VERSION = "privacy-sanitized-input-v1"
MAP_VERSION = "batch-identity-map-v1"

COVER_STRONG = re.compile(
    r"coursework\s+submission\s+cover\s+sheet|"
    r"student\s+(?:number|id|no)\s*[|:]|"
    r"by\s+uploading\s+or\s+submitting\s+this\s+coursework|"
    r"for\s+academic\s+office\s+use|"
    r"code\s+of\s+practice\s+on\s+assessment|"
    r"clause\s*43", re.I)
COVER_RELATED = re.compile(
    r"xi[’']?an\s+jiaotong|西\s*交\s*利\s*物\s*浦|"
    r"coursework\s+submission|student\s+(?:number|id|no)|"
    r"^\s*name\s*\||\bprogramme\s*[|:]|\bmodule\s+(?:title|code|leader)|"
    r"by\s+uploading\s+or\s+submitting|i\s+have\s+read\s+and\s+understood|"
    r"this\s+work\s+is\s+(?:my\s+own|not\s+the\s+product|free\s+of)|"
    r"i\s+understand\s+collusion|dishonest\s+use\s+of\s+data|"
    r"\bsignature\b|\bdate\b|academic\s+office|working\s+days\s+late|"
    r"\bpenalty\b|code\s+of\s+practice|clause\s*43|"
    r"please\s+refer\s+to\s+clause", re.I)
RESIDUAL_COVER = re.compile(
    r"coursework\s+submission\s+cover\s+sheet|"
    r"student\s+(?:number|id|no)\s*[|:]|for\s+academic\s+office\s+use|"
    r"by\s+uploading\s+or\s+submitting\s+this\s+coursework|"
    r"code\s+of\s+practice\s+on\s+assessment|clause\s*43", re.I)
STOPWORDS = {"name", "surname", "other", "names", "student", "number", "id",
             "programme", "program", "module", "title", "leader", "date",
             "signature", "the", "and", "for", "from", "with", "university",
             "coursework", "submission", "cover", "sheet", "researchproposal",
             "research", "proposal", "thesis", "final", "year", "project",
             "communication", "studies", "media", "draft", "finaldraft"}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _table_text(node):
    rows = []
    for tr in node.iter(W + "tr"):
        cells = []
        for tc in tr.iter(W + "tc"):
            cell = " ".join(wc._text(p) for p in tc.iter(W + "p")).strip()
            if cell:
                cells.append(cell)
        if cells:
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _top_blocks(body):
    """(top-level element, text) for every non-empty body block."""
    blocks = []
    for child in list(body):
        if child.tag == W + "p":
            text = wc._text(child)
            if text.strip():
                blocks.append((child, text))
        elif child.tag == W + "tbl":
            text = _table_text(child)
            if text.strip():
                blocks.append((child, text))
        elif child.tag == W + "sdt":
            content = child.find(W + "sdtContent")
            if content is not None:
                # Keep an sdt wrapper as one body block for boundary purposes.
                pieces = []
                for grandchild in list(content):
                    if grandchild.tag == W + "p":
                        pieces.append(wc._text(grandchild))
                    elif grandchild.tag == W + "tbl":
                        pieces.append(_table_text(grandchild))
                if "".join(pieces).strip():
                    blocks.append((child, "\n".join(pieces)))
    return blocks


def _find_cover_span(blocks):
    texts = [text for _, text in blocks]
    strong = [i for i, text in enumerate(texts[:40]) if COVER_STRONG.search(text)]
    if not strong:
        return None
    start = strong[0]
    while start > 0 and COVER_RELATED.search(texts[start - 1]):
        start -= 1
    end = strong[0]
    while end + 1 < len(texts) and COVER_RELATED.search(texts[end + 1]):
        end += 1
    return start, end


def _blank_part_text(xml):
    """Remove text from header/footer parts while keeping page structure."""
    for tag in ("w:t", "w:instrText", "w:delText"):
        xml = re.sub(r"(<%s\b[^>]*>)(.*?)(</%s>)" % (tag, tag),
                     r"\1\3", xml, flags=re.S)
    for tag in ("w:drawing", "w:pict"):
        xml = re.sub(r"<%s\b.*?</%s>" % (tag, tag), "", xml, flags=re.S)
    return xml


def _clean_core(xml):
    xml = ri.strip_core_metadata(xml)
    for tag in ("dc:title", "dc:subject", "dc:description", "cp:keywords",
                "cp:category", "cp:contentStatus"):
        xml = re.sub(r"(<%s[^>]*>).*?(</%s>)" % (tag, tag), r"\1\2", xml,
                     flags=re.S)
    return xml


def _clean_app(xml):
    xml = ri.strip_app_metadata(xml)
    for tag in ("Manager", "LastPrinted", "TotalTime"):
        xml = re.sub(r"(<%s>).*?(</%s>)" % (tag, tag), r"\1\2", xml,
                     flags=re.S)
    return xml


def _prune_docx_media(path):
    """Drop media no longer referenced after cover/header removal."""
    with zipfile.ZipFile(path) as reader:
        entries = [(item, reader.read(item.filename)) for item in reader.infolist()]
    data = {item.filename: body for item, body in entries}
    used = set()
    for name, body in data.items():
        if name.startswith("word/") and name.endswith(".xml") and "_rels/" not in name:
            used.update(re.findall(r'r:(?:embed|link|id)="([^"]+)"',
                                   body.decode("utf-8", "replace")))
    for name, body in list(data.items()):
        if not (name.startswith("word/_rels/") and name.endswith(".rels")):
            continue
        text = body.decode("utf-8", "replace")

        def keep(match):
            tag = match.group(0)
            ident = re.search(r'\bId="([^"]+)"', tag)
            target = re.search(r'\bTarget="([^"]+)"', tag)
            if (target and "/media/" in target.group(1)
                    and (not ident or ident.group(1) not in used)):
                return ""
            return tag

        text = re.sub(r"<Relationship\b[^>]*/>", keep, text)
        data[name] = text.encode("utf-8")
    media_targets = set()
    for name, body in data.items():
        if name.startswith("word/_rels/") and name.endswith(".rels"):
            for target in re.findall(r'\bTarget="([^"]+)"',
                                     body.decode("utf-8", "replace")):
                if "/media/" in target:
                    media_targets.add(target.rsplit("/", 1)[-1])
    temporary = path + ".media.tmp"
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as writer:
        for item, body in entries:
            name = item.filename
            if (name.startswith("word/media/") and not name.endswith("/")
                    and name.rsplit("/", 1)[-1] not in media_targets):
                continue
            info = zipfile.ZipInfo(name, date_time=item.date_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = item.external_attr
            writer.writestr(info, data.get(name, body))
    os.replace(temporary, path)


def _identity_terms_from_text(text):
    terms = set()
    for token in re.findall(r"[A-Za-z][A-Za-z'’\-]{2,}", str(text or "")):
        cleaned = token.strip("-'’")
        if len(cleaned) >= 3 and cleaned.casefold() not in STOPWORDS:
            terms.add(cleaned)
    for token in re.findall(r"[\u3400-\u9fff]{2,}", str(text or "")):
        terms.add(token)
    for token in re.findall(r"\b\d{5,}\b", str(text or "")):
        terms.add(token)
    return terms


def _term_present(term, text):
    """Whole-token match (not a substring such as Chang in exchange)."""
    term = str(term or "")
    if not term:
        return False
    if re.fullmatch(r"\d+", term):
        return bool(re.search(rf"(?<!\d){re.escape(term)}(?!\d)", text))
    if re.search(r"[\u3400-\u9fff]", term):
        return term.casefold() in text.casefold()
    return bool(re.search(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])",
                          text, re.I))


def _docx_identity_terms(path, cover_blocks):
    terms = set()
    try:
        with zipfile.ZipFile(path) as archive:
            if "docProps/core.xml" in archive.namelist():
                core = archive.read("docProps/core.xml").decode("utf-8", "replace")
                for tag in ("dc:creator", "cp:lastModifiedBy"):
                    for value in re.findall(rf"<{tag}[^>]*>(.*?)</{tag}>", core, re.S):
                        terms |= _identity_terms_from_text(value)
    except (OSError, zipfile.BadZipFile):
        pass
    for text in cover_blocks:
        for line in text.splitlines():
            if re.match(r"^\s*name\s*\|", line, re.I):
                for cell in line.split("|")[1:]:
                    cell = re.sub(r"\([^)]*\)", " ", cell)
                    terms |= _identity_terms_from_text(cell)
            elif re.match(r"^\s*student\s+(?:number|id|no)\s*\|", line, re.I):
                terms |= set(re.findall(r"\d{5,}", line))
            elif re.search(r"\bsignature\b", line, re.I):
                part = re.split(r"\bsignature\b", line, maxsplit=1, flags=re.I)[-1]
                part = re.split(r"\bdate\b", part, maxsplit=1, flags=re.I)[0]
                terms |= _identity_terms_from_text(part)
    stem = os.path.splitext(os.path.basename(path))[0]
    terms |= set(re.findall(r"\d{5,}", stem))
    return terms


def sanitize_docx(source, destination):
    """Remove cover-sheet blocks, metadata, header/footer text from a DOCX."""
    report = {"kind": "docx", "removed_blocks": 0, "removed_elements": 0,
              "metadata_stripped": [], "warnings": [], "limitations": []}
    with zipfile.ZipFile(source) as reader:
        document = reader.read("word/document.xml")
        root = ET.fromstring(document)
        body = root.find(W + "body")
        blocks = _top_blocks(body) if body is not None else []
        cover = _find_cover_span(blocks)
        first_kept = 0
        if cover is not None:
            report["removed_blocks"] = cover[1] - cover[0] + 1
            first_kept = cover[1] + 1
            report["cover_markers_found"] = True
        else:
            report["warnings"].append(
                "no cover-sheet marker found; only leading non-text/image blocks were removed")
        if body is not None and blocks:
            if first_kept < len(blocks):
                target = blocks[first_kept][0]
                for child in list(body):
                    if child is target:
                        break
                    if child.tag != W + "sectPr":
                        body.remove(child)
                        report["removed_elements"] += 1
            elif first_kept >= len(blocks):
                for child in list(body):
                    if child.tag != W + "sectPr":
                        body.remove(child)
                        report["removed_elements"] += 1
        # Register prefixes found on the source root so ElementTree round-trips
        # the WordprocessingML namespace names without inventing ns0.
        head = document.decode("utf-8", "replace")[:4000]
        for prefix, uri in re.findall(r'xmlns:(?:([A-Za-z0-9]+))="([^"]+)"', head):
            try:
                ET.register_namespace(prefix, uri)
            except ValueError:
                pass
        new_document = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        cover_blocks = [text for _, text in blocks[:first_kept]]
        terms = _docx_identity_terms(source, cover_blocks)

        written = set()
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as writer:
            for item in reader.infolist():
                name = item.filename
                data = reader.read(name)
                if name == "word/document.xml":
                    data = new_document
                elif name == "docProps/core.xml":
                    data = _clean_core(data.decode("utf-8", "replace")).encode("utf-8")
                    report["metadata_stripped"].append(name)
                    written.add(name)
                elif name == "docProps/app.xml":
                    data = _clean_app(data.decode("utf-8", "replace")).encode("utf-8")
                    report["metadata_stripped"].append(name)
                    written.add(name)
                elif name == "docProps/custom.xml":
                    data = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                            b'<Properties xmlns="http://schemas.openxmlformats.org/'
                            b'officeDocument/2006/custom-properties"/>')
                    report["metadata_stripped"].append(name)
                    written.add(name)
                elif name.startswith("docProps/thumbnail"):
                    report["metadata_stripped"].append(name)
                    written.add(name)
                    continue
                elif re.match(r"word/(?:header|footer)\d*\.xml$", name):
                    data = _blank_part_text(data.decode("utf-8", "replace")).encode("utf-8")
                    report["metadata_stripped"].append(name + " (text removed)")
                    written.add(name)
                elif re.match(r"word/(?:footnotes|endnotes|comments)\d*\.xml$", name):
                    text = data.decode("utf-8", "replace")
                    try:
                        text, _, _ = ri.mask_document_xml(text)
                    except Exception:
                        pass
                    data = text.encode("utf-8")
                writer.writestr(item, data)

    _prune_docx_media(destination)
    # Verify against the sanitized text, not against the removal log.
    sanitized_blocks = wc.docx_blocks(destination)
    sanitized_text = "\n".join(sanitized_blocks)
    residual = sorted(term for term in terms
                      if len(term) >= 3 and _term_present(term, sanitized_text))
    markers = sorted(set(match.group(0) for match in RESIDUAL_COVER.finditer(sanitized_text)))
    report["residual_identity_tokens"] = len(residual)
    report["residual_cover_markers"] = markers
    report["ok"] = not residual and not markers
    report["limitations"].append(
        "images and names only in body prose cannot be structurally identified; "
        "the leak check uses metadata, cover-sheet fields and filename identifiers")
    if residual:
        report["warnings"].append(
            f"{len(residual)} original identity token(s) remain in sanitized text")
    return report


def _pdf_repeated_signatures(doc):
    counts = {}
    samples = {}
    for index, page in enumerate(doc):
        height = page.rect.height or 1
        for block in page.get_text("blocks"):
            if len(block) < 5 or block[6] != 0:
                continue
            x0, y0, x1, y1, text = block[:5]
            if not (y1 <= 0.10 * height or y0 >= 0.90 * height):
                continue
            signature = re.sub(r"\d+", "#", " ".join(str(text).split())).casefold()
            if len(signature) < 8 or not re.search(r"[A-Za-z\u3400-\u9fff]", signature):
                continue
            counts.setdefault(signature, set()).add(index)
            samples.setdefault(signature, str(text).strip())
    threshold = max(3, int(doc.page_count * 0.5))
    return {signature: samples[signature] for signature, pages in counts.items()
            if len(pages) >= threshold}


def _pdf_identity_terms(path, repeated):
    terms = set()
    try:
        import pymupdf
        doc = pymupdf.open(path)
        metadata = doc.metadata or {}
        for field in ("title", "author"):
            value = metadata.get(field) or ""
            if isinstance(value, str) and len(value) >= 3:
                terms |= _identity_terms_from_text(value)
        doc.close()
    except Exception:
        pass
    for signature, sample in repeated.items():
        # Repeated header/footer usually has course code–author–title form.
        # Take a name-shaped segment between dash separators; do not treat
        # ordinary title words as identity tokens.
        for match in re.finditer(
                r"(?:^|[\u2013\u2014])\s*([A-Z][A-Za-z'’\-]+(?:\s+[A-Z][A-Za-z'’\-]+){1,3})\s*(?=[\u2013\u2014])",
                sample):
            terms |= _identity_terms_from_text(match.group(1))
        for match in re.finditer(r"\b[A-Z]{2,}\d{2,}\b", sample):
            terms.add(match.group(0))
    stem = os.path.splitext(os.path.basename(path))[0]
    terms |= set(re.findall(r"\d{5,}", stem))
    return terms


def sanitize_pdf(source, destination):
    """Redact repeated running headers/footers and a furniture-only first page."""
    report = {"kind": "pdf", "removed_blocks": 0, "redacted_header_footers": 0,
              "blanked_cover_page": False, "metadata_stripped": ["pdf metadata"],
              "warnings": [], "limitations": []}
    try:
        import pymupdf
    except ImportError as exc:
        raise SystemExit("privacy_sanitize requires the skill interpreter with PyMuPDF") from exc
    document = pymupdf.open(source)
    repeated = _pdf_repeated_signatures(document)
    cover_index = None
    if document.page_count and document[0].get_images():
        non_furniture = []
        for block in document[0].get_text("blocks"):
            if len(block) < 5 or block[6] != 0:
                continue
            signature = re.sub(r"\d+", "#", " ".join(str(block[4]).split())).casefold()
            if signature in repeated:
                continue
            if re.search(r"[A-Za-z\u3400-\u9fff]", str(block[4])):
                non_furniture.append(block)
        if not non_furniture:
            cover_index = 0
    for index, page in enumerate(document):
        if index == cover_index:
            continue
        height = page.rect.height or 1
        annotations = 0
        for block in page.get_text("blocks"):
            if len(block) < 5 or block[6] != 0:
                continue
            x0, y0, x1, y1, text = block[:5]
            signature = re.sub(r"\d+", "#", " ".join(str(text).split())).casefold()
            if signature in repeated:
                words = max(1, len(str(text).split()))
                page.add_redact_annot(pymupdf.Rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1),
                                      text=" ".join(["REDACTED"] * words),
                                      fontsize=6, fill=(1, 1, 1))
                annotations += 1
        if annotations:
            page.apply_redactions()
            report["redacted_header_footers"] += annotations
    # A first page consisting only of running furniture and an image is a
    # photographed/scanned cover sheet. Blank it instead of leaving the image
    # in a "sanitized" copy. Keep the page so page numbering is preserved.
    if cover_index is not None:
        rect = document[0].rect
        document.delete_page(0)
        document.new_page(0, width=rect.width, height=rect.height)
        report["blanked_cover_page"] = True
    document.set_metadata({})
    if hasattr(document, "del_xml_metadata"):
        try:
            document.del_xml_metadata()
        except Exception:
            pass
    document.save(destination, garbage=4, deflate=True)
    document.close()

    sanitized = pymupdf.open(destination)
    sanitized_text = "\n".join(page.get_text("text") for page in sanitized)
    sanitized.close()
    terms = _pdf_identity_terms(source, repeated)
    residual = sorted(term for term in terms
                      if len(term) >= 3 and _term_present(term, sanitized_text))
    markers = sorted(set(match.group(0) for match in RESIDUAL_COVER.finditer(sanitized_text)))
    report["residual_identity_tokens"] = len(residual)
    report["residual_cover_markers"] = markers
    report["ok"] = not residual and not markers
    report["limitations"].append(
        "scanned body pages and images are not OCR-masked; the first furniture-only "
        "cover page is blanked and repeated running furniture is replaced with "
        "word-count-preserving REDACTED placeholders")
    if residual:
        report["warnings"].append(
            f"{len(residual)} original identity token(s) remain in sanitized text")
    return report


def _candidate_files(papers):
    # Mirror prepare_batch's input rules without importing it (avoids coupling).
    skip = [
        (re.compile(r"ai\.pdf$", re.I), "AI report"),
        (re.compile(r"\.docx\.pdf$", re.I), "exported docx"),
        (re.compile(r"turnitin", re.I), "Turnitin report"),
        (re.compile(r"^\.", re.I), "hidden file"),
    ]
    found, skipped = [], []
    for root, dirs, names in os.walk(papers):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(root, name)
            reason = next((label for rx, label in skip if rx.search(name)), "")
            if not name.lower().endswith((".docx", ".pdf")):
                skipped.append("not a .docx/.pdf paper")
                continue
            if reason:
                skipped.append(reason)
                continue
            found.append(path)
    found.sort(key=lambda path: os.path.relpath(path, papers).casefold())
    return found, skipped


def sanitize_papers(papers, out_root, mapping_path=""):
    papers = os.path.abspath(papers)
    out_root = os.path.abspath(out_root)
    input_dir = os.path.join(out_root, "input")
    if os.path.isdir(input_dir) and os.listdir(input_dir):
        raise SystemExit(f"{input_dir} is not empty; use a fresh ROOT for a sanitized batch")
    os.makedirs(input_dir, exist_ok=True)
    if not mapping_path:
        mapping_path = os.path.join(os.path.dirname(out_root),
                                    os.path.basename(out_root) + ".identity-map.json")
    mapping_path = os.path.abspath(mapping_path)
    root_real = os.path.realpath(out_root)
    if os.path.commonpath([root_real, os.path.realpath(mapping_path)]) == root_real:
        raise SystemExit("identity map must be outside ROOT; otherwise it would be a batch artifact")
    files, skipped = _candidate_files(papers)
    mapping, rows = {}, []
    all_ok = True
    for index, source in enumerate(files, 1):
        paper_id = f"P{index:02d}"
        suffix = os.path.splitext(source)[1].lower()
        destination = os.path.join(input_dir, paper_id + suffix)
        report = (sanitize_docx(source, destination) if suffix == ".docx"
                  else sanitize_pdf(source, destination))
        row = {"paper_id": paper_id, "kind": suffix[1:],
               "original_sha256": _sha256(source),
               "sanitized_sha256": _sha256(destination),
               "ok": bool(report.get("ok")),
               **report}
        rows.append(row)
        mapping[paper_id] = {
            "original_path": source, "original_filename": os.path.basename(source),
            "original_sha256": row["original_sha256"],
            "sanitized_path": destination,
            "sanitized_sha256": row["sanitized_sha256"],
        }
        all_ok = all_ok and bool(report.get("ok"))
    skipped_counts = {}
    for reason in skipped:
        skipped_counts[reason] = skipped_counts.get(reason, 0) + 1
    report = {"schema": VERSION, "generated_at": _now(), "papers": rows,
              "skipped": skipped_counts, "ok": all_ok}
    report_path = os.path.join(out_root, "privacy_report.json")
    with open(report_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    map_document = {"schema": MAP_VERSION, "generated_at": _now(),
                    "batch_root": out_root, "papers": mapping}
    os.makedirs(os.path.dirname(mapping_path), exist_ok=True)
    with open(mapping_path, "w", encoding="utf-8") as handle:
        json.dump(map_document, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    try:
        os.chmod(mapping_path, 0o600)
    except OSError:
        pass
    return {"schema": VERSION, "out": out_root, "input": input_dir,
            "papers": len(rows), "ok": all_ok,
            "report": report_path, "identity_map": mapping_path}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--papers", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--map", default="",
                        help="private identity-map path outside ROOT")
    args = parser.parse_args(argv)
    try:
        result = sanitize_papers(args.papers, args.out, args.map)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"privacy sanitize: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
