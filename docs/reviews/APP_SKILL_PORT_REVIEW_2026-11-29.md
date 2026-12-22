# Application-to-skill port review

**Status:** Historical; retained for provenance, not current guidance. Current state is `docs/STATE.md` and current work is `docs/PLAN.md`.

**Reviewed:** 29 November 2026
**Application:** `sourcefidelity/sourcefidelity-api` at `06fa131` (21 October 2026); 242 service modules, about 106k lines.
**Skills:** `sourcefidelity/sourcefidelity-skills-work` at `f4eb5b4`; 155 Python files, about 47k lines including tests.
**Scope:** what the skills have carried over from the application, what they have not, and what is worth carrying over next.

This is a source-level review. No live provider, model or OCR call was made. The executed checks were the offline batch suite (735 tests, pass) and `scripts/check_docs.py` (pass, with the existing `ARCHITECTURE.md`/`STATE.md` warnings). Five read-only audits covered retrieval, identity/extraction, citation/reference checks, judgment/evidence, and reporting/workflow; their claims were spot-checked against both trees.

**Terms.** *Ported* means the capability exists with the same purpose. *Adapted* means the same idea implemented for a prompt-first, local, file-based skill; almost every port is a rewrite, not a copy. *Partial* names what is missing. *Out of scope* means application machinery the skills deliberately do not reproduce. The application is a reference implementation, not a target: the skills already exceed it in several areas, and some application behavior should not be ported.

## Verdict

- **The plumbing is ported.** Fetch policy, provider adapters and pacing, open-access acquisition, the identity ladder, PDF/HTML validation and admission, copy scope and page mapping, extraction provenance, evidence windows, bounded claim packets, the three-sample panel, full-text recovery, reappraisal, metrics and batch reporting all have skill implementations.
- **The deterministic review checks are where the port stops.** Quotation form, referral citations, secondary citation, reference consistency, APA in-text form, required DOI/author omissions, the citation-marker census, truncated and two-up PDFs, canonical-work consensus, and ISBN/preprint normalization remain manual or absent. Most are small, local helpers; they are the best next ports.
- **Human-decision records are the largest structural gap.** A scoped edition/component confirmation is still chat-only, while the application records a hash-bound receipt. This is GUIDE-05.
- **The skills are ahead of the application** on batch and cohort review, host-search delegation, CJK indexes, portable pacing, copy/identity policy seams, and offline receipts. The port should stay one-way only where the application has something the skills lack.

## 1. What is ported or adapted

| Capability | Application source (representative) | Skill implementation | Form |
|---|---|---|---|
| Bounded public fetch and link state | `safe_fetch.py`, `link_validator.py`, `submitted_links.py`, `submitted_link_display.py`, `reference_url_repair.py` | [`public_fetch.py`](../../sourcefidelity-review/scripts/public_fetch.py), [`hyperlink_audit.py`](../../sourcefidelity-review/scripts/hyperlink_audit.py), `http_cache.py` | Adapted; the skills actively fetch the submitted link and classify its APA/HL state |
| Bibliographic identity and discovery | `retrieval/*.py`, `source_resolver.py`, `reference_discovery.py`, `journal_discovery.py` | [`resolve_dois.py`](../../sourcefidelity-review/scripts/resolve_dois.py), `resolve_unsupplied.py`, `dossier.py`, `confirm_nonexistence.py`, `retrieval/providers.py`, `cjk_indexes.py` | Adapted; Crossref/DataCite/OpenAlex/CORE/Semantic Scholar/Europe PMC/Unpaywall, Open Library/Google Books/K10plus/DNB/BnF/CiNii/HathiTrust, DOI handle and volume/issue contents tests |
| Search completion and absence | `search_completion.py`, `reference_discovery.py`, `web_verifier.py` | [`kind_coverage.py`](../../sourcefidelity-shared/sourcefidelity_core/kind_coverage.py), `resolve_unsupplied.coverage_for`, `confirm_nonexistence.py` | Adapted; per-attempt outcomes, required-route coverage and a complete-search gate before `nonexistent_as_cited` |
| Open-access acquisition | `retrieval/*` OA locations, `source_resolver.py` | [`fetch_open_sources.py`](../../sourcefidelity-batch/scripts/fetch_open_sources.py), `openfetch.py`, `resolve_dois.resolve_copy` | Adapted; DOI PDF, Unpaywall/OpenAlex/S2/Europe PMC/CORE locations, landing-page PDF discovery, Crossref PDF links, MDPI, Internet Archive, Gallica, Lantern catalogue |
| Source validation and admission | `source_validator.py`, `abstract_only_pages.py`, `web_completeness.py`, `web_source_metadata.py`, `source_type.py`, `pdf_verifier.py` | [`source_validator.py`](../../sourcefidelity-shared/sourcefidelity_core/source_validator.py), `web_page.py`, `admission.py`, `acquired.py`, `admissibility.py`, `prepare_matched.py` | Adapted; identity/completeness/quality layers, abstract and listing rejection, HTML body/cut-off/word-range checks, canonical staging and one admission record |
| Page, scope and edition | `source_scope.py`, `alternate_edition.py`, `verification_evidence.py` page labels | [`source_scope.py`](../../sourcefidelity-shared/sourcefidelity_core/source_scope.py), `page_map.py`, [`prepare_source.py`](../../sourcefidelity-review/scripts/prepare_source.py), `detect_structure.py` | Adapted, stricter; whole cited range required, per-page observed/inferred/unmapped provenance, edition/translation/abridgment observations |
| Edited collections and chapters | `chapter_splitter.py`, `book_of_part.py` | `detect_structure.py`, `prepare_collection_chapters.py`, `source_registry.resolve_chapters` | Adapted; chapter bounds from outline/contents and bounded extraction instead of physical splits |
| Citation and reference inventory | `paper_extraction.py`, `reference_identity.py`, `citation_extractor.py`, `citation_projection.py` | [`extract_candidates.py`](../../sourcefidelity-review/scripts/extract_candidates.py), `hyperlink_audit.reference_entries`, `make_task.reference_members`, [`validate_inventory.py`](../../sourcefidelity-batch/scripts/validate_inventory.py) | Adapted; stable R IDs, exact spans, candidate dispositions, clause-level uncited/continuation candidates |
| Academic-practice checks | `patchwriting.py`, `quotation_locator_requirement.py`, `source_attribution.py`, `link_validator.py` | [`reading_gate.py`](../../sourcefidelity-shared/sourcefidelity_core/reading_gate.py), `academic_checks.py`, `batch/reading_gate.py` | Adapted; one per-occurrence gate with finding/pass/declined/inconclusive states, exact evidence and locator, patchwriting and reported-viewpoint checks |
| APA formatting audit | `body_title_formatting.py`, `reference_formatting.py`, `reference_layout.py` | [`formatting.py`](../../sourcefidelity-batch/scripts/formatting.py), `formatting_audit.py`, `formatting_apply.py` | Partial; body-title italic, reference italic element, hanging indent and heading wording, DOCX only |
| Sentence evidence selection | `evidence_sentence_selection.py` | [`evidence_select.py`](../../sourcefidelity-shared/sourcefidelity_core/evidence_select.py), `assessment.citation_packet` | Ported behavior: numbered sentences, fixed IDs, lexical fallback |
| Claim judgment and panel | `verification_judgment.py`, `facet_evidence_judgment.py`, `judgment_panel.py`, `judgment_sampling.py` | [`claim_assessment.py`](../../sourcefidelity-shared/sourcefidelity_core/claim_assessment.py), `assess_claims.py`, [`claim_panel.py`](../../sourcefidelity-batch/scripts/claim_panel.py) | Adapted; one bounded packet per claim, schema-validated response, three-sample majority with `samples_split` and `insufficient_samples` |
| Recovery (reserve partial) | `judgment_reserve.py`, `judgment_reasons.py` | [`recover_full_text.py`](../../sourcefidelity-batch/scripts/recover_full_text.py), `recovery.py`, `rescue_select.py` | Adapted; Not Judged recovery with page-first ranking, 4,000-byte packets, `no_relevant_full_text` |
| Reappraisal | `evidence_report_refresh.py`, report versioning | [`reappraise_apply.py`](../../sourcefidelity-batch/scripts/reappraise_apply.py), `reappraise_prepare.py`, [`artifact_transaction.py`](../../sourcefidelity-shared/sourcefidelity_core/artifact_transaction.py) | Adapted; hash-bound task, scoped rewrite, safety copy, rollback, appended log |
| Reporting and validation | `evidence_report.py`, `report_check.py`, `report_references.py` | [`render_review.py`](../../sourcefidelity-batch/scripts/render_review.py), `validate_batch.py`, `batch_report.py` | Adapted; Markdown/JSON artifacts, ID reconciliation, count and flag checks, cohort report |
| Metrics and cost | `processing_metrics.py`, `usage_cost.py`, `report_run_metrics.py` | `review_metrics.py`, `record_metrics.py`, `stage_receipt.py`, `pricing.json` | Adapted/ported; dated pricing, estimate-not-bill, text-free stage counters with offline verification |
| Redaction and trust boundary | `llm_input_boundary.py`, `file_safety.py` | `redact_identity.py`, worker contracts, `source_validator._UNSAFE` | Partial; 1:1 document masking is skill-only, hostile-PDF structural checks are ported, ClamAV and DOCX archive inspection are not |

## 2. What has not been ported

### 2.1 Review-relevant gaps

| Application module | Missing capability | Why it matters | Recommendation |
|---|---|---|---|
| `quotation_form.py` | Classify a quoted span as quotation, embedded quote, work title, or none | `reading_gate.check_patchwriting` returns "quotation owns the wording" for any quoted span, and `check_quoted_terms` compares every quoted span; a quoted article or film title can suppress a real patchwriting finding or misroute a quotation check | Port now |
| `citation_signals.py` | `see`/`see also`/`cf.` referral signals and a per-source use role | A referral source in `(Jones, 2021; see also Smith, 2020)` can be judged for accuracy even though the student cites it only as further reading; the protocol has no role field | Port now |
| `reference_consistency.py` | Duplicate/likely-repetition entries, ambiguous reference links, cited-but-absent and never-cited correspondence | Category A duplicate/truncated entries and ambiguous links are protocol rules with no deterministic evidence; workers must catch them by reading the list | Port now |
| `reference_formatting.py`, `required_reference_locator.py`, `required_reference_author.py` | Alphabetical order, reference title case, `&`/`and`, *et al.* form, author initials, required DOI and author omissions | These are Category A in the protocol. `formatting.py` generates only four candidate kinds, and `academic_checks.check_formatting` is not wired into the pipeline; the result is manual coverage of common APA defects | Port now |
| `antecedent_resolver.py` | Exact-span resolution of a leading `this`/`that`/`the <type>` dependency | Missed continuations become false uncited passages or unjudged claims; the review-quality plan lists this as the highest-value recall gain | Port next |
| `paper_extraction.py` marker census | An independent census of structurally visible markers bound to the paper version | `extract_candidates.py` is recall-oriented, but a marker its patterns miss is invisible to `validate_inventory.py`; no baseline reconciles every marker that exists | Port next |
| `completeness_checker.py` | Truncated/incomplete PDF detection: TOC beyond page count, partial markers, back matter, pagination gaps, crop coverage | `source_validator.validate_pdf` uses only page/word/last-page heuristics, so a truncated copy can be treated as complete and turn "not in this copy" into "not in the source" | Port next |
| `two_up_pages.py`, `page_layout.py` | N-up/two-up sheet detection and logical-page mapping | On a two-up scan, printed-page locators and cited-scope observations are wrong by construction; the protocol only says to inspect split scans | Port next |
| `reference_layout.py` | Text-free PDF style spans and hanging indent bound to reference entries | The formatting audit is DOCX-only. On a PDF paper it falls back to the PDF path and `docx_text.build` raises `BadZipFile` (reproduced 29 November with a blank PDF), so a mixed batch does not get a PDF formatting audit and the audit command can abort | Port next |
| `edition_review_entry.py`, `edition_review_workflow.py`, `personal_edition_answer.py` | Hash-bound human confirmation per dimension (identity, edition/component, completeness), immutable receipt | The reappraisal protocol says "ask before judging", but the answer is chat text; a chapter confirmation can be read as whole-book coverage and a changed file does not invalidate it | Port next (GUIDE-05) |
| `secondary_citation.py`, `source_attribution.py` | Secondary citation presented as direct consultation; reporting-frame and source-voice cues | Category B rules with no helper; the reading gate's reported-viewpoint check covers only one stance case | Port later; adapt cue families into the gate |
| `canonical_work.py` | Cross-provider consensus and canonical-work graph | `resolve_dois.match_record` and `source_registry.canonicalise` compare one candidate at a time; the key-collision guard substantially mitigates the SF-05 failure, but identity adjudication is less inspectable than the app's | Adapt later; consensus rules, not the graph |
| `book_metadata.py`, `preprint_identifiers.py` | ISBN-10/13 checksum validation; arXiv identifier routing to DataCite | An invalid ISBN can become an identity key, and an arXiv identifier left in a title breaks title-only identity search | Port later; small standard-library helpers |
| `retrieval/eric.py`, `gutenberg.py`, `wikisource.py`, `dspace.py`, `media_history_archive.py` | ERIC, Gutenberg/Wikisource, Library of Congress, DSpace/OAI, MHA article reading; Open Library statements-of-responsibility evidence | Protocol names these routes but the scripts implement only some; `lantern_search` returns catalogue records, not page text, so film-press citations never become judgeable | Port later, in that order; Lantern page reading first for film cohorts |
| `cross_language_identity.py` | Romanised/Han deterministic identity matching | Deliberately absent: the skills' native-script route uses a fixed yes/no/unsure answer and no automatic romanization. Changing it would alter occurrence counts and needs a protocol decision | Do not port without a decision |
| `claim_atomizer.py`, `evidence_obligations.py` | Attribution-aware decomposition and aggregate/member-only obligations | A single supportive source can be recorded as supporting an aggregate ("all three studies"); multi-part statements stay flat | Adapt the fields, not the 2k-line model path |
| `judgment_reserve.py` | Reserve sentences and a second agreement before a negative verdict | `recover_full_text.py` covers Not Judged only; an agreed "no evidence" can still be an artifact of the three selected sentences | Port later; measure the extra calls first |
| `decisive_label_critic.py` | Neutral five-check challenge before Supports/Contradicts | The judgment audit ranked this first, but the skills already have a three-sample panel, a reading gate and evidence-anchor guards; a second critic call per claim would add cost without a measured gain | Do not port the call; fold the checklist into the worker contract |
| `report_check.py` | Reader-visible report integrity and owner expectations | The Markdown renderer is deterministic from findings, but no post-render check confirms every finding and summary instance reached the review; useful for release reproducibility | Port later |
| `llm_input_boundary.py` | CJK-aware complete-prompt token estimate | Skills cap request bytes and tell the host to enforce tokens; a Han-heavy packet can exceed a model limit without a local check | Port later |
| `log_safety.py` | Bounded failure text without paths, URLs or payloads | CLI and pipeline failures can stringify exceptions into transcripts and artifacts; receipts are meant to be text-free | Port later |

### 2.2 Deliberate non-ports

| Area | Why it stays out |
|---|---|
| FastAPI routers, ORM models, Alembic migrations, Celery tasks, dispatch and leases | The skills have no server, database, queue or daemon; `parallel_pipeline.py` and `checkpoint.py` provide local resumability |
| Object storage, retention policy, whole-report/paper reuse, upload recovery | Deployment storage and lifecycle; local caches have TTL and size caps |
| Authentication, sessions, ClamAV, DOCX archive inspection, secret scanning | Server/security operations; the portable structural PDF check is already at the admission seam |
| Live HTML report, annotations, badges, underlines, page geometry, PDF/DOCX presentation rendering | The report surface; skills deliver Markdown/JSON snapshots |
| Edition-review web interface | The portable part is the decision record (see GUIDE-05), not the UI |
| Keyed web-search providers and paid budgets | The host's `web_search` is the search route; no keys, no paid quotas |
| Campus/publisher PDF URL construction and preview exceptions | The skills are deliberately stricter and do not reproduce campus-network access |
| LLM client, prompt library, provider matrix, model cache | The host model is the model; packet/window caches cover reuse |
| Authorship signals, cohort templates, AI-language signals | Removed by policy; the batch report keeps only cohort text overlap as evidence to review |
| BGE-M3, NLI, judicial-proximity and pairwise/facet experiments | Research paths that add model dependencies; the bounded packet path and the panel are the production mechanism |
| Report style-guidance links and coaching notes | Product copy, not review evidence; the protocol states the rules |

## 3. Recommended port order

### P1 — deterministic precision and Category A coverage

1. **Quotation form.** Land `classify_quotation_form` in `reading_gate.py` and use it in `check_patchwriting`, `check_quoted_terms` and `check_citation_form`; tag quotes in `extract_candidates.py`. Test a quoted article title, a quoted film title, a reference-list title, an embedded quote and a quotation-only sentence.
2. **Referral and use role.** Add a marker flag for `see`/`see also`/`cf.`, exempt a referral source from accuracy checks, and add a per-source `use` field (evidence, example, opposing view, framework, further reading) to the worker contract and protocol. Test `(Jones, 2021; see also Smith, 2020)` and "for further reading, see…".
3. **Reference consistency and APA form candidates.** Add duplicate/likely-repetition, ambiguous-link and correspondence candidates; extend `formatting.CANDIDATE_KINDS` with alphabetical order and the in-text form rules (`&`/`and`, *et al.*, initials, punctuation). Every candidate needs a disposition; title case should be candidate-only with explicit abstention for proper nouns. Start DOCX-only; extend to PDF with the layout evidence in item 10.
4. **Required DOI and author omissions.** Use confirmed registry metadata to raise a candidate when the entry has no DOI but the work has one, and when a journal entry omits its author. Candidate-only, with the inspected record cited.
5. **Recency and literature claims (method, no app code).** Add the GUIDE-03 rule to `REVIEW_PROTOCOL.md`: record the claimed time window, the verified dates of each cited work, and keep "some examples fit" separate from "most research does". The application defers this too, so it is a guidance item rather than a port.
6. **Reconcile the Category A wording.** `WORKER_CONTRACT_REVIEW.md:80–82` still calls `&`/`and`, *et al.*, initials and heading wording "formatting notes", while `REVIEW_PROTOCOL.md:387` makes them Category A. Decide once and update the worker contract, `formatting.py` and `batch_report.py:506` together.

### P2 — recall, source integrity and auditability

7. **Antecedent/continuation rescue.** Port a simplified exact-span resolver into `extract_candidates.py`, with the review-quality plan's re-inventory rule: a new occurrence gets its own C ID and judgment, never a silently changed denominator. Test singular/plural, typed heads, expletive "it", a chain, and an unresolved referent.
8. **Citation-marker census.** Emit every structurally visible marker with its span and disposition in `candidates.json`; reconcile in `validate_inventory.py --strict` so a confirmed marker cannot disappear. This is REUSE-05 and the concrete answer to the missing-occurrence class.
9. **Completeness and sheet layout.** Add `assess_pdf_completeness` (explicit partial marker, TOC beyond page count, back matter, printed-page gaps, crop coverage) to `source_validator.py`; add two-up/N-up detection to `pdf_quality.py` and logical-page mapping to `page_map.py`. A copy that cannot support page-based judgments must say so.
10. **PDF reference layout.** Extract style spans and hanging indent from PDFs into the formatting candidate block so PDF papers get the same audit as DOCX. The application's `reference_layout.py` is the design reference.
11. **Scoped human confirmation.** Add a small JSON record bound to the supplied-file hash and reference with one answer per dimension (identity, edition/component, completeness), carry it through `reappraise_prepare`/`reappraise_apply` and the log, and refuse reuse after a file change. This closes GUIDE-05 without the web workflow.
12. **Secondary citation and attribution cues.** Add a gate check for secondary citation presented as direct consultation, and widen the reported-viewpoint cue families. Both must abstain when the evidence set is partial.
13. **Identity hygiene.** Port ISBN checksum validation and arXiv-to-DataCite routing next to `resolve_dois.parse_reference`; then adapt the canonical-work consensus rules into `resolve_dois`/`source_registry` verdicts. Do not port the graph wholesale.
14. **Provider breadth.** Add ERIC, Gutenberg/Wikisource, Library of Congress and DSpace/OAI adapters on the existing `retrieval/transport.py`; add Lantern/MHA page reading and a page map before adding more catalogue-only routes. Each adapter lands with a recorded-fixture test and no live call.

### P3 — judgment quality and operations

15. **Reserve-backed wider search.** Extend `recover_full_text.py` to a reserve pass before a negative verdict, with a `wider_search_*` provenance field. Measure the extra calls and only keep it if it changes outcomes.
16. **Attribution and aggregate obligations.** Add the attribution class, unresolved ranges and member-only/aggregate scope to the claim packet and worker contract. Fold this into the existing packet rather than adding a model call.
17. **Cross-script admission guard.** When a copy's front matter is in a different script from the citation, record `script_variant`/unresolved instead of rejecting it as `not_the_work`; leave confirmation to the native-script route.
18. **Operational hardening.** Add a CJK-aware token estimate to `bounded_request.py`; add a post-render finding/summary parity check; bound failure text; add the README data-handling and retention statement promised by the public-release plan.

## 4. Status against the historical handoff

| Item | Status |
|---|---|
| REUSE-01 DOI normalization and canonical identity | Partial: the key-collision guard and per-candidate identity rules are in place; `normalize_doi`/`doi_request_segment`, ISBN checksum and cross-provider consensus are not |
| REUSE-02 bounded fetch | Done: `public_fetch.py`, redirect/peer/size/time checks |
| REUSE-03 extraction binding | Done: `prepare_source.py` version/options/text/page-map hashes |
| REUSE-04 conservative folios and page bounds | Done: `page_map.py`, `source_scope.py`, task/lookup bounds |
| REUSE-05 marker census | Partial: candidate inventory exists; independent census and strict reconciliation do not |
| REUSE-06 search completion | Mostly done: per-attempt outcomes and a complete-search gate before absence; no route-completion timestamps or title-led certification |
| REUSE-07 quotation and APA checks | Partial: quotation locator and reading gate exist; quotation form, required DOI/author and most reference formatting rules do not |
| REUSE-08 versioned reappraisal | Done: hash-bound task, scoped rewrite, rollback, log |
| GUIDE-01 citation role and scope | Partial: per-source contribution exists; no role enum or referral exemption |
| GUIDE-02 speaker/endorsement | Partial: reported-viewpoint gate covers a subset; no structured speaker/endorsement field |
| GUIDE-03 recency and literature claims | Not ported |
| GUIDE-04 split-scan coverage | Done: protocol plus `source_scope`/page map |
| GUIDE-05 scoped human confirmation | Not ported |
| GUIDE-06 cross-language retrieval | Done: R47 |
| GUIDE-07 intermediary paraphrase | Partial: protocol rule and manual inspection; no structured side-by-side record |

## 5. Follow-up

Two findings were fixed while preparing this review; the rest are tracked in [PLAN.md §4](../PLAN.md#4-application-port-backlog).

- **Fixed: the formatting audit no longer fails on PDF papers.** [`formatting.py`](../../sourcefidelity-batch/scripts/formatting.py) now returns `available: false` for a non-DOCX or unreadable paper, and [`formatting_audit.py`](../../sourcefidelity-batch/scripts/formatting_audit.py) isolates one paper's failure from the rest of the batch. Regression tests cover a PDF paper and a corrupt DOCX.
- **Fixed: Category A formatting is reconciled.** `WORKER_CONTRACT_REVIEW.md` and `batch_report.py` now make `&`/`and`, *et al.*, initials, heading wording and citation punctuation Category A and remove the legacy formatting-notes category. The batch schema example is now version 5 and no longer carries `formatting_notes`.
- **Planned (P3.5): refresh the public comparison note.** [`APP_SKILL_COMPARISON_PUBLIC.md`](APP_SKILL_COMPARISON_PUBLIC.md) still presents its "next opportunities" as future work; most of its discovery/acquisition items are now implemented.
- **Planned (P3.5): README data handling.** The public-release plan asks the README to state that outputs can contain names, student IDs and quoted passages, and that retention is the instructor's responsibility; the README documents masking limits but not that retention/output-content statement.
- **Planned (P3.5): status documents still lag.** `ARCHITECTURE.md` still says 26 November, and `STATE.md` §2 is over its section budget and makes up 56% of the file; the docs check warns on both. `STATE.md`'s date and current test count were refreshed on 29 November.
- **Resolved (P3.5): the legacy report table was inconsistent.** `align_report.py` and its SKILL reference were removed; the current batch report is the summary-table source of truth. Original finding: `align_report.py` still writes a "Formatting notes" column, and its header has 18 columns against 17 row values; `batch_report.py` writes no `## Paper summary` section for it to align. The row either restores the table or removes the tool and its SKILL reference.

## 6. Verification

```sh
# installed shared venv, Python 3.12
~/.dsh/skills/sourcefidelity-review/.venv/bin/python -I sourcefidelity-batch/scripts/test_pipeline.py
# Ran 735 tests in 157.5s — OK

~/.dsh/skills/sourcefidelity-review/.venv/bin/python scripts/check_docs.py
# ok, with the existing ARCHITECTURE/STATE section warnings
```

All 155 skill Python files compile under Python 3.12. The application was read only; its test suite was not run. No live bibliographic, model or OCR call was made, so the audit establishes code-level coverage, not live provider behaviour. The PDF formatting failure was reproduced separately with a blank `pypdf` page and a minimal `_work/<paper>/paper.json`.
