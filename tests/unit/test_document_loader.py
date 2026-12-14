"""Offline tests for local Markdown and YAML front-matter loading."""

from pathlib import Path

import pytest

from industrial_maintenance.knowledge.document_loader import (
    DocumentLoadError,
    load_markdown_documents,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOP_DIRECTORY = PROJECT_ROOT / "documents" / "sop"
VALID_FRONT_MATTER = """\
---
document_id: SOP-TEST
title: Test Procedure
document_type: troubleshooting_sop
equipment_type: generic test equipment
revision: "1.0"
status: synthetic_demonstration
language: en
synthetic: true
fault_codes:
  - ERR-TEST
keywords:
  - test
---
"""


def _write_markdown(
    directory: Path, filename: str, content: str
) -> Path:
    path = directory / filename
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_all_ten_sop_sources_and_excludes_catalogue_readme() -> None:
    documents = load_markdown_documents(SOP_DIRECTORY)

    assert len(documents) == 10
    assert all(document.source_path.endswith(".md") for document in documents)
    assert all(document.front_matter["synthetic"] is True for document in documents)
    assert all(not document.body.startswith("---") for document in documents)
    assert all(document.source_path != "README.md" for document in documents)


def test_loads_utf8_front_matter_and_body(tmp_path: Path) -> None:
    content = VALID_FRONT_MATTER + "\n# Café procedure\n\nInspect the façade.\n"
    _write_markdown(tmp_path, "unicode.md", content)

    (document,) = load_markdown_documents(
        tmp_path, excluded_filenames=()
    )

    assert document.front_matter["title"] == "Test Procedure"
    assert "Café" in document.body
    assert "façade" in document.body


def test_rejects_missing_front_matter(tmp_path: Path) -> None:
    _write_markdown(tmp_path, "missing.md", "# No metadata\n\nBody text.\n")

    with pytest.raises(DocumentLoadError, match="missing YAML front matter"):
        load_markdown_documents(tmp_path)


def test_rejects_malformed_yaml_front_matter(tmp_path: Path) -> None:
    content = "---\ndocument_id: [unfinished\n---\nBody text.\n"
    _write_markdown(tmp_path, "malformed.md", content)

    with pytest.raises(DocumentLoadError, match="malformed YAML"):
        load_markdown_documents(tmp_path)


def test_safe_yaml_loader_rejects_python_object_tags(tmp_path: Path) -> None:
    content = (
        "---\n"
        "document_id: !!python/object/apply:builtins.str ['unsafe']\n"
        "---\nBody text.\n"
    )
    _write_markdown(tmp_path, "unsafe-tag.md", content)

    with pytest.raises(DocumentLoadError, match="malformed YAML"):
        load_markdown_documents(tmp_path)


def test_rejects_non_mapping_front_matter(tmp_path: Path) -> None:
    _write_markdown(tmp_path, "sequence.md", "---\n- a\n- b\n---\nBody.\n")

    with pytest.raises(DocumentLoadError, match="must be a mapping"):
        load_markdown_documents(tmp_path)


def test_rejects_empty_body(tmp_path: Path) -> None:
    _write_markdown(tmp_path, "empty.md", VALID_FRONT_MATTER + "\n \t\n")

    with pytest.raises(DocumentLoadError, match="body is empty"):
        load_markdown_documents(tmp_path)


def test_reports_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(DocumentLoadError, match="directory not found"):
        load_markdown_documents(tmp_path / "does-not-exist")


def test_reports_unreadable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_listing(_: Path):
        raise PermissionError("access denied")

    monkeypatch.setattr(Path, "iterdir", fail_listing)

    with pytest.raises(DocumentLoadError, match="Could not list.*access denied"):
        load_markdown_documents(tmp_path)


def test_reports_unreadable_markdown_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_markdown(tmp_path, "unreadable.md", VALID_FRONT_MATTER + "Body.\n")
    original_read_text = Path.read_text

    def fail_for_target(
        path: Path, *args: object, **kwargs: object
    ) -> str:
        if path.name == "unreadable.md":
            raise PermissionError("access denied")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_for_target)

    with pytest.raises(DocumentLoadError, match="Could not read.*access denied"):
        load_markdown_documents(tmp_path)


def test_does_not_ignore_other_malformed_markdown_with_catalogue_present(
    tmp_path: Path,
) -> None:
    _write_markdown(tmp_path, "README.md", "# Catalogue\n")
    _write_markdown(tmp_path, "unexpected.md", "# Missing front matter\n")

    with pytest.raises(DocumentLoadError, match="unexpected.md"):
        load_markdown_documents(tmp_path)
