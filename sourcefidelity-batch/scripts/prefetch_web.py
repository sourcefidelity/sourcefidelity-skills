#!/usr/bin/env python3
"""Bounded preparation-stage web prefetch for URL-bearing cited works.

    prefetch_web.py --batch ROOT [--limit 20]

Only works with no supplied copy/extraction and a URL are fetched; the web
cache is the evidence store, and `_work/web-prefetch.json` records the attempt
(status, URL, limitation) for every work. This is not a search engine: a
URL-less reference is left to the host search/worker policy.
"""
from __future__ import annotations
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "sourcefidelity-shared"))
import fetch_web_sources as fws
import web_cache
from sourcefidelity_core import web_candidates


def candidates(root):
    works = json.load(open(os.path.join(root, "source_registry.json"), encoding="utf-8")).get("works", {})
    out = []
    for key, record in works.items():
        if record.get("selected_representation") or record.get("supplied_file") or record.get("extraction"):
            continue
        if int(record.get("citation_count") or 0) <= 0:
            continue
        url = (record.get("identity") or {}).get("url") or ""
        if url:
            out.append((key, url))
    return out


def search_plan(root):
    """URL-less cited works that a host title search should cover."""
    works = json.load(open(os.path.join(root, "source_registry.json"), encoding="utf-8")).get("works", {})
    plan = []
    for key, record in works.items():
        if record.get("selected_representation") or record.get("supplied_file") or record.get("extraction"):
            continue
        if int(record.get("citation_count") or 0) <= 0:
            continue
        identity = record.get("identity") or {}
        if identity.get("url"):
            continue
        title = identity.get("title") or ""
        if not title:
            continue
        plan.append({"source_key": key, "title": title,
                     "author": identity.get("author", ""),
                     "year": identity.get("year", ""),
                     "query": " ".join(part for part in
                                       (title, identity.get("author", ""),
                                        identity.get("year", "")) if part)[:300]})
    return plan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-wayback", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--search-plan", action="store_true",
                    help="write URL-less title queries to _work/web-search-plan.json")
    ap.add_argument("--apply-results", default="",
                    help="JSON list of {source_key,url} discovered by host search")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.batch)
    if args.apply_results:
        results = json.load(open(args.apply_results, encoding="utf-8"))
        if isinstance(results, dict):
            results = results.get("results") or results.get("works") or []
        import registry_store

        registry = json.load(open(os.path.join(root, "source_registry.json"), encoding="utf-8"))
        works = registry.get("works", {})
        grouped = {}
        for row in results:
            if isinstance(row, dict) and row.get("source_key"):
                grouped.setdefault(row["source_key"], []).append(row)
        urls = {}
        rejected = []
        ambiguous = []
        for key, rows in grouped.items():
            record = works.get(key) or {}
            reference = {**(record.get("identity") or {}),
                         "url": (record.get("identity") or {}).get("url", "")}
            ranked = web_candidates.rank(reference, rows)
            for row in ranked:
                if row["status"] == "accepted":
                    urls[row["url"]] = key
                elif row["status"] in ("ambiguous", "alternate_repost"):
                    ambiguous.append({"source_key": key, "url": row["url"],
                                      "status": row["status"], "score": row["score"]})
                else:
                    rejected.append({"source_key": key, "url": row["url"],
                                     "status": row["status"], "reason": row["reason"]})
        fws.fetch_urls(root, urls, allow_wayback=True)

        def update(payload):
            records = payload.setdefault("works", {})
            for url, key in urls.items():
                record = records.get(key)
                if record:
                    record.setdefault("identity", {})["url"] = url
            return sorted(urls.values())

        registry_store.mutate(root, update)
        print(json.dumps({"applied_urls": len(urls), "ambiguous": ambiguous,
                          "rejected": rejected}, indent=1))
        return 0
    if args.search_plan:
        plan = search_plan(root)
        path = os.path.join(root, "_work", "web-search-plan.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump({"schema": "web-search-plan-v1", "works": plan},
                  open(path, "w", encoding="utf-8"), indent=1)
        print(json.dumps({"url_less_works": len(plan)}, indent=1))
        return 0
    items = candidates(root)
    if args.limit:
        items = items[: args.limit]
    report = {"schema": "web-prefetch-v1", "attempted": 0, "full_text": 0,
              "limited": 0, "works": {}}
    def fetch(item):
        key, url = item
        text, meta = web_cache.text_for(root, url)
        if not text:
            fws.fetch_urls(root, {url: key}, allow_wayback=not args.no_wayback)
            text, meta = web_cache.text_for(root, url)
        return key, url, text, meta

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(fetch, item) for item in items]
        for future in as_completed(futures):
            key, url, text, meta = future.result()
            report["attempted"] += 1
            report["works"][key] = {"url": url, "status": meta.get("status"),
                                    "final_url": meta.get("final_url", url),
                                    "classification": meta.get("classification", "unavailable"),
                                    "limitation": meta.get("limitation", "")}
            if text and meta.get("classification") == "full_text":
                report["full_text"] += 1
            else:
                report["limited"] += 1
    path = os.path.join(root, "_work", "web-prefetch.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(report, open(path, "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != "works"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
