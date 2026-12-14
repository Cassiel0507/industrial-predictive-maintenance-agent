"""Validated loading of manually curated synthetic-SOP evaluation cases."""

import json
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)

from industrial_maintenance.knowledge.document_loader import (
    DocumentLoadError,
    load_markdown_documents,
)
from industrial_maintenance.knowledge.document_parser import (
    DocumentValidationError,
    parse_documents,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET_PATH = _PROJECT_ROOT / "data" / "evaluation" / "sop_relevance.json"
DEFAULT_SOP_DIRECTORY = _PROJECT_ROOT / "documents" / "sop"


class EvaluationDatasetError(ValueError):
    """Report a missing, invalid, or ungrounded evaluation dataset."""


class EvaluationCase(BaseModel):
    """One manual document-level relevance judgment and work-order checklist."""

    model_config = ConfigDict(extra="forbid", strict=True)

    case_id: StrictStr = Field(min_length=1)
    scenario: StrictStr = Field(min_length=1)
    relevant_document_ids: list[StrictStr] = Field(min_length=1)
    relevant_fault_codes: list[StrictStr] = Field(min_length=1)
    expected_evidence_topics: list[StrictStr] = Field(min_length=1)
    expected_sections: list[StrictStr] = Field(min_length=1)
    expected_work_order_requirements: list[StrictStr] = Field(min_length=1)
    relevance_notes: StrictStr = Field(min_length=1)

    @field_validator("case_id", "scenario", "relevance_notes")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value

    @field_validator(
        "relevant_document_ids",
        "relevant_fault_codes",
        "expected_evidence_topics",
        "expected_sections",
        "expected_work_order_requirements",
    )
    @classmethod
    def reject_blank_list_values(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("list values must not be blank")
        return values

    @model_validator(mode="after")
    def require_unique_judgments(self) -> "EvaluationCase":
        for field_name in (
            "relevant_document_ids",
            "relevant_fault_codes",
            "expected_evidence_topics",
            "expected_sections",
        ):
            values = getattr(self, field_name)
            if len(values) != len(set(values)):
                raise ValueError(f"{field_name} must not contain duplicates")
        return self


class EvaluationDataset(BaseModel):
    """Versioned, exactly 20-case evaluation set for the synthetic SOP corpus."""

    model_config = ConfigDict(extra="forbid", strict=True)

    dataset_version: StrictStr = Field(min_length=1)
    judgment_source: Literal["manual_synthetic_sop_review"]
    notes: StrictStr = Field(min_length=1)
    cases: list[EvaluationCase] = Field(min_length=20, max_length=20)

    @model_validator(mode="after")
    def require_unique_case_ids(self) -> "EvaluationDataset":
        case_ids = [case.case_id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("evaluation case IDs must be unique")
        return self


def load_evaluation_dataset(
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    *,
    sop_directory: str | Path = DEFAULT_SOP_DIRECTORY,
) -> EvaluationDataset:
    """Load the 20-case JSON and verify IDs, codes, and sections against SOPs."""
    path = Path(dataset_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise EvaluationDatasetError(
            f"Could not load evaluation dataset {path}: {error}"
        ) from error

    try:
        dataset = EvaluationDataset.model_validate(payload)
        parsed_documents = parse_documents(load_markdown_documents(sop_directory))
    except (ValidationError, DocumentLoadError, DocumentValidationError) as error:
        raise EvaluationDatasetError(
            f"Evaluation dataset or SOP corpus is invalid: {error}"
        ) from error

    documents_by_id = {
        document.metadata.document_id: document for document in parsed_documents
    }
    for case in dataset.cases:
        missing_documents = sorted(
            set(case.relevant_document_ids) - documents_by_id.keys()
        )
        if missing_documents:
            raise EvaluationDatasetError(
                f"{case.case_id} references unknown SOP document IDs: "
                + ", ".join(missing_documents)
            )

        relevant_documents = [
            documents_by_id[document_id]
            for document_id in case.relevant_document_ids
        ]
        if not all(document.metadata.synthetic for document in relevant_documents):
            raise EvaluationDatasetError(
                f"{case.case_id} references a non-synthetic SOP document."
            )

        available_codes = {
            code
            for document in relevant_documents
            for code in document.metadata.fault_codes
        }
        unsupported_codes = sorted(set(case.relevant_fault_codes) - available_codes)
        if unsupported_codes:
            raise EvaluationDatasetError(
                f"{case.case_id} uses fault codes not present in its relevant "
                "SOP metadata: " + ", ".join(unsupported_codes)
            )

        available_sections = {
            section_name
            for document in relevant_documents
            for section in document.sections
            for section_name in (
                section.title,
                section.title.split(". ", maxsplit=1)[-1],
            )
        }
        unknown_sections = sorted(set(case.expected_sections) - available_sections)
        if unknown_sections:
            raise EvaluationDatasetError(
                f"{case.case_id} references unknown SOP sections: "
                + ", ".join(unknown_sections)
            )

    return dataset
