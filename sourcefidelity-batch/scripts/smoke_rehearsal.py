#!/usr/bin/env python3
"""Time-boxed DOCX+PDF smoke rehearsal.

    python3 -I smoke_rehearsal.py [--out DIR] [--budget SECONDS]

Creates a tiny synthetic batch with non-P paper IDs (one DOCX, one PDF), runs
prepare_batch.py, then runs the open-access stage with a short hard timeout and
checks that review inputs are already available regardless of acquisition.
No real source is acquired; the rehearsal never turns a timeout into absence.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import fetch_open_sources as fos  # noqa: E402

PAPER_TEXT = (
    "Smith (2020) argues that community media policy shapes local "
    "broadcasting in important ways."
    "\n\nReferences\n\n"
    "Smith, J. (2020). Community media policy. Journal of Media, 1(1), 1-2."
)


def _write_docx(path):
    paragraphs = "".join(
        f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in PAPER_TEXT.split("\n"))
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/'
           'wordprocessingml/2006/main"><w:body>' + paragraphs +
           "</w:body></w:document>")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)


def _write_pdf(path):
    import pymupdf
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), PAPER_TEXT, fontsize=10)
    document.save(str(path))
    document.close()


def rehearse(out_dir=None, budget_seconds=30):
    out = Path(out_dir or tempfile.mkdtemp(prefix="sf-smoke-")).resolve()
    papers = out / "papers"
    batch = out / "batch"
    papers.mkdir(parents=True, exist_ok=True)
    _write_docx(papers / "01-alpha.docx")
    _write_pdf(papers / "02-beta.pdf")

    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "prepare_batch.py"),
         "--papers", str(papers), "--out", str(batch)],
        capture_output=True, text=True, timeout=budget_seconds)
    prepare_seconds = round(time.monotonic() - started, 2)
    if proc.returncode != 0:
        return {"ok": False, "stage": "prepare", "error": (proc.stderr or proc.stdout)[-500:]}

    with open(batch / "batch_manifest.tsv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    pids = [row["paper_id"] for row in rows]
    prepared = {pid: (batch / "_work" / pid / "candidates.json").is_file()
                for pid in pids}
    if len(pids) != 2 or not all(prepared.values()) or any(pid.startswith("P") for pid in pids):
        return {"ok": False, "stage": "manifest", "pids": pids, "prepared": prepared}

    registry = {"works": {
        "smoke-slow": {"citation_count": 1, "identity": {
            "title": "Community media policy", "author": "Smith, J.", "year": "2020"}},
        "smoke-fast": {"citation_count": 1, "identity": {
            "title": "Local broadcasting history", "author": "Roe, A.", "year": "2019"}},
    }}
    (batch / "source_registry.json").write_text(json.dumps(registry), encoding="utf-8")
    started_acq = time.monotonic()
    summary = fos.collect(str(batch), workers=2, work_timeout=0.8,
                          deadline_seconds=budget_seconds)
    acquisition_seconds = round(time.monotonic() - started_acq, 2)
    index_path = batch / "_work" / "open_sources.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    timed_out = sum(1 for row in index.values() if row.get("timed_out"))
    ok = (summary.get("processed", 0) == 2
          and all(prepared.values())
          and acquisition_seconds <= budget_seconds + 5
          and timed_out <= summary.get("processed", 0))
    report = {"ok": bool(ok), "pids": pids, "prepared": prepared,
              "prepare_seconds": prepare_seconds,
              "acquisition_seconds": acquisition_seconds,
              "processed": summary.get("processed", 0),
              "open_text": summary.get("open_text", 0),
              "timed_out": timed_out,
              "deadline_reached": summary.get("deadline_reached", False),
              "budget_seconds": budget_seconds, "out": str(out)}
    (out / "smoke_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="")
    parser.add_argument("--budget", type=int, default=30)
    args = parser.parse_args(argv)
    report = rehearse(args.out or None, args.budget)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
