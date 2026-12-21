#!/usr/bin/env python3
"""Fetch every URL a task marks as a web source, once, into the web cache.

    python3 -I fetch_web_sources.py --batch ROOT [--limit N] [--dry-run]

Reads `_work/*/task.json` window_status entries, deduplicates URLs, and fetches
each through `safe_fetch` under its public-destination, redirect, size and type
policy. Fetched text is cached under `_work/_web/` so `make_task.py` can attach
it as evidence windows. A blocked or unreadable page is cached as a limitation.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sourcefidelity-review", "scripts")
for path in (HERE, REVIEW):
    if path not in sys.path:
        sys.path.insert(0, path)
import safe_fetch  # noqa: E402
import web_cache  # noqa: E402
import resolve_dois  # noqa: E402
import prepare_html  # noqa: E402
from sourcefidelity_core import wayback  # noqa: E402
from sourcefidelity_core import pdf_discovery  # noqa: E402
from sourcefidelity_core import retrieval_fallbacks  # noqa: E402


# Windows pipes stdout through the ANSI code page, which cannot encode CJK
# paths, names or quoted passages; emit UTF-8 so a redirected run cannot fail.
def _utf8_streams():
    """Reconfigure stdout/stderr to UTF-8 where the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_streams()



def task_urls(root):
    urls = {}
    for name in sorted(os.listdir(os.path.join(root, "_work"))):
        path = os.path.join(root, "_work", name, "task.json")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as handle:
            task = json.load(handle)
        for entry in (task.get("window_status") or {}).values():
            for item in (entry.get("urls") or []) if isinstance(entry, dict) else []:
                url = (item.get("url") or "").strip()
                if url:
                    urls.setdefault(url, item.get("r_id", ""))
    return urls


def _decoded_body(result):
    body = result.get("body") or b""
    if body[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(body)
        except OSError:
            return body
    return body


def html_result(result):
    """Convert an HTML fetch body into the cached text representation."""
    body = _decoded_body(result)
    content_type = str(result.get("content_type") or "").lower()
    head = body[:512].lstrip().lower()
    if ("html" not in content_type and not head.startswith((b"<!doctype", b"<html"))
            and b"<html" not in head):
        return result
    handle, path = tempfile.mkstemp(suffix=".html")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(body)
        title, text = prepare_html.html_text(path)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    text = (text or "").strip()
    converted = dict(result)
    converted["text"] = text
    converted["bytes"] = len(text.encode("utf-8"))
    converted["classification"] = ("full_text" if len(text.split()) >= 20
                                   else "unreadable")
    converted["limitation"] = "" if text else "html_text_empty"
    return converted


def pdf_result(result, root):
    """Convert a fetched PDF body into cached evidence text."""
    body = _decoded_body(result)
    if not body[:4] == b"%PDF":
        return result
    handle, path = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(body)
        extraction = resolve_dois.extract_pdf(path, root)
        folder = extraction.get("dir") or ""
        text = ""
        if folder:
            try:
                with open(os.path.join(folder, "text.txt"), encoding="utf-8") as src:
                    text = src.read()
            except OSError:
                text = ""
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    converted = dict(result)
    converted["text"] = text
    converted["bytes"] = len(text.encode("utf-8"))
    converted["classification"] = "full_text" if text.strip() else "unreadable"
    if not text.strip():
        converted["limitation"] = "pdf_text_empty"
    return converted


def _archived_result(url):
    """Try the exact submitted URL's closest archive capture."""
    snapshot = wayback.archived_snapshot(
        url, fetch=lambda target, **kwargs: safe_fetch.fetch(target, **kwargs))
    if snapshot is None:
        return None
    result = safe_fetch.fetch(snapshot["snapshot_url"], include_body=True,
                              max_bytes=5_000_000)
    return snapshot, result


def fetch_urls(root, urls, limit=0, allow_wayback=True):
    fetched = {"fetched": 0, "cached": 0, "empty": 0, "blocked": 0}
    items = list(urls.items())[:limit] if limit else list(urls.items())
    for url, rid in items:
        text, _ = web_cache.text_for(root, url)
        if text:
            fetched["cached"] += 1
            continue
        raw = safe_fetch.fetch(url, include_body=True, max_bytes=5_000_000)
        result = html_result(pdf_result(raw, root))
        if "html" in str(result.get("content_type") or "").lower():
            raw_html = _decoded_body(raw).decode("utf-8", "replace")
            for pdf_url in pdf_discovery.discover_pdf_links(raw_html,
                                                            result.get("final_url") or url)[:2]:
                pdf_attempt = pdf_result(safe_fetch.fetch(pdf_url, include_body=True,
                                                           max_bytes=20_000_000), root)
                if pdf_attempt.get("text"):
                    pdf_attempt["pdf_discovered_from"] = url
                    pdf_attempt["pdf_url"] = pdf_url
                    result = pdf_attempt
                    fetched["pdf_discovered"] = fetched.get("pdf_discovered", 0) + 1
                    break
        if allow_wayback and (not result.get("text") or result.get("limitation")):
            archived = _archived_result(url)
            if archived is not None:
                snapshot, archived_result = archived
                converted = html_result(pdf_result(archived_result, root))
                if converted.get("text"):
                    converted["archived_copy"] = snapshot
                    result = converted
                    fetched["archived"] = fetched.get("archived", 0) + 1
        if not result.get("text") or result.get("classification") != "full_text":
            raw_html = _decoded_body(raw).decode("utf-8", "replace") if "raw" in locals() else ""
            for fallback_url in retrieval_fallbacks.alternate_urls(url, raw_html)[:3]:
                converted = html_result(pdf_result(safe_fetch.fetch(
                    fallback_url, include_body=True, max_bytes=5_000_000), root))
                if converted.get("text"):
                    converted["fallback_url"] = fallback_url
                    converted["fallback_route"] = "alternate_url"
                    result = converted
                    fetched["fallback_retrieved"] = fetched.get("fallback_retrieved", 0) + 1
                    break
        if (not result.get("text") or result.get("classification") != "full_text") and "raw" in locals():
            raw_html = _decoded_body(raw).decode("utf-8", "replace")
            for api_url in retrieval_fallbacks.embedded_data_urls(raw_html, url)[:1]:
                api_response = safe_fetch.fetch(api_url, include_body=True, max_bytes=5_000_000)
                try:
                    payload = json.loads(_decoded_body(api_response).decode("utf-8", "replace"))
                except (ValueError, UnicodeDecodeError):
                    continue
                text = retrieval_fallbacks.json_text(payload)
                if text:
                    result = dict(api_response)
                    result.update({"text": text, "classification": "full_text",
                                   "fallback_url": api_url,
                                   "fallback_route": "embedded_api",
                                   "bytes": len(text.encode("utf-8")), "limitation": ""})
                    fetched["fallback_retrieved"] = fetched.get("fallback_retrieved", 0) + 1
                    break
        web_cache.store(root, url, result)
        fetched["fetched"] += 1
        if result.get("limitation") or not result.get("text"):
            fetched["blocked"] += 1
        if not result.get("text"):
            fetched["empty"] += 1
    return fetched


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-wayback", action="store_true",
                    help="do not try an archived capture of a blocked URL")
    args = ap.parse_args()
    root = os.path.abspath(args.batch)
    urls = task_urls(root)
    if args.dry_run:
        print(json.dumps({"urls": len(urls)}, indent=1))
        return 0
    print(json.dumps({"urls": len(urls),
                      **fetch_urls(root, urls, args.limit,
                                   allow_wayback=not args.no_wayback)},
                     indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
