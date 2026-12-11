# Handoff

**Last updated:** 2026-12-11
**Purpose:** continue work from another harness or machine without re-deriving the current state.
**Authority:** this is a handoff index, not a specification. The owning documents are `AGENTS.md`, `docs/STATE.md`, `docs/PLAN.md`, `docs/ARCHITECTURE.md` and each skill's protocol.

## Current position

| Item | Value |
|---|---|
| Repository | `/Users/michaelhigh/Documents/deepseek-harness/default-workspace/sourcefidelity-skills-work` |
| Branch | `codex/sourcefidelity-dev` |
| Stable release | `v1.1.2` on `main`; no release from this branch |
| Source version | `1.1.2` |
| Tests | 751 pipeline tests pass; style/PDF suites pass |
| Documentation work | R176–R179 in `docs/PLAN.md`; audit in `docs/DOCS_AUDIT.md` |
| Historical handoff | `docs/archive/HANDOFF-2026-11-22.md` |

## Next actions

1. Read `AGENTS.md`, `docs/STATE.md`, `docs/PLAN.md` and `docs/ARCHITECTURE.md` before changing behavior.
2. R176–R179 documentation reconciliation is complete; start from the active implementation rows in `docs/PLAN.md`.
3. Treat `docs/PLAN_ARCHIVE.md` as completed history, not current work.
4. Use a development install (`./install.sh --dev --target "$HOME/.dsh/skills"`) unless the user explicitly requests a release.
5. Run the three suites and `python scripts/check_docs.py` after changes.

## Current constraints

- GitHub is reachable directly at times; the configured proxy is intermittent. Retry push and use the proxy only when direct fails.
- Papers, sources and review outputs stay outside the repository.
- A `Not Judged` result is an access or coverage limitation, not evidence of absence or fabrication.
- Windows installer runtime remains unverified.

## Historical artifacts

Older handoff, plan-phase notes and review snapshots are archived under `docs/archive/` or marked historical under `docs/plans/` and `docs/reviews/`.
