# State

**Last updated:** 2026-12-24
**Authority:** This file is the current verified snapshot. `docs/PLAN.md` owns active work; `docs/ARCHITECTURE.md` owns design; `CHANGELOG.md` owns release and change history. Older narrative records were removed from the public tree and history during R200.

## 1. Current status

- Direct review is the default. The bounded multi-worker path is research-only and is not enabled by default.
- Release version is 1.1.2 (`VERSION`, `latest.json`).
- The source-fidelity skills, shared core, installer scripts and tests are present in the public repository.
- R200 (public history scrub) is complete: the rewritten tree and reachable history carry no report IDs, internal batch paths or review case narratives; a fresh clone audit passed.
- The three offline test suites are the verification gate; `scripts/check_docs.py` validates repository documentation.

## 2. Verification record

- `sourcefidelity-batch/scripts/test_pipeline.py` — 1067 tests passing at the last local run.
- `scripts/check_docs.py` — passes; all three suites pass; fresh-clone audit passed after the R200 rewrite.
- Historical verification notes and development-case details are kept in the private review workspace rather than the public repository.

## 3. Known limitations and risks

- The skill is prompt-first; without Python 3.12 the script-assisted accuracy layer is unavailable and the limitation is stated rather than hidden.
- Web sources change and link-check results are snapshots; unavailable sources remain explicit coverage limitations, not findings.
- Public-history checks cannot guarantee removal of copies already cached outside the rewritten refs; a fresh-clone audit and force-push are therefore required.
- Detailed development plans and paper-specific review records are intentionally not part of this repository.

## 4. Maintenance

Update this snapshot when a release or a verification run changes the current truth. Keep detailed case work and real review artifacts in the private workspace. Run `scripts/check_docs.py` before every release.
