# Glossary

**Admission**: the single decision that acquired bytes are the cited work, complete
enough and readable, followed by canonical staging and registration. Admission is
the public seam; format handling is an implementation detail.

**Admission record**: one versioned record per candidate, accepted or rejected. It
carries provenance, verdicts, source hash, staged path, evidence eligibility,
reason code and admission policy version.

**Complete admission**: an admission record with high identity confidence, complete
coverage and readable text. Only complete admissions are `evidence_eligible`.

**Identity-only admission**: the right work, but incomplete, scan-only or otherwise
not evidence-ready. The copy is staged for provenance and limitation reporting, not
for extraction or judgment.

**Evidence eligible**: the stored decision that a representation may support
extraction and judgment. Consumers read this field; they do not re-derive it from
completeness or quality.

**Selected representation**: the one representation preparation uses for a source.
Selection prefers evidence-eligible copies, then supplied → acquired → web, then
digital over scan.

**Admitted confirmed / admitted identity only**: registry identity statuses for a
source with at least one complete admitted copy, or only identity-only admitted
copies respectively. Supplied and manual mappings keep their existing statuses.

**Registry ingest adapter**: the thin persistence adapter that writes an admission
record into the source registry without translating its verdicts.

**Identity readiness**: the single policy that answers whether a registry identity may support a
use — judgment window, recovery, abstract, coverage or reappraisal. It is separate from copy
admissibility and evidence eligibility; consumers ask this policy rather than matching identity-status
strings.

**Copy admissibility**: the single policy that answers whether one observed copy
may establish an affirmative judgment, a negative/absence conclusion, pagination,
a recovery window or a reappraisal change. Consumers pass the use and the copy
observation; they do not match raw scope or edition statuses.

**Bounded request**: one claim's model-facing payload plus its digest binding.
Every emitter writes the same envelope; ordinary assessment and full-text recovery
differ only in packet fields and verdict policy.

**Artifact transaction**: the one commit path for paper artifacts. A caller names
the paths it may touch and a mutation; the transaction snapshots, mutates,
verifies and restores every path on failure.

## Review findings and IDs

**Category A**: a confirmed citation/reference/formatting defect. **Category B**: a confirmed academic-practice or attribution defect. Neither label establishes intent, misconduct or a sanction.

**C / R / U / W / HL IDs**: citation occurrence, reference entry, uncited substantive passage, discussed work, and hyperlink-defect count. IDs are review-local and stable within one report.

**Not Judged**: a claim the available evidence or access cannot decide. The canonical reasons live in `sourcefidelity_core.not_judged` (`identity_unresolved`, `no_reference_entry`, `source_missing`, `access_blocked`, `no_extractable_text`, `abstract_only`, `no_window`, `over_budget`, `passage_not_found`, `absence_not_established`, `model_declined`, `samples_split`, `insufficient_samples`, `no_relevant_full_text`).

**possible_continuation**: a clause that may be covered by a nearby citation but is not yet adjudicated. **citation_scope_unresolved**: the citation exists but its reach or source text cannot be checked.

**Atomic claim / claim coverage**: one checkable factual assertion within a passage, and the structured record of whether it is supported, qualified, not established or not assessed. The visible report keeps one C or U entry; claim coverage is an internal audit layer.

**Uncited claim verification**: the independent factual-accuracy check of an eligible uncited atomic claim against external evidence. It is separate from attribution and source-use judgments, does not change Category A/B, and never triggers an integrity flag. Its verdicts reuse the claim-coverage vocabulary; only evidence-backed contradiction is a factual-accuracy finding, and `not_established` is not a finding.

**Factual-accuracy finding**: a documented contradiction of an eligible uncited claim supported by independent evidence. It is reported separately from Category A/B and is not evidence of misconduct.

**Reference-list correspondence**: whether every reference entry is cited and every in-text citation has a matching reference entry. An uncited reference and a citation without a reference are separate findings.

## Link states

**verified**: the submitted link resolved at review time. **blocked**: 401/403/429, login or consent wall. **dead**: 404/410. **record-only**: a catalogue/metadata page, not the work content. **invalid_identifier**: a malformed DOI/URL. **absent**: no link supplied. **non-permanent**: a temporary/cloud-share link. **wrong-work**: the link resolves to a different work or edition.

**Class text**: a course-reserve/supplied class reading. It remains a reference entry but is excluded from link-defect counts and HL when its course-platform link is not a permanent, inspectable copy.

**Provider-conflict tier**: the evidence standard for catalogue disagreements: supplied copy or confirmed publisher/DOI/ISBN/TOC evidence can support a finding; a single library/aggregator catalogue record is a metadata note, not a student defect.
