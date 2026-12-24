# Changelog

## Unreleased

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
