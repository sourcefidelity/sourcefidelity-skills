# Plan

**Last updated:** 2026-12-24
**Authority:** This file owns the active work order and acceptance rules. Current truth is `docs/STATE.md`; design is `docs/ARCHITECTURE.md`. Detailed development history is kept in the private review workspace and is not part of the public repository.

## 1. Active work order

| ID | Work | Status | Reasoning | Next action and acceptance |
|---|---|---|---|---|
| R200 | Scrub the public history | In progress | The source-fidelity skill repository is public. Earlier commits contained internal report identifiers and review-specific case narratives. | Complete the history rewrite, force-push rewritten branches and tags, run the docs guard and the three test suites, and audit a fresh clone. Acceptance: no report IDs, batch paths, or paper-specific case details remain in any reachable commit, blob or message; no public fork retains the old history. |
| R225 | Resume source-coverage acquisition | Potential addition | Direct review is the product default; the bounded path is frozen research. Further post-hoc acquisition is not worth doing unless the direct path is revisited. | No action. Keep the remaining research queue outside the public tree. |

Completed rows and the historical work order are retained in the private review workspace. The current public repository records the active release state in `docs/STATE.md` and `CHANGELOG.md`.

## 2. Acceptance rules

- Scope is **APA 7 only**. Do not add instructor glossaries, other citation styles or discipline-specific synonym lists to the core.
- A change is verified by the three suites and `scripts/check_docs.py`, plus a real-document check when the change affects extraction, retrieval or review output.
- Do not mark a row complete from code alone. State the command and the observed result.
- A paper with zero extracted citations or references, or with no full-text source where a content judgment is claimed, cannot be reported complete.
- Keep one canonical specification per topic. A protocol change goes in `REVIEW_PROTOCOL.md` first; a design change goes in `docs/ARCHITECTURE.md`; only current work and acceptance go here.
- If a row is blocked, do state the exact decision or access needed rather than inventing one.

## 3. Superseded and deferred

The historical development plan, release pilot records and case-study notes were removed from the public tree and history during R200. They remain in the private review workspace.
