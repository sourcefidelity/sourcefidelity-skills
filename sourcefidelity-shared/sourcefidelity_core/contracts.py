"""Versioned shared contracts for both review and batch paths."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CORE_VERSION = "sourcefidelity-core-v1"
INVENTORY_VERSION = "inventory-v1"
EVIDENCE_VERSION = "evidence-packet-v1"
FINDINGS_VERSION = "findings-v1"
RUN_VERSION = "run-record-v1"


@dataclass
class SourceRepresentation:
    """One acquired or supplied copy of one work."""
    source_key: str
    path: str
    source_hash: str
    representation: str = "pdf"
    route: str = ""
    url: str = ""
    usable: bool = True
    limitation: str = ""
    extraction_version: str = ""
    page_map: dict[str, Any] = field(default_factory=dict)

    def as_dict(self):
        return dict(self.__dict__)


def source_record(source_key: str, identity: dict, representations=None, **extra):
    """Canonical work record carrying every representation of the source."""
    record = {
        "schema": CORE_VERSION,
        "source_key": source_key,
        "identity": identity or {},
        "representations": representations or [],
        "limitations": [],
    }
    record.update(extra)
    return record


# ---------------------------------------------------------------------------
# R201 integration scaffold: shared records, ownership and stage order.
# ---------------------------------------------------------------------------

INTEGRATION_VERSION = "integration-v1"
CITATION_SCOPE_VERSION = "citation-scope-v1"
CLAIM_INDEX_VERSION = "claim-index-v1"
WORK_IDENTITY_VERSION = "work-identity-v1"
LINK_STATE_VERSION = "link-state-v1"
HOST_SEARCH_VERSION = "host-search-v1"
ACQUISITION_VERSION = "acquisition-v1"
SUMMARY_GROUP_VERSION = "summary-group-v1"

CITATION_DIRECTIONS = (
    "preceding_citation_to_u",
    "u_to_following_citation",
    "within_sentence_direct",
    "unresolved",
)

CLAIM_STATUSES = (
    "uncited_factual_claim",
    "uncited_reference_match",
    "covered_by_citation",
    "covered_by_prior_citation",
    "duplicate_of_prior_u",
    "possible_continuation",
    "quotation_without_attribution",
    "analysis",
    "unresolved",
)

LINK_STATES = (
    "verified",
    "dead",
    "blocked",
    "unreachable",
    "record_only",
    "invalid_identifier",
    "absent",
    "non_permanent",
    "wrong_work",
    "non_linkable",
    "unchecked",
)

HOST_SEARCH_STATES = ("match", "no_match", "incomplete", "blocked", "not_run")

ACQUISITION_STATES = (
    "retrieved",
    "retryable",
    "blocked",
    "failed",
    "not_attempted",
)

SUMMARY_CATEGORIES = ("A", "B")

# One owner per shared mechanism. Downstream rows consume these records rather
# than defining a second representation (R201).
CONTRACT_OWNERS = {
    "citation_scope": "sourcefidelity_core.citation_scope",
    "claim_index": "sourcefidelity_core.claim_index",
    "work_identity": "sourcefidelity_core.contracts",
    "link_state": "sourcefidelity_core.contracts",
    "host_search": "sourcefidelity_core.contracts",
    "acquisition": "sourcefidelity_core.contracts",
    "summary_group": "sourcefidelity_core.contracts",
}

STAGE_ORDER = (
    "inventory",
    "citation_scope",
    "claim_index",
    "work_identity",
    "link_state",
    "host_search",
    "acquisition",
    "verification",
    "summary",
)


@dataclass
class CitationScope:
    scope_id: str
    paragraph_id: str
    sentence_span: tuple[int, int]
    clause_span: tuple[int, int]
    citations: list[dict] = field(default_factory=list)
    direction: str = "within_sentence_direct"
    attribution_unit: str = ""
    continuation_evidence: str = ""
    coverage: str = "direct"

    def as_dict(self):
        return {
            "schema": CITATION_SCOPE_VERSION,
            "scope_id": self.scope_id,
            "paragraph_id": self.paragraph_id,
            "sentence_span": list(self.sentence_span),
            "clause_span": list(self.clause_span),
            "citations": list(self.citations),
            "direction": self.direction,
            "attribution_unit": self.attribution_unit,
            "continuation_evidence": self.continuation_evidence,
            "coverage": self.coverage,
        }


@dataclass
class ClaimRecord:
    claim_id: str
    text: str
    status: str = "uncited_factual_claim"
    parent_id: str = ""
    entity: str = ""
    predicate: str = ""
    value: str = ""
    date: str = ""
    polarity: str = "positive"
    modality: str = ""
    expected_source: str = ""
    source_keys: list[str] = field(default_factory=list)
    locator: str = ""
    confidence: float = 1.0

    def as_dict(self):
        return {
            "schema": CLAIM_INDEX_VERSION,
            "claim_id": self.claim_id,
            "text": self.text,
            "status": self.status,
            "parent_id": self.parent_id,
            "entity": self.entity,
            "predicate": self.predicate,
            "value": self.value,
            "date": self.date,
            "polarity": self.polarity,
            "modality": self.modality,
            "expected_source": self.expected_source,
            "source_keys": list(self.source_keys),
            "locator": self.locator,
            "confidence": self.confidence,
        }


@dataclass
class WorkIdentity:
    work_id: str
    citation_keys: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    edition_relation: str = ""
    supplied_copies: list[dict] = field(default_factory=list)
    extraction: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)

    def as_dict(self):
        return {
            "schema": WORK_IDENTITY_VERSION,
            "work_id": self.work_id,
            "citation_keys": list(self.citation_keys),
            "aliases": list(self.aliases),
            "edition_relation": self.edition_relation,
            "supplied_copies": list(self.supplied_copies),
            "extraction": dict(self.extraction),
            "provenance": dict(self.provenance),
        }


@dataclass
class LinkStateRecord:
    row_id: str
    reference_id: str
    primary_state: str
    url: str = ""
    final_state: str = ""
    archive: dict = field(default_factory=dict)
    classification: str = ""
    evidence: dict = field(default_factory=dict)

    def as_dict(self):
        return {
            "schema": LINK_STATE_VERSION,
            "row_id": self.row_id,
            "reference_id": self.reference_id,
            "primary_state": self.primary_state,
            "final_state": self.final_state or self.primary_state,
            "url": self.url,
            "archive": dict(self.archive),
            "classification": self.classification,
            "evidence": dict(self.evidence),
        }


@dataclass
class HostSearchRecord:
    query: str
    state: str = "not_run"
    candidates: list[dict] = field(default_factory=list)
    identity_gate: dict = field(default_factory=dict)
    provider: str = ""
    notes: str = ""

    def as_dict(self):
        return {
            "schema": HOST_SEARCH_VERSION,
            "query": self.query,
            "state": self.state,
            "candidates": list(self.candidates),
            "identity_gate": dict(self.identity_gate),
            "provider": self.provider,
            "notes": self.notes,
        }


@dataclass
class AcquisitionRecord:
    source_key: str
    state: str = "not_attempted"
    citation_eligible: bool = False
    attempts: list[dict] = field(default_factory=list)
    route: str = ""
    limitation: str = ""

    def as_dict(self):
        return {
            "schema": ACQUISITION_VERSION,
            "source_key": self.source_key,
            "state": self.state,
            "citation_eligible": self.citation_eligible,
            "attempts": list(self.attempts),
            "route": self.route,
            "limitation": self.limitation,
        }


@dataclass
class SummaryGroup:
    category: str
    issue_type: str
    count: int
    examples: list[str] = field(default_factory=list)
    severity: str = ""
    named_individually: bool = False

    def as_dict(self):
        return {
            "schema": SUMMARY_GROUP_VERSION,
            "category": self.category,
            "issue_type": self.issue_type,
            "count": self.count,
            "examples": list(self.examples),
            "severity": self.severity,
            "named_individually": self.named_individually,
        }


def _span_ok(value):
    return (isinstance(value, (list, tuple)) and len(value) == 2
            and all(isinstance(part, int) and part >= 0 for part in value)
            and value[0] <= value[1])


def validate_citation_scope(record):
    errors = []
    if not isinstance(record, dict):
        return ["citation scope must be an object"]
    for field_name in ("scope_id", "paragraph_id"):
        if not record.get(field_name):
            errors.append(f"citation scope missing {field_name}")
    if not _span_ok(record.get("sentence_span")):
        errors.append("citation scope sentence_span must be [start, end]")
    if not _span_ok(record.get("clause_span")):
        errors.append("citation scope clause_span must be [start, end]")
    if not isinstance(record.get("citations"), list):
        errors.append("citation scope citations must be a list")
    if record.get("direction") not in CITATION_DIRECTIONS:
        errors.append("citation scope has unknown direction")
    if record.get("coverage") not in ("direct", "continuation", "none"):
        errors.append("citation scope has unknown coverage")
    return errors


def validate_claim_record(record):
    errors = []
    if not isinstance(record, dict):
        return ["claim must be an object"]
    if not record.get("claim_id"):
        errors.append("claim missing claim_id")
    if not isinstance(record.get("text"), str) or not record.get("text", "").strip():
        errors.append("claim missing text")
    if record.get("status") not in CLAIM_STATUSES:
        errors.append("claim has unknown status")
    if not isinstance(record.get("source_keys", []), list):
        errors.append("claim source_keys must be a list")
    confidence = record.get("confidence", 1.0)
    if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        errors.append("claim confidence must be between 0 and 1")
    return errors


def validate_work_identity(record):
    errors = []
    if not isinstance(record, dict):
        return ["work identity must be an object"]
    if not record.get("work_id"):
        errors.append("work identity missing work_id")
    for field_name in ("citation_keys", "aliases", "supplied_copies"):
        if not isinstance(record.get(field_name, []), list):
            errors.append(f"work identity {field_name} must be a list")
    return errors


def validate_link_state(record):
    errors = []
    if not isinstance(record, dict):
        return ["link state must be an object"]
    for field_name in ("row_id", "reference_id"):
        if not record.get(field_name):
            errors.append(f"link state missing {field_name}")
    if record.get("primary_state") not in LINK_STATES:
        errors.append("link state has unknown primary_state")
    final_state = record.get("final_state") or record.get("primary_state")
    if final_state not in LINK_STATES:
        errors.append("link state has unknown final_state")
    if not isinstance(record.get("archive", {}), dict):
        errors.append("link state archive must be an object")
    return errors


def validate_host_search(record):
    errors = []
    if not isinstance(record, dict):
        return ["host search must be an object"]
    if not isinstance(record.get("query"), str):
        errors.append("host search missing query")
    if record.get("state") not in HOST_SEARCH_STATES:
        errors.append("host search has unknown state")
    if not isinstance(record.get("candidates", []), list):
        errors.append("host search candidates must be a list")
    return errors


def validate_acquisition(record):
    errors = []
    if not isinstance(record, dict):
        return ["acquisition must be an object"]
    if not record.get("source_key"):
        errors.append("acquisition missing source_key")
    if record.get("state") not in ACQUISITION_STATES:
        errors.append("acquisition has unknown state")
    if not isinstance(record.get("citation_eligible"), bool):
        errors.append("acquisition citation_eligible must be a boolean")
    if not isinstance(record.get("attempts", []), list):
        errors.append("acquisition attempts must be a list")
    return errors


def validate_summary_group(record):
    errors = []
    if not isinstance(record, dict):
        return ["summary group must be an object"]
    if record.get("category") not in SUMMARY_CATEGORIES:
        errors.append("summary group has unknown category")
    if not record.get("issue_type"):
        errors.append("summary group missing issue_type")
    count = record.get("count")
    if not isinstance(count, int) or count < 0:
        errors.append("summary group count must be a non-negative integer")
    examples = record.get("examples", [])
    if not isinstance(examples, list):
        errors.append("summary group examples must be a list")
    elif (count is not None and isinstance(count, int) and count > 2
          and len(examples) > 2 and not record.get("named_individually")):
        errors.append("summary group with more than two findings may show at most two examples")
    elif count is not None and isinstance(count, int) and count <= 2 and len(examples) > count:
        errors.append("summary group has more examples than findings")
    import re
    for example in examples:
        if not isinstance(example, str) or re.search(r"\b[CRUH]\d+(?:\.\d+)?\b", example):
            errors.append("summary group examples must be short descriptions, not C/R/U/H ids")
            break
    return errors


_CONTRACT_VALIDATORS = {
    "citation_scope": validate_citation_scope,
    "claim": validate_claim_record,
    "work_identity": validate_work_identity,
    "link_state": validate_link_state,
    "host_search": validate_host_search,
    "acquisition": validate_acquisition,
    "summary_group": validate_summary_group,
}


def validate_contract(kind, record):
    """Validate one R201 contract record; returns a list of errors."""
    validator = _CONTRACT_VALIDATORS.get(kind)
    if validator is None:
        return [f"unknown contract kind: {kind}"]
    return validator(record)
