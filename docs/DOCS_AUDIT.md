# Documentation drift audit

**Date:** 2026-12-11  
**Scope:** `AGENTS.md`, `README.md`, `CHANGELOG.md`, `GLOSSARY.md`, `docs/STATE.md`, `docs/HANDOFF.md`, `docs/PLAN.md`, `docs/ARCHITECTURE.md`, `docs/OPTIMIZATION_PLAN.md`, `docs/agents/*`, `docs/plans/*`, `docs/reviews/*`, and the three per-skill protocols/contracts.

This is an audit and edit plan, not a rewrite. No review behavior is changed by these edits.

**Resolution:** R176–R179 were implemented on 2026-12-11. This file remains as the historical audit record.

## Verification used

```text
pipeline suite: 751 tests, OK
docs check:     ok, 3 warnings
git HEAD:       ee81c17
VERSION:        1.1.2
```

`scripts/check_docs.py` warnings:

- `ARCHITECTURE.md` §3 is within 20% of its target.
- `STATE.md` §2 is 1,571 words, over its 1,200-word target.
- `STATE.md` §2 is 56% of the file; the status document has become a log.

## Findings

### 1. `docs/STATE.md` is stale and contradicts its own role

- Last updated **2026-11-29**; current work is 2026-12-11.
- Reports **735 pipeline tests**; current suite is **751**.
- §2 is a long historical verification log containing obsolete test counts (564, 566, 570, 574, 577, 585, 587, 674, 682, 697, 702, 709, 716, 721, 735). It violates its own maintenance rule and the docs-check warning.
- Says §2 keeps “current facts and the evidence for open rows (R6, R39, R46, R58/R60)”, but contains completed rows R43, R46, R48, R60, R69–R83, R89–R98 and old batch repairs.
- Scope row says “no glossary”, but `GLOSSARY.md` exists and is used by `docs/agents/domain.md`.
- Several limitations and status rows describe the pre-bounded/pre-retrieval state (R58 default, R35, R32, old batch totals). Some may still be true, but they need re-verification rather than remaining stale.
- Installed-copy and release rows are likely still correct but need re-stamping against the current install.

### 2. `docs/HANDOFF.md` is obsolete but presented as active continuation state

- Header dated **2026-11-22**.
- Names shared-core commit `b2e572c`; actual HEAD is `ee81c17`.
- Says 429 pipeline tests; current is 751.
- Says remote at `7548728`; actual remote is `ee81c17`.
- Current plan status R1–R31/R32–R39 is several generations behind the current R1–R175 plan.
- It is still listed in `AGENTS.md` as the cross-harness continuation document, so a new harness would follow obsolete instructions.

### 3. `docs/PLAN.md` mixes active work, completed history and stale measurements

- 197 table rows: 121 `Done`, 39 `Planned`, 15 `Pending`, 6 `Potential addition`, 5 `In progress`, plus long status strings.
- “Active work order” begins with completed R1–R120 rows; active and historical work are not separated.
- Status vocabulary is inconsistent: `Done`, `Done (source-limited)`, `Done (Option 1…)`, `Planned`, `Planned (post-publication)`, `Postponed`, `Blocked on a Windows machine`, `Potential addition`.
- Several completed rows carry stale batch totals:
  - R117 says Total A 657 / B 1,210.
  - R120 says Not Judged 415 and carries older `source_unreadable`/`model_abstained` counts.
  - R126 says 415 Not Judged; later work recovered three, leaving 412.
  - R130 says A 662→777; later duplicate cleanup reduced the total.
  - R120 still records `model_abstained 161` and `source_unreadable 182`, superseded by R126's canonical taxonomy and later reclassification.
- R157 is marked `Planned` although the Desktop link-count refresh was performed manually; the **skill implementation** is still missing, but the status conflates report edits with code.
- R159 is absent (an earlier report-only row was removed), which is harmless but makes ID history confusing.
- Overlap clusters need one owner per topic:
  - uncited continuation: P2.1, R134, R135, R149, R171.
  - uncited claims/status/coverage: R131, R153, R160–R168.
  - reference correspondence: R150–R153.
  - link audit: R154–R158, R172.
  - formatting body titles: R130, R169, R174, R175.
- Several rows remain “Potential addition” although they have been accepted into the active design (R131–R135); either promote them or move them to a deferred section.

### 4. `docs/ARCHITECTURE.md` is behind the code

- Last updated **2026-11-26**.
- Review table lists `hyperlink_audit.py` twice.
- Missing/under-described current stages:
  - `use_retrieved_sources.py` (PDF/JS/Wayback recovery)
  - `link_states.py`, `fetch_web_sources.py`, `prefetch_web.py`
  - `formatting_audit.py`/`formatting_apply.py` and their after-worker ordering
  - `reading_gate.py` split between source-independent locator checks and source-dependent wording checks (R173; planned)
  - `abstract_attention_pass.py`
  - `audit_task_freshness.py`, `coverage_metrics.py`
- The invariant “No Wayback probing by default” is true for the **link audit** but misleading for retrieval: `fetch_web_sources.py` uses Wayback by default when text is missing, and `use_retrieved_sources.py` has HTML Wayback fallback. The invariant needs to name the stage.
- §3 “Shared mechanisms” is near its word target; updates must move detail rather than append.
- §4 data flow predates the current retrieval/formatting/reference-audit stages.

### 5. Per-skill protocols have drifted

`sourcefidelity-review/REVIEW_PROTOCOL.md` is the most complete (453 lines). `sourcefidelity-batch/REVIEW_PROTOCOL.md` (451) and `sourcefidelity-reappraise/REVIEW_PROTOCOL.md` (441) differ materially:

- Batch protocol is missing:
  - “Challenge fallback” (search beyond a 202/401/403/cookie wall)
  - “Check a supplied DOI before the landing page”
- Reappraise protocol is missing:
  - those two sections
  - `web_only` identity outcome
  - route budget for closed-access works
  - current hyperlink/APA distinctions (print vs online, wrong-work, record-only, environment caveat)
- Protocol copies are not generated or hash-checked, so they will drift again.
- Some differences are intentional (reappraisal scope), but they need an explicit “shared sections are synced; local section is X” structure.

### 6. `AGENTS.md` and agent docs contain stale environment/ownership claims

- AGENTS says “GitHub has no direct route from this machine”; direct pushes have succeeded and the proxy is intermittent. The instruction should describe retry/proxy fallback, not a fixed no-route claim.
- `docs/agents/domain.md` references `docs/adr/` and optional `GLOSSARY-MAP.md`; neither exists. Saying “proceed silently” is acceptable, but the file is a generic template that suggests an ADR system not in use.
- `docs/agents/triage-labels.md` still refers to `mattpocock/skills` in its first column; the repo has forked/renamed ownership.
- `docs/agents/issue-tracker.md` describes GitHub issues, but GitHub connectivity is intermittent; it should point to the proxy/retry policy or mark issue ops as best-effort.

### 7. `GLOSSARY.md` is admission-centric and missing review terms

Current terms focus on admission, evidence eligibility, registry, bounded request and artifact transaction. Missing or undefined:

- Category A/B
- C/R/U/W/HL IDs
- Not Judged reasons/canonical taxonomy
- `possible_continuation`, `citation_scope_unresolved`
- `record_only`, `invalid_identifier`, `dead_with_archive`
- class-text exclusion
- provider-conflict tiers
- claim coverage / atomic claim
- reference-list correspondence
- U status taxonomy

`STATE.md` also says “no glossary”, contradicting the file’s existence.

### 8. `CHANGELOG.md` Unreleased is an append-only mini-log with stale totals

- Multiple rows repeat “Suite: 751 tests” and retain intermediate totals (415 Not Judged, 412, Supports 1168, B 1217) that later changes superseded.
- Entries are not ordered by a consistent date and include intermediate-plan progress that belongs in `PLAN.md`/`STATE.md`.
- It should keep user-visible release changes; intermediate counts and superseded totals should be removed or summarized.

### 9. Historical plans/reviews lack status banners

- `docs/plans/*` and `docs/reviews/APP_SKILL_PORT_REVIEW_2026-11-29.md` contain 2026-11 measurements (735 tests, old totals) but no consistent `Status: historical` marker.
- `docs/OPTIMIZATION_PLAN.md` is current-state-ish but says R46 closed; it overlaps `PLAN.md`.
- Either add a status banner/index or move them under `docs/archive/`.

## Edit plan

### Phase 1 — Restore current truth (P0)

1. Rewrite `docs/STATE.md` §1 with current HEAD, date, test count 751, docs-check status, install stamp and release state.
2. Replace §2 with at most 8 current/open rows; move completed verification to `CHANGELOG.md` or a new `docs/archive/VERIFICATION.md`.
3. Re-verify each remaining limitation; delete or mark resolved ones.
4. Fix the “no glossary” scope contradiction.
5. Either refresh `docs/HANDOFF.md` to current HEAD/status/next actions or move it to `docs/archive/HANDOFF-2026-11-22.md` and add a new short handoff.
6. Update `AGENTS.md` GitHub connectivity wording and docs map if HANDOFF is archived.

### Phase 2 — Plan hygiene (P0/P1)

1. Split `PLAN.md` into:
   - active (Planned/Pending/In progress),
   - accepted backlog (Potential),
   - completed history (Done) with a one-line outcome and link to evidence.
2. Normalize statuses to `Done`, `Planned`, `Pending`, `Deferred`, `Blocked`.
3. Reconcile all counts: remove intermediate batch totals from Done rows; keep the final verified count only where needed and date it.
4. Mark R157 as report-only completed vs skill implementation planned; split if needed.
5. Merge or designate one owner for each overlap cluster (uncited, link, formatting, reference correspondence).
6. Record missing R159 as a retired/renumber note if IDs must remain stable.

### Phase 3 — Protocol and architecture alignment (P1)

1. Choose `sourcefidelity-review/REVIEW_PROTOCOL.md` as canonical.
2. Add a small `scripts/check_protocol_sync.py` that compares shared sections between the three protocols and either:
   - generates the batch/reappraise copies from canonical + local appendix, or
   - fails if shared sections differ unexpectedly.
3. Sync the batch and reappraise protocols for challenge fallback, DOI-before-landing, `web_only`, route budget and current hyperlink states.
4. Update `ARCHITECTURE.md`:
   - remove duplicate `hyperlink_audit.py` row;
   - add current retrieval/formatting/reference stages;
   - qualify the Wayback invariant by stage;
   - refresh data flow and verification commands.
5. Add the new modules/stages to the documentation map only if they are stable; avoid documenting planned modules as current.

### Phase 4 — Glossary, agent docs, history (P2)

1. Expand `GLOSSARY.md` with the review terms listed above; keep admission terms.
2. Mark `docs/agents/domain.md` and `triage-labels.md` as optional harness templates, or align them to this repo (no ADR dir, no upstream labels).
3. Add `Status: historical` banners to `docs/plans/*` and `docs/reviews/*`, or move them to `docs/archive/` with an index.
4. Trim `CHANGELOG.md` Unreleased to user-visible changes; move intermediate progress to Plan/State history.
5. Refresh `README.md` only where it conflicts with current behavior (Wayback stage wording, version if released, tests).

### Phase 5 — Drift prevention (P2)

Add to `scripts/check_docs.py` or CI:

- verify current test count in `STATE.md` matches the suite (or require a date-stamped count);
- verify branch/HEAD in `STATE.md`/`HANDOFF.md` if present;
- verify canonical protocol shared-section hashes;
- reject unmarked historical docs under `docs/plans/` and `docs/reviews/`;
- verify `GLOSSARY.md` exists when referenced;
- keep `AGENTS.md`, `README.md`, `STATE.md`, `ARCHITECTURE.md`, `PLAN.md` within section budgets.

## Acceptance

- `python scripts/check_docs.py` exits 0 without the STATE log warning.
- `STATE.md` has one current test count and one short verification section.
- `HANDOFF.md` either matches HEAD/test count or is archived.
- `PLAN.md` has no stale intermediate totals and no ambiguous active/done mixing.
- The three protocols have no unexplained shared-section drift.
- `ARCHITECTURE.md` has no duplicate component rows and describes the current stages.
- `GLOSSARY.md` covers the review vocabulary, or `STATE.md` stops claiming there is no glossary.
- Historical docs carry explicit status banners.

## Non-goals

- No review behavior or code changes.
- No rewriting historical measurements.
- No deleting evidence without moving it to an archive.
