#!/usr/bin/env python3
"""Turn already-retrieved bodies (PDF and HTML) into usable source extractions.

    use_retrieved_sources.py run --batch ROOT [--papers P1,P2] [--refresh]
                                [--no-refetch] [--no-wayback]
    use_retrieved_sources.py status --batch ROOT

The link audit downloads PDFs and HTML bodies under `_work/<paper>/_links/`.
The review batch forbids workers from opening PDFs or running a browser, so
those bodies were previously unusable and the cited occurrences stayed Not
Judged. This stage, run after the link audit and before `make_task.py`:

- extracts every saved PDF with `prepare_source.py` and binds the text to the
  cited source record under `_sources/<source_key>/`;
- re-fetches a PDF that the audit saw but did not save (only when the audit
  state was ok), then extracts it;
- for an HTML body that is a JavaScript shell / navigation-only page, recovers
  visible text from embedded data (`__NEXT_DATA__`, Nuxt, Wix, JSON-LD,
  `<script type="application/json">`) and, if that is still too thin, from a
  Wayback snapshot of the same URL;
- extracts supplied PDFs whose record has a file but no extraction;
- writes `_work/retrieved-sources.json` and updates `source_registry.json`.

A recovered extraction is retrieval, never a judgment: the normal review or
recovery flow still has to inspect the passage and decide Supports/Not
Supported/Not Judged. The worker never opens a PDF or a browser.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SKILLS, "sourcefidelity-review", "scripts"))
sys.path.insert(0, os.path.join(SKILLS, "sourcefidelity-shared"))
import batch_paths  # noqa: E402
import public_fetch  # noqa: E402

PREPARE = os.path.join(SKILLS, "sourcefidelity-review", "scripts", "prepare_source.py")
MIN_HTML_CHARS = 600


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def papers(root, keys=()):
    wanted = {key.strip() for key in keys if key.strip()}
    return [path for path in sorted(Path(root).glob("P*"))
            if path.is_dir() and (not wanted or path.name in wanted)]


def registry_path(root):
    return os.path.join(root, "source_registry.json")


def save_registry(root, registry):
    write_json(registry_path(root), registry)


MAX_PDF_BYTES = 25_000_000


def extract_pdf(pdf_path, key, root, langs="", max_ocr_pages=0):
    """Extract one PDF into _sources/<key>/; return meta or raise."""
    if os.path.getsize(pdf_path) > MAX_PDF_BYTES:
        raise RuntimeError("PDF exceeds the 25 MB extraction cap")
    out = os.path.join(root, "_sources", key)
    command = [sys.executable, "-I", PREPARE, "--pdf", pdf_path, "--out", out,
               "--key", key, "--max-ocr-pages", str(max_ocr_pages)]
    if langs:
        command += ["--langs", langs]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        raise RuntimeError("prepare_source timed out after 180s")
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "prepare_source failed")[-500:])
    meta = load(os.path.join(out, "meta.json"))
    meta["extraction"] = os.path.join(out, "text.txt")
    meta["pages_csv"] = os.path.join(out, "pages.csv")
    return meta


def bind(registry, key, meta, route, source_url="", note=""):
    record = registry.setdefault("works", {}).setdefault(key, {})
    record["extraction"] = meta["extraction"]
    record["extraction_version"] = meta.get("extraction_version") or "prepare-source-v2"
    record["text_sha256"] = meta.get("text_sha256", "")
    record["pages_sha256"] = meta.get("pages_sha256", "")
    record["page_map"] = meta.get("offset") or meta.get("page_map") or {}
    record["acquisition_route"] = route
    if source_url:
        record["source_url"] = source_url
    if note:
        record["retrieval_note"] = note
    return record


def hash_name(body, extension):
    return hashlib.sha256(body).hexdigest()[:12] + extension


def fetch_body(url, save_dir):
    time.sleep(1.5)
    result = public_fetch.fetch(url, include_body=True, max_bytes=10_000_000,
                                timeout=25)
    body = result.get("body") or b""
    if not body:
        return result, ""
    content_type = (result.get("content_type") or "").lower()
    extension = ""
    if "pdf" in content_type or body[:4] == b"%PDF":
        extension = ".pdf"
    elif "html" in content_type or b"<html" in body[:2000].lower():
        extension = ".html"
    if not extension:
        return result, ""
    os.makedirs(save_dir, exist_ok=True)
    path = os.path.join(save_dir, hash_name(body, extension))
    if not os.path.exists(path):
        Path(path).write_bytes(body)
    return result, path


JSON_SCRIPT = re.compile(
    r'<script[^>]+(?:id="__NEXT_DATA__"|type="application/(?:ld\+)?json"|'
    r'id="warmupData")[^>]*>(.*?)</script>', re.S | re.I)
TAG = re.compile(r"<[^>]+>")
BLOCK = re.compile(r"<(?:script|style|noscript|svg)[^>]*>.*?</(?:script|style|noscript|svg)>",
                   re.S | re.I)
ARTICLE = re.compile(r"<(?:article|main)[^>]*>(.*?)</(?:article|main)>", re.S | re.I)


def _strings(value):
    if isinstance(value, str):
        clean = " ".join(TAG.sub(" ", value).split())
        if len(clean.split()) >= 8:
            yield clean
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)


def embedded_text(page):
    chunks = []
    for match in JSON_SCRIPT.finditer(page):
        raw = match.group(1).strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        chunks.extend(_strings(data))
    return "\n".join(chunks)


def visible_text(page):
    body = BLOCK.sub(" ", page)
    article = ARTICLE.search(body)
    if article:
        body = article.group(1)
    text = " ".join(TAG.sub(" ", body).split())
    return text


def wayback_text(url):
    try:
        from hyperlink_audit import wayback_url, _request
    except ImportError:
        return "", ""
    snapshot = wayback_url(url)
    if not snapshot:
        return "", ""
    status, final, _headers, body = _request(snapshot, accept="text/html", timeout=20)
    if status >= 400 or not body:
        return "", snapshot
    page = body.decode("utf-8", "replace")
    text = visible_text(page) or "\n".join(embedded_text(page))
    return text, snapshot


def write_web_extraction(root, key, text, url, route):
    out = os.path.join(root, "_sources", key)
    os.makedirs(out, exist_ok=True)
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    block = (f"=== PDF p1 | printed p— | web:{route} | conf 1.0 ===\n"
             f"Source URL: {url}\n\n{text}\n")
    Path(os.path.join(out, "text.txt")).write_text(block, encoding="utf-8")
    Path(os.path.join(out, "pages.csv")).write_text(
        "pdf_page,printed_folio,source,confidence,chars,words\n"
        f"1,web,{route},1.0,{len(text)},{len(text.split())}\n", encoding="utf-8")
    meta = {"source_file": "", "source_kind": "web",
            "source_url": url, "page_count": 1, "native_pages": 1,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "extraction": os.path.join(out, "text.txt")}
    write_json(os.path.join(out, "meta.json"), meta)
    return meta


def recover_html(page_path, url, allow_wayback=True):
    page = Path(page_path).read_text(encoding="utf-8", errors="replace")
    text = visible_text(page)
    if len(text) < MIN_HTML_CHARS:
        embedded = embedded_text(page)
        if len(embedded) > len(text):
            text = embedded
    route = "html"
    if len(text) < MIN_HTML_CHARS and allow_wayback:
        snapshot_text, snapshot = wayback_text(url)
        if len(snapshot_text) > len(text):
            text = snapshot_text
            route = "wayback"
            if snapshot:
                route = "wayback:" + snapshot
    return text, route


def _pdf_demand(root, keys):
    """Count link PDF rows per paper for round-robin budget allocation."""
    demand = {}
    for folder in papers(root, keys):
        paper = folder.name
        work = Path(batch_paths.artifact(os.path.join(root, "_work"), paper))
        findings = load(folder / "findings.json")
        refs = {ref.get("id"): ref.get("source_key")
                for ref in (findings.get("references") or [])}
        hyperlinks = load(work / "hyperlinks.json")
        count = 0
        for row in hyperlinks.get("rows") or []:
            fetch = row.get("fetch") or {}
            detail = str(fetch.get("detail") or "")
            url = row.get("url") or ""
            if "application/pdf" in detail or url.lower().endswith(".pdf"):
                if refs.get(row.get("reference_id") or row.get("id")):
                    count += 1
        demand[paper] = count
    return demand


def _allocate_quotas(demand, pdf_limit, global_pdf_limit):
    quotas = {paper: min(pdf_limit, count) for paper, count in demand.items()}
    if global_pdf_limit and global_pdf_limit > 0:
        remaining = global_pdf_limit
        quotas = {paper: 0 for paper in demand}
        while remaining > 0:
            progressed = False
            for paper, count in demand.items():
                if remaining <= 0:
                    break
                if quotas[paper] < min(count, pdf_limit):
                    quotas[paper] += 1
                    remaining -= 1
                    progressed = True
            if not progressed:
                break
    return quotas


def run(root, keys=(), refresh=False, refetch=True, allow_wayback=True,
        pdf_limit=8, wayback_limit=3, global_pdf_limit=0, deadline_seconds=0,
        resume=False, all_saved=False):
    registry = load(registry_path(root))
    works = registry.get("works") or {}
    index_path = os.path.join(root, "_work", "retrieved-sources.json")
    index = {row["key"]: row for row in load(index_path, {}).get("sources", [])}
    changed = []
    global_pdfs = 0
    started = time.monotonic()
    demand = _pdf_demand(root, keys)
    quotas = _allocate_quotas(demand, pdf_limit, global_pdf_limit)
    skipped_pdf = 0
    deadline_reached = False
    for folder in papers(root, keys):
        paper = folder.name
        work = Path(batch_paths.artifact(os.path.join(root, "_work"), paper))
        summary = load(folder / "summary.json")
        findings = load(folder / "findings.json")
        refs = {ref.get("id"): ref.get("source_key")
                for ref in (findings.get("references") or [])}
        hyperlinks = load(work / "hyperlinks.json")
        nj_keys = set()
        for occurrence in findings.get("occurrences") or []:
            if occurrence.get("judgment") != "Not Judged":
                continue
            for rid in occurrence.get("cited_r_ids") or []:
                if refs.get(rid):
                    nj_keys.add(refs[rid])
        pdfs_done = 0
        wayback_done = 0
        for row in hyperlinks.get("rows") or []:
            key = refs.get(row.get("reference_id") or row.get("id")) or ""
            if not key or (not all_saved and nj_keys and key not in nj_keys):
                continue
            record = works.get(key) or {}
            if record.get("extraction") and os.path.exists(record["extraction"]) and not refresh:
                continue
            fetch = row.get("fetch") or {}
            detail = str(fetch.get("detail") or "")
            url = row.get("url") or ""
            saved = fetch.get("saved") or ""
            state = fetch.get("state")
            is_pdf = "application/pdf" in detail or url.lower().endswith(".pdf")
            if is_pdf:
                if deadline_seconds and time.monotonic() - started >= deadline_seconds:
                    deadline_reached = True
                    index[key] = {"key": key, "paper": paper, "route": "pdf_budget_skipped",
                                  "url": url, "reason": "deadline"}
                    skipped_pdf += 1
                    continue
                paper_quota = quotas.get(paper, pdf_limit)
                if pdfs_done >= min(pdf_limit, paper_quota):
                    index[key] = {"key": key, "paper": paper, "route": "pdf_budget_skipped",
                                  "url": url,
                                  "reason": "global_pdf_limit" if global_pdf_limit else "pdf_limit"}
                    skipped_pdf += 1
                    continue
                body_path = saved if saved and os.path.exists(saved) else ""
                if not body_path and refetch and state == "ok":
                    try:
                        _result, body_path = fetch_body(url, work / "_links")
                    except Exception as exc:
                        index[key] = {"key": key, "paper": paper, "route": "pdf_fetch_failed",
                                      "error": str(exc)[-200:], "url": url}
                        body_path = ""
                if not body_path:
                    continue
                try:
                    meta = extract_pdf(body_path, key, root)
                except (OSError, RuntimeError, ValueError) as exc:
                    index[key] = {"key": key, "paper": paper, "route": "pdf_failed",
                                  "error": str(exc)[-300:], "url": url}
                    continue
                record = bind(registry, key, meta, "link_pdf", url,
                              f"retrieved PDF extracted for {paper}")
                pdfs_done += 1
                global_pdfs += 1
                index[key] = {"key": key, "paper": paper, "route": "link_pdf",
                              "extraction": meta["extraction"], "url": url,
                              "chars": os.path.getsize(meta["extraction"])}
                changed.append(key)
                print(f"pdf {paper} {key} -> {meta['extraction']}", file=sys.stderr, flush=True)
                continue
            if state == "ok" and saved and os.path.exists(saved):
                allow = allow_wayback and wayback_done < wayback_limit
                try:
                    text, route = recover_html(saved, url, allow)
                except Exception as exc:
                    index[key] = {"key": key, "paper": paper, "route": "html_failed",
                                  "error": str(exc)[-200:], "url": url}
                    continue
                if len(text) < MIN_HTML_CHARS:
                    continue
                meta = write_web_extraction(root, key, text, url, route)
                bind(registry, key, meta, route, url,
                     f"HTML body recovered for {paper}")
                if route.startswith("wayback"):
                    wayback_done += 1
                index[key] = {"key": key, "paper": paper, "route": route,
                              "extraction": meta["extraction"], "url": url,
                              "chars": len(text)}
                changed.append(key)
                print(f"html {paper} {key} -> {route} ({len(text)} chars)", file=sys.stderr, flush=True)
        save_registry(root, registry)
    # supplied PDFs with a file but no extraction
    for key, record in works.items():
        if record.get("extraction") or not record.get("supplied_file"):
            continue
        supplied = record["supplied_file"]
        if not os.path.exists(supplied) or not supplied.lower().endswith(".pdf"):
            continue
        try:
            meta = extract_pdf(supplied, key, root)
        except (OSError, RuntimeError, ValueError) as exc:
            index[key] = {"key": key, "route": "supplied_failed",
                          "error": str(exc)[-300:]}
            continue
        bind(registry, key, meta, "supplied_pdf", "", "supplied PDF extracted")
        index[key] = {"key": key, "route": "supplied_pdf",
                      "extraction": meta["extraction"],
                      "chars": os.path.getsize(meta["extraction"])}
        changed.append(key)
    save_registry(root, registry)
    write_json(index_path, {"sources": list(index.values()),
                            "updated": len(changed)})
    return {"changed": len(changed), "keys": sorted(set(changed)),
            "index": index_path, "pdf_budget_skipped": skipped_pdf,
            "deadline_reached": deadline_reached, "quotas": quotas}


def status(root):
    index = load(os.path.join(root, "_work", "retrieved-sources.json"), {})
    rows = index.get("sources") or []
    counts = {}
    for row in rows:
        counts[row.get("route", "?")] = counts.get(row.get("route", "?"), 0) + 1
    return {"sources": len(rows), "by_route": counts,
            "with_text": sum(1 for row in rows if row.get("extraction")),
            "pending": sum(1 for row in rows
                           if row.get("route") == "pdf_budget_skipped")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--papers", default="")
    parser.add_argument("mode", choices=("run", "status"))
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--no-refetch", action="store_true")
    parser.add_argument("--no-wayback", action="store_true")
    parser.add_argument("--pdf-limit", type=int, default=8)
    parser.add_argument("--wayback-limit", type=int, default=3)
    parser.add_argument("--global-pdf-limit", type=int, default=0)
    parser.add_argument("--deadline-seconds", type=int, default=0)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--all-saved", action="store_true",
                        help="extract every saved link body, not only direct Not Judged claims")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.batch)
    keys = [key.strip() for key in args.papers.split(",") if key.strip()]
    if args.mode == "status":
        result = status(root)
    else:
        result = run(root, keys, refresh=args.refresh,
                     refetch=not args.no_refetch,
                     allow_wayback=not args.no_wayback,
                     pdf_limit=args.pdf_limit,
                     wayback_limit=args.wayback_limit,
                     global_pdf_limit=args.global_pdf_limit,
                     deadline_seconds=args.deadline_seconds,
                     resume=args.resume, all_saved=args.all_saved)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
