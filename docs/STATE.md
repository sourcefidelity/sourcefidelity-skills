# Current state

**Last updated:** 2026-12-11
**Authority:** This file owns current truth: what is implemented, what was verified, and what remains limited or risky. It is a snapshot, not a session log. Work order is `docs/PLAN.md`; design is `docs/ARCHITECTURE.md`; release history is `CHANGELOG.md`; completed-plan evidence is `docs/PLAN_ARCHIVE.md`.

## 1. Current status

| Item | Value |
|---|---|
| Branch | `codex/sourcefidelity-dev`; stable `main` is `v1.1.2` |
| Source version | `1.1.2` (`VERSION`); dev branch, no new release tag |
| Scope | APA 7 only; 15,000-word target; no other citation styles or thesis topology |
| Latest published release | `v1.1.2`, with the release asset and `sha256` recorded in `latest.json` on `main` |
| Installed copy | `~/.dsh/skills`, version `1.1.2`, channel `dev`; shared core included; shared venv intact |
| Test suites | **751 pipeline tests pass**. Style and PDF suites pass. |
| Docs check | `scripts/check_docs.py` passes. Two `ARCHITECTURE.md` section-size warnings remain; the former `STATE.md` logging warning is resolved. |
| Current work | R176–R179 documentation reconciliation completed; implementation rows remain in `docs/PLAN.md` §1.2–§1.5. |

The package contains the review, batch and reappraisal skills; the shared core; the dossier-first workflow; source pack, retrieval, formatting and reading-gate stages; and the weekly update check with the release installer. The review method is canonical in each skill's `REVIEW_PROTOCOL.md`; `GLOSSARY.md` defines the shared vocabulary.

## 2. Verification record

| What | How it was verified | Result |
|---|---|---|
| Pipeline regressions | `python -I sourcefidelity-batch/scripts/test_pipeline.py` | 751 passed, 2026-12-11 |
| Style and PDF suites | `test_style_signals.py`, `test_pdf_quality.py` | No failures |
| Docs check | `python scripts/check_docs.py` | Exit 0; warnings tracked by R176–R179 |
| Installed stamp | `update_check.py --stamp` in `~/.dsh/skills` | `sourcefidelity-review v1.1.2`, channel `dev` |
| Release metadata | `VERSION`, `latest.json`, `CHANGELOG.md` | All agree on `1.1.2`; no release made from this dev branch |
| Batch validation | `validate_batch.py --strict` on the 117-paper batch | Clean after the latest report reconciliation; source-use counts are report snapshots, not repository test fixtures |
| Link-audit reconciliation | Desktop report refresh | Class texts excluded from link counts/HL; invalid identifiers separated where the report schema supports it; remaining link-state work is R154–R158/R172 |
| Documentation audit | `docs/DOCS_AUDIT.md` | Drift findings and edit plan for R176–R179 |

No verification result here is a claim that every review judgment is correct. Judgments remain evidence-bound and human-auditable.

## 3. Known limitations and risks

| Item | Impact | Mitigation |
|---|---|---|
| Windows installer runtime unverified | The PowerShell installer is not exercised on a Windows machine | Run the isolated Windows check before a release that depends on it |
| Provider filters can interrupt long delegated runs | A high-reasoning model run can fail with a content filter while artifacts remain on disk | Resume from `_work/` in a new session; keep source reads targeted |
| Review artifacts are snapshots | Earlier reports are not retroactively corrected | Correct with an explicit logged edit or the reappraisal skill |
| Reading gate is deterministic | It cannot decide every misrepresentation | A gate finding must be adopted or rebutted with evidence; declined/inconclusive checks are leads, not absences |
| Recovery/retrieval stages are bounded | Some PDFs, blocked pages or archives will not be reached | Record the limitation and `Not Judged`; never infer absence from a failed fetch |
| Batch and single review retrieve differently | A batch may have fewer acquired copies than a full single review | Use the shared acquisition stages and record the difference |
| Long-form thesis topology is out of scope | Per-chapter references, TOC merging and note topology are unsupported | Keep the 15,000-word target; revisit only with a protocol change |
| Docs check is mechanical | It cannot verify that prose is true | Refresh `STATE.md`/`PLAN.md` at each release and after structural changes |

## 4. Maintenance

- Update this file after a verified change in status, test count, release state or limitation. Replace the affected row; do not append a dated session log.
- Keep §1 short and §2 to current facts and open rows. Move completed evidence to `CHANGELOG.md` or `docs/PLAN_ARCHIVE.md`.
- The version here must match `VERSION` and `latest.json`; `scripts/check_docs.py` enforces the release files, not the prose.
- Last verified commands: the three suites plus `python scripts/check_docs.py` from the repository root.
