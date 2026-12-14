"""Document-level recall metrics for supplied ranked SOP results."""

from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictFloat, StrictStr

from industrial_maintenance.knowledge.retrieval import HybridSearchResult


class RetrievalRecallResult(BaseModel):
    """Recall@K over unique SOP document IDs, never over chunks."""

    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["evaluated", "no_relevant_documents"]
    relevant_document_ids: list[StrictStr]
    ranked_document_ids: list[StrictStr]
    recall_at_1: StrictFloat | None
    recall_at_3: StrictFloat | None
    recall_at_5: StrictFloat | None
    no_results: bool


def evaluate_retrieval_recall(
    relevant_document_ids: Iterable[str],
    ranked_results: Sequence[HybridSearchResult],
) -> RetrievalRecallResult:
    """Calculate Recall@1/3/5 using first-seen unique document rankings."""
    relevant_ids = sorted(set(relevant_document_ids))
    ranked_ids = _unique_document_ids(ranked_results)
    if not relevant_ids:
        return RetrievalRecallResult(
            status="no_relevant_documents",
            relevant_document_ids=[],
            ranked_document_ids=ranked_ids,
            recall_at_1=None,
            recall_at_3=None,
            recall_at_5=None,
            no_results=not ranked_ids,
        )

    relevant_set = set(relevant_ids)
    return RetrievalRecallResult(
        status="evaluated",
        relevant_document_ids=relevant_ids,
        ranked_document_ids=ranked_ids,
        recall_at_1=_recall_at_k(ranked_ids, relevant_set, 1),
        recall_at_3=_recall_at_k(ranked_ids, relevant_set, 3),
        recall_at_5=_recall_at_k(ranked_ids, relevant_set, 5),
        no_results=not ranked_ids,
    )


def _unique_document_ids(
    ranked_results: Sequence[HybridSearchResult],
) -> list[str]:
    document_ids: list[str] = []
    seen: set[str] = set()
    for result in ranked_results:
        if result.document_id not in seen:
            seen.add(result.document_id)
            document_ids.append(result.document_id)
    return document_ids


def _recall_at_k(
    ranked_document_ids: Sequence[str],
    relevant_document_ids: set[str],
    k: int,
) -> float:
    retrieved_relevant = set(ranked_document_ids[:k]) & relevant_document_ids
    return len(retrieved_relevant) / len(relevant_document_ids)
