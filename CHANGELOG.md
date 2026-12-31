# Changelog

## Unreleased

- R237 privacy-first batch inputs: `privacy_sanitize.py` now removes cover sheets, metadata, header/footer text and unreferenced media, redacts repeated PDF running headers, assigns anonymous paper IDs with an off-root identity map, and fails on residual identity tokens. Batch preparation must read `ROOT/input` only.
- R236 uncited claim verification: default-on factual-accuracy layer with `claim_factcheck.py emit/record/apply/status`, evidence-bound verdicts, `V#` findings, opt-out recording and separate review/summary/ledger/batch-report output.
- R235 non-English search gate: `native_query.py plan --emit` finds unresolved likely other-language works of any kind, `gate` exits nonzero until their native routes are completed, `set_route` syncs the registry record, and `validate_batch` warns about unfinished routes.
- R233/R234 follow-ups from the real rerun: formatting candidates now keep `span` identity and dedupe rerun records (clearing the duplicate-formatting warnings), and `resolve_unsupplied.py` runs group lookups concurrently with parent-merged caches and an optional deadline.
- R232 false-absence hardening after the real rerun: translated/issue-level host matches and a DOI pointing to another title are no longer treated as decisive absence (`search_incomplete` / `citation_conflict` instead of `confirmed_absent`). Added regression tests and corrected the smoke-rehearsal placement note.
- R231 time-boxed batch workflow: SKILL/BATCH_ADDENDUM now require a bounded acquisition wave before independent reviews, background acquisition and reappraisal for late sources. Added `smoke_rehearsal.py` (DOCX+PDF, non-P IDs, short per-work timeout) and a regression test.
- R230 canonical findings and counters: `render_review.py` now normalizes `retrieval_attempt` / `not_judged_reason` and atomically persists the canonical findings state when rendering from an inventory; a second render is byte-stable. `link_states.block_from_report` now includes `login-page` rows in blocked archive subtotals.
- R229 citation census: `citation_census.sync_to_inventory()` resolves stale candidate IDs through final inventory occurrences (`source_candidate_id` / marker evidence), so strict inventory validation no longer requires manual edits to `candidates.json` after split/merge/renumber.
- R228 paper discovery: shared `batch_paths` helpers now use the manifest and paper/work evidence instead of `P*` prefixes; 17 batch scripts and bounded-screen discovery were updated. Participant-derived folder names such as `01-…` no longer silently skip stages.
- R227 nonexistence efficiency: `confirm_nonexistence.py` now runs unresolved works concurrently with per-work and wall-clock timeouts, records deadline-skipped works as `search_incomplete`, and reuses the shared resolver/search/link caches.
- R226 acquisition reliability: `fetch_open_sources.py` now runs each work in a killable child process with a hard per-work timeout, writes results atomically as they finish, and no longer blocks behind a 25-work slice barrier. Timeouts are recorded as `work_timeout` limitations and remain retryable.
- Removed the automatic update-check mechanism (`update_check.py`, its review preflight, the installer `--check` paths and update-state handling). `instrument.py --stamp` now prints the scope-block version/commit without network access.
- R200 public history scrub completed: all report identifiers, internal batch paths and review-specific case narratives were removed from the public tree and history; branches and tags were rewritten and force-pushed; the docs guard, three test suites and a fresh-clone audit passed.

## 1.1.2

- Release maintenance and source-fidelity skill updates.

## 1.1.1

- Release maintenance and source-fidelity skill updates.

## 1.1.0

- Release maintenance and source-fidelity skill updates.

## 1.0.0

- Initial public release of the source-fidelity skills package.

## Earlier verification (archived from `docs/STATE.md`)

Historical verification notes were retained in the private review workspace during the R200 scrub.
