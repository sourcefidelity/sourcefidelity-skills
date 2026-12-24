#!/usr/bin/env python3
"""Fetch open-access copies for unresolved works, once each, into `_work/_open/`.

    python3 -I fetch_open_sources.py --batch ROOT [--limit N] [--dry-run]

For every registry work with no supplied copy it asks the keyless providers in
order — OpenAlex (OA location), Internet Archive (scanned text), Gallica (OCR) —
and then Lantern for a catalogue record. Fetched text is stored with its
classification; only `full_text` pages become windows in `make_task.py`. The
index is `_work/open_sources.json`; a blocked or lending-only result is recorded
as a limitation, never as evidence.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import urllib.parse
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import safe_fetch  # noqa: E402
import web_cache  # noqa: E402
from retrieval import providers, transport  # noqa: E402
REVIEW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sourcefidelity-review", "scripts")
if REVIEW not in sys.path:
    sys.path.insert(0, REVIEW)
SHARED = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sourcefidelity-shared")
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)
import resolve_dois  # noqa: E402
from sourcefidelity_core import acquisition as core_acquisition  # noqa: E402
from sourcefidelity_core.work_identity import normal_doi  # noqa: E402


# Windows pipes stdout through the ANSI code page, which cannot encode CJK
# paths, names or quoted passages; emit UTF-8 so a redirected run cannot fail.
def _utf8_streams():
    """Reconfigure stdout/stderr to UTF-8 where the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_streams()



def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def registry_works(root):
    return load(os.path.join(root, "source_registry.json"), {}).get("works", {})


def citation_eligible(record, key="", allowlist=None):
    """R192: cited occurrence membership decides OA eligibility."""
    if allowlist and key in allowlist:
        return True
    if "cited_occurrences" in record:
        return bool(record.get("cited_occurrences"))
    if "cited_r_ids" in record:
        return bool(record.get("cited_r_ids"))
    if "citation_count" in record:
        return int(record.get("citation_count") or 0) > 0
    return True  # legacy records without membership data stay eligible


def identity_of(record):
    ident = record.get("identity") or {}
    raw_doi = str(ident.get("doi") or "")
    doi = normal_doi(raw_doi)
    if not doi and raw_doi.strip().startswith("10."):
        doi = raw_doi.strip()
    if not doi:
        doi = normal_doi(ident.get("url") or "")
    return {
        "title": ident.get("title") or ident.get("container_title") or "",
        "author": ident.get("author") or "",
        "year": ident.get("year") or "",
        "url": ident.get("url") or "",
        "doi": doi,
    }


def store_text(root, key, provider, access_url, text, classification):
    folder = os.path.join(root, "_work", "_open", key)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "text.txt"), "w", encoding="utf-8") as handle:
        handle.write(text)
    meta = {"provider": provider, "access_url": access_url,
            "classification": classification, "chars": len(text)}
    with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as handle:
        json.dump(meta, handle, ensure_ascii=False, indent=1)
    return {"provider": provider, "access_url": access_url,
            "text_path": os.path.join(folder, "text.txt"),
            "classification": classification}


def classify_extracted(text):
    """A PDF extraction with page markers is full text even if an article uses words like 'lending'."""
    if "=== PDF p" in (text or "") and len((text or "").split()) >= 300:
        return "full_text"
    return web_cache.classify_text(text or "")


def try_text(provider_name, url):
    text, result = transport.get_text(url, provider_name)
    if not text:
        return {"provider": provider_name, "access_url": url,
                "limitation": result.get("limitation", "empty")}
    classification = web_cache.classify_text(text)
    return {"provider": provider_name, "access_url": url,
            "classification": classification, "text": text}


def pdf_identity_ok(text, record):
    """A cheap front-matter identity gate for an acquired PDF."""
    identity = (record or {}).get("identity") or {}
    title = identity.get("title") or ""
    author = identity.get("author") or ""
    year = str(identity.get("year") or "")
    head = (text or "")[:12000].casefold()
    words = [word for word in re.findall(r"[a-z0-9]{4,}", title.casefold())]
    significant = set(words) - {"from", "with", "that", "this", "their", "into", "about"}
    title_hits = sum(1 for word in significant if word in head)
    surname = re.split(r"[, ]", author.strip())[0].casefold() if author.strip() else ""
    author_hit = bool(surname and surname in head)
    year_hit = bool(year and year in head)
    if significant and title_hits < max(2, len(significant) // 2):
        return False, "title_mismatch"
    if surname and not author_hit and not (year_hit and title_hits >= 2):
        return False, "author_mismatch"
    return True, ""


def try_pdf(provider_name, url, record=None):
    """Download a PDF location, extract text, validate identity, classify it."""
    try:
        result = safe_fetch.fetch(url, include_body=True, max_bytes=50_000_000)
        body = result.get("body") or b""
        if body[:4] != b"%PDF":
            return {"provider": provider_name, "access_url": url,
                    "limitation": "not_pdf"}
        with tempfile.TemporaryDirectory(prefix="sf-oa-pdf-") as tmp:
            path = os.path.join(tmp, "source.pdf")
            with open(path, "wb") as handle:
                handle.write(body)
            extraction = resolve_dois.extract_pdf(path, tmp)
            directory = extraction.get("dir") or ""
            text = ""
            if directory:
                text_path = os.path.join(directory, "text.txt")
                if os.path.exists(text_path):
                    text = open(text_path, encoding="utf-8", errors="replace").read()
        if not text:
            return {"provider": provider_name, "access_url": url,
                    "limitation": "pdf_text_empty"}
        ok, reason = pdf_identity_ok(text, record)
        if not ok:
            return {"provider": provider_name, "access_url": url,
                    "limitation": reason}
        return {"provider": provider_name, "access_url": url,
                "classification": classify_extracted(text), "text": text}
    except Exception as exc:  # noqa: BLE001 - acquisition failure is a limitation
        return {"provider": provider_name, "access_url": url,
                "limitation": type(exc).__name__}


def pdf_links(text, base_url):
    """Absolute PDF/download links from a repository landing page."""
    links = []
    for href in re.findall(r'href=["\']([^"\']+)["\']', text or "", re.I):
        href = href.strip()
        if not re.search(r'(?:\.pdf(?:[?#]|$)|/download(?:[?#]|$))', href, re.I):
            continue
        links.append(urllib.parse.urljoin(base_url, href))
    return list(dict.fromkeys(links))


def try_landing(provider_name, url):
    """Fetch an HTML landing page and return its PDF candidates."""
    text, result = transport.get_text(url, provider_name)
    if not text:
        return [], {"provider": provider_name, "access_url": url,
                    "limitation": result.get("limitation", "empty")}
    links = pdf_links(text, str(result.get("final_url") or url))
    return links, {"provider": provider_name, "access_url": url,
                   "classification": web_cache.classify_text(text)}


def resolve(record):
    """Best open copy for one registry work, or a recorded limitation."""
    ident = identity_of(record)
    title = ident["title"]
    if not title:
        return {"provider": "", "limitation": "no_title"}
    if ident.get("doi"):
        try:
            import tempfile
            with tempfile.TemporaryDirectory(prefix="sf-oa-") as tmp:
                acquired = resolve_dois.resolve_copy(ident["doi"], tmp)
                pdf = acquired.get("pdf") or ""
                if pdf and os.path.exists(pdf):
                    extraction = resolve_dois.extract_pdf(pdf, tmp)
                    directory = extraction.get("dir") or ""
                    if directory:
                        path = os.path.join(directory, "text.txt")
                        if os.path.exists(path):
                            text = open(path, encoding="utf-8", errors="replace").read()
                            if classify_extracted(text) == "full_text":
                                return {"provider": "doi:" + str(acquired.get("resolver") or "resolver"),
                                        "access_url": acquired.get("final_url") or "",
                                        "classification": "full_text", "text": text}
        except Exception:
            pass
    oa = (providers.openalex_by_doi(ident["doi"])
          if ident.get("doi") else providers.openalex_search(
              title, ident["author"], ident["year"]))
    if not oa.get("access_url") and ident.get("doi"):
        oa = providers.openalex_search(title, ident["author"], ident["year"])
    urls = []
    if oa.get("access_url"):
        urls.append(("openalex", oa["access_url"], "landing"))
    for location in oa.get("locations") or []:
        if location.get("pdf_url"):
            urls.append(("openalex_location", location["pdf_url"], "pdf"))
        if location.get("landing_page_url"):
            urls.append(("openalex_location", location["landing_page_url"], "landing"))
    if ident.get("url") and not re.search(r"doi\.org|^doi:", ident["url"], re.I):
        url = ident["url"]
        kind = "pdf" if re.search(r"\.pdf(?:[?#]|$)", url, re.I) else "landing"
        urls.append(("submitted_url", url, kind))
    if ident.get("doi", "").startswith("10.3390") and hasattr(resolve_dois, "_mdpi_file_server_urls"):
        for url in resolve_dois._mdpi_file_server_urls(ident["doi"]):
            urls.append(("mdpi_file_server", url, "pdf"))
    if ident.get("doi"):
        epmc = providers.europepmc_by_doi(ident["doi"])
        if epmc.get("access_url"):
            urls.append(("europepmc", epmc["access_url"], "xml"))
        for url in providers.crossref_pdf_links(ident["doi"]):
            urls.append(("crossref", url, "pdf"))
    seen = set()
    for provider_name, url, kind in urls:
        if url in seen:
            continue
        seen.add(url)
        if kind == "xml":
            text, result = transport.get_text(url, provider_name)
            if text and len(text.split()) >= 300:
                return {"provider": provider_name, "access_url": url,
                        "classification": "full_text", "text": text}
            continue
        attempt = try_text(provider_name, url)
        if attempt.get("classification") == "full_text":
            return attempt
        if kind == "pdf" or re.search(r'\.pdf(?:[?#]|$)', url, re.I):
            pdf_attempt = try_pdf(provider_name, url)
            if pdf_attempt.get("classification") == "full_text":
                return pdf_attempt
        links, _attempt = try_landing(provider_name, url)
        for pdf_url in links:
            if pdf_url in seen:
                continue
            seen.add(pdf_url)
            nested = try_pdf("repository_pdf", pdf_url, record)
            if nested.get("classification") == "full_text":
                return nested
    ia = providers.ia_search(title, ident["year"])
    if ia.get("classification") == "full_text" and ia.get("text_url"):
        attempt = try_text("internet_archive", ia["text_url"])
        if attempt.get("classification") == "full_text":
            return attempt
    gallica = providers.gallica_search(title, ident["author"], ident["year"])
    for record in gallica.get("records") or []:
        if record.get("ark"):
            text = providers.gallica_text(record["ark"]).get("text") or ""
            if text and web_cache.classify_text(text) == "full_text":
                return {"provider": "gallica", "access_url": record["access_url"],
                        "classification": "full_text", "text": text}
            break
    lantern = providers.lantern_search(title)
    limitation = (oa.get("limitation") or ia.get("limitation")
                  or gallica.get("limitation") or lantern.get("limitation") or "no_open_copy")
    return {"provider": "lantern" if lantern.get("found") else "",
            "access_url": (lantern.get("records") or [{}])[0].get("access_url", ""),
            "limitation": limitation}


def _worker_main():
    """Internal CLI worker: read one registry record and print its result."""
    try:
        record = json.load(sys.stdin)
    except ValueError as exc:
        json.dump({"provider": "", "access_url": "",
                   "limitation": "worker_input:" + type(exc).__name__}, sys.stdout)
        return 0
    try:
        result = resolve(record)
    except Exception as exc:  # noqa: BLE001 - report the failure as a limitation
        result = {"provider": "", "access_url": "",
                  "limitation": "worker_error:" + type(exc).__name__}
    json.dump(result, sys.stdout, ensure_ascii=False)
    return 0


def _resolve_with_timeout(record, timeout):
    """Run one work in a killable child process; return a limitation on timeout."""
    if not timeout or timeout <= 0:
        return resolve(record)
    try:
        proc = subprocess.run(
            [sys.executable, "-I", os.path.abspath(__file__), "--worker"],
            input=json.dumps(record, ensure_ascii=False), capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=float(timeout))
    except subprocess.TimeoutExpired:
        return {"provider": "", "access_url": "", "limitation": "work_timeout",
                "timed_out": True}
    if proc.returncode != 0:
        return {"provider": "", "access_url": "", "limitation": "worker_failed",
                "detail": (proc.stderr or "")[-200:]}
    try:
        result = json.loads(proc.stdout)
    except ValueError:
        return {"provider": "", "access_url": "", "limitation": "worker_bad_output",
                "detail": (proc.stderr or proc.stdout or "")[-200:]}
    return result if isinstance(result, dict) else {
        "provider": "", "access_url": "", "limitation": "worker_bad_output"}


def collect(root, limit=0, dry_run=False, only=(), workers=1, slice_size=25,
            deadline_seconds=0, work_timeout=120):
    started = time.monotonic()
    works = registry_works(root)
    allowlist_path = os.path.join(root, "_work", "uncited-allowlist.json")
    try:
        allowlist = set(load(allowlist_path, {}))
    except (TypeError, ValueError):
        allowlist = set()
    index_path = os.path.join(root, "_work", "open_sources.json")
    os.makedirs(os.path.dirname(index_path), exist_ok=True)
    index = load(index_path, {})
    if not isinstance(index, dict):
        index = {}
    retry_keys = {
        key for key, entry in index.items()
        if isinstance(entry, dict)
        and str(entry.get("classification") or "") == "unavailable"
        and core_acquisition.failure_class(
            entry.get("http_status"), entry.get("limitation", ""),
            entry.get("fetch_state", "")) == "transient"
        and int(entry.get("attempts") or 1) < core_acquisition.MAX_TRANSIENT_ATTEMPTS
    }
    eligible = []
    uncited = 0
    for key, record in works.items():
        if only and key not in only:
            continue
        if not citation_eligible(record, key, allowlist):
            uncited += 1
            continue
        if (record.get("selected_representation") or record.get("supplied_file")
                or record.get("extraction")):
            continue
        if key in index and key not in retry_keys:
            continue
        if not identity_of(record)["title"]:
            continue
        eligible.append((key, record))
    workers = max(1, int(workers or 1))
    work_timeout = max(0.0, float(work_timeout or 0))
    found = sum(1 for value in index.values()
                if value.get("classification") == "full_text")
    limited = len(index) - found
    processed = 0
    deadline_reached = False

    def write_index():
        temporary = index_path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(index, handle, ensure_ascii=False, indent=1)
        os.replace(temporary, index_path)

    def record_result(key, result):
        nonlocal found, limited, processed
        if result.get("text"):
            prior_attempts = int((index.get(key) or {}).get("attempts") or 0)
            index[key] = store_text(root, key, result["provider"],
                                    result["access_url"], result["text"],
                                    result["classification"])
            index[key]["attempts"] = prior_attempts
            found += 1
        else:
            limitation = result.get("limitation", "")
            index[key] = {"provider": result.get("provider", ""),
                          "access_url": result.get("access_url", ""),
                          "classification": "unavailable",
                          "limitation": limitation,
                          "attempts": int((index.get(key) or {}).get("attempts") or 0) + 1,
                          "failure_class": core_acquisition.failure_class(
                              result.get("http_status"), limitation,
                              result.get("fetch_state", ""))}
            if result.get("timed_out"):
                index[key]["timed_out"] = True
            limited += 1
        processed += 1
        write_index()

    if dry_run:
        for _key, record in eligible:
            resolve(record)
            processed += 1
    else:
        pending = deque(eligible)
        active = {}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while pending or active:
                while pending and len(active) < workers:
                    if deadline_seconds and time.monotonic() - started >= deadline_seconds:
                        deadline_reached = True
                        pending.clear()
                        break
                    key, record = pending.popleft()
                    timeout = work_timeout
                    if deadline_seconds:
                        remaining = deadline_seconds - (time.monotonic() - started)
                        if remaining <= 0:
                            deadline_reached = True
                            pending.clear()
                            break
                        timeout = min(timeout, remaining) if timeout > 0 else remaining
                    active[pool.submit(_resolve_with_timeout, record, timeout)] = key
                if not active:
                    break
                done, _ = wait(active, timeout=1.0, return_when=FIRST_COMPLETED)
                for future in done:
                    key = active.pop(future)
                    try:
                        result = future.result()
                    except Exception as exc:  # noqa: BLE001 - one work cannot stop the batch
                        result = {"provider": "", "access_url": "",
                                  "limitation": type(exc).__name__}
                    record_result(key, result)
                if deadline_seconds and time.monotonic() - started >= deadline_seconds:
                    deadline_reached = True
                    pending.clear()
        write_index()
    result = {"works": len(works), "eligible": len(eligible),
              "retryable": len(retry_keys),
              "processed": processed, "open_text": found, "limited": limited,
              "uncited_skipped": uncited, "dry_run": dry_run,
              "workers": workers, "work_timeout": work_timeout,
              "slice_size": max(1, int(slice_size or 25)),
              "deadline_reached": deadline_reached,
              "wall_seconds": round(time.monotonic() - started, 3)}
    Path(os.path.join(root, "_work", "acquisition_metrics.json")).write_text(
        json.dumps({"schema": "acquisition-metrics-v1", **result}, indent=1) + "\n",
        encoding="utf-8")
    return result


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if list(argv) == ["--worker"]:
        return _worker_main()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="",
                    help="comma-separated source keys; default all unresolved works")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--slice-size", type=int, default=25,
                    help="retained for compatibility; results stream per work now")
    ap.add_argument("--deadline-seconds", type=int, default=900,
                    help="wall-clock budget; 0 means no deadline")
    ap.add_argument("--work-timeout", type=int, default=120,
                    help="hard per-work timeout in seconds; 0 disables the child process")
    args = ap.parse_args(argv)
    only = tuple(part.strip() for part in args.only.split(",") if part.strip())
    print(json.dumps(collect(os.path.abspath(args.batch), args.limit,
                             args.dry_run, only, args.workers,
                             args.slice_size, args.deadline_seconds,
                             args.work_timeout), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
