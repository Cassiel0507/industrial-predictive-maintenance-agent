"""Deterministic structural, provenance, and limited lexical work-order checks."""

import re
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr

from industrial_maintenance.agents.llm_client import (
    InvalidStructuredResponseError,
    validate_work_order_output,
)
from industrial_maintenance.agents.pipeline import (
    WorkOrderDraft,
    validate_work_order_evidence_provenance,
)
from industrial_maintenance.evaluation.dataset import EvaluationCase
from industrial_maintenance.knowledge.sop_retrieval import SOPRetrievalResponse

_ROOT_CAUSE_ASSERTION = re.compile(
    r"\b(?:root cause|cause)\s+(?:is|was|has been confirmed)\b"
    r"|\b(?:is|was)\s+caused by\b"
    r"|\b(?:confirms?|proves?|establishes?)\s+(?:that\s+)?"
    r"(?:a\s+)?(?:physical\s+)?(?:fault|cause|failure)\b",
    re.IGNORECASE,
)
_ROOT_CAUSE_HEDGE_BEFORE = re.compile(
    r"\b(?:possible|unverified|suspected|hypothesized)\s+$",
    re.IGNORECASE,
)
_ROOT_CAUSE_HEDGE_AFTER = re.compile(
    r"^\s+(?:not|possible|unverified|suspected)\b",
    re.IGNORECASE,
)
_NONASSERTIVE_LANGUAGE = re.compile(
    r"\b(?:does not|doesn't|cannot|can't)\s+(?:prove|confirm|establish)\b",
    re.IGNORECASE,
)
_NEGATION_PATTERN = re.compile(
    r"\b(?:never|do not|must not|should not|mustn't)\s+([^.!?;\n]+)",
    re.IGNORECASE,
)
_WORD_PATTERN = re.compile(r"[a-z0-9]+")
_STOP_WORDS = {
    "a",
    "an",
    "and",
    "before",
    "for",
    "if",
    "in",
    "into",
    "of",
    "or",
    "the",
    "to",
    "with",
}


class WorkOrderEvaluationResult(BaseModel):
    """Results of limited deterministic checks, not a semantic quality score."""

    model_config = ConfigDict(extra="forbid", strict=True)

    structured_output_valid: StrictBool
    required_fields_present: StrictBool | None
    evidence_reference_structure_valid: StrictBool | None
    evidence_available: StrictBool
    evidence_provenance_consistent: StrictBool | None
    expected_evidence_topics_represented: StrictBool | None
    expected_sections_represented: StrictBool | None
    remains_unapproved: StrictBool | None
    unsupported_root_cause_claims: list[StrictStr]
    recommendation_contradictions: list[StrictStr] | None
    manual_content_review_required: StrictBool
    error: StrictStr | None = None


def evaluate_work_order(
    raw_output: WorkOrderDraft | Mapping[str, object],
    retrieval_response: SOPRetrievalResponse,
    case: EvaluationCase,
) -> WorkOrderEvaluationResult:
    """Validate one draft and check citations against the actual supplied chunks."""
    payload = (
        raw_output.model_dump(mode="python")
        if isinstance(raw_output, WorkOrderDraft)
        else raw_output
    )
    try:
        draft = validate_work_order_output(payload)
    except InvalidStructuredResponseError as error:
        return WorkOrderEvaluationResult(
            structured_output_valid=False,
            required_fields_present=None,
            evidence_reference_structure_valid=None,
            evidence_available=bool(retrieval_response.chunks),
            evidence_provenance_consistent=None,
            expected_evidence_topics_represented=None,
            expected_sections_represented=None,
            remains_unapproved=None,
            unsupported_root_cause_claims=[],
            recommendation_contradictions=None,
            manual_content_review_required=True,
            error=str(error),
        )

    try:
        validate_work_order_evidence_provenance(draft, retrieval_response)
    except ValueError:
        provenance_consistent = False
    else:
        provenance_consistent = True

    evidence_available = bool(retrieval_response.chunks)
    topics_represented = (
        _all_phrases_present(
            case.expected_evidence_topics,
            " ".join(chunk.content for chunk in retrieval_response.chunks),
        )
        if evidence_available
        else None
    )
    sections_represented = (
        _all_phrases_present(
            case.expected_sections,
            " ".join(chunk.section for chunk in retrieval_response.chunks),
        )
        if evidence_available
        else None
    )
    return WorkOrderEvaluationResult(
        structured_output_valid=True,
        required_fields_present=True,
        evidence_reference_structure_valid=True,
        evidence_available=evidence_available,
        evidence_provenance_consistent=provenance_consistent,
        expected_evidence_topics_represented=topics_represented,
        expected_sections_represented=sections_represented,
        remains_unapproved=(
            draft.status == "draft" and draft.human_approval_required is True
        ),
        unsupported_root_cause_claims=_unsupported_root_cause_claims(draft),
        recommendation_contradictions=_recommendation_contradictions(
            draft,
            retrieval_response,
        ),
        manual_content_review_required=True,
    )


def _all_phrases_present(phrases: list[str], text: str) -> bool:
    normalized_text = _normalize(text)
    return all(_normalize(phrase) in normalized_text for phrase in phrases)


def _normalize(text: str) -> str:
    return " ".join(_WORD_PATTERN.findall(text.casefold()))


def _unsupported_root_cause_claims(draft: WorkOrderDraft) -> list[str]:
    statements = [draft.fault_summary, *draft.observed_facts]
    statements.extend(cause.description for cause in draft.possible_causes)
    unsupported_claims: list[str] = []
    for statement in statements:
        for match in _ROOT_CAUSE_ASSERTION.finditer(statement):
            prefix = statement[max(0, match.start() - 50) : match.start()]
            suffix = statement[match.end() : match.end() + 35]
            if (
                _ROOT_CAUSE_HEDGE_BEFORE.search(prefix)
                or _ROOT_CAUSE_HEDGE_AFTER.match(suffix)
                or _NONASSERTIVE_LANGUAGE.search(statement)
            ):
                break
            unsupported_claims.append(statement)
            break
    return unsupported_claims


def _recommendation_contradictions(
    draft: WorkOrderDraft,
    retrieval_response: SOPRetrievalResponse,
) -> list[str] | None:
    if not retrieval_response.chunks:
        return None
    source_text = "\n".join(chunk.content for chunk in retrieval_response.chunks)
    recommendations = [
        item.recommendation
        for item in (
            *draft.recommended_inspection_steps,
            *draft.recommended_corrective_actions,
        )
    ]
    conflicts: list[str] = []
    for recommendation in recommendations:
        if _NEGATION_PATTERN.search(recommendation):
            continue
        recommendation_words = set(_WORD_PATTERN.findall(recommendation.casefold()))
        for match in _NEGATION_PATTERN.finditer(source_text):
            action_phrase = re.split(
                r"\s+(?:and|or)\s+|,\s*",
                match.group(1),
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            action_words = set(_WORD_PATTERN.findall(action_phrase.casefold()))
            action_words -= _STOP_WORDS
            if action_words and action_words.issubset(recommendation_words):
                conflicts.append(recommendation)
                break
    return conflicts
