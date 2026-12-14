"""Read UTF-8 Markdown and safely separate YAML front matter from its body."""

import re
from collections.abc import Collection
from pathlib import Path
from typing import Any

import yaml

from industrial_maintenance.knowledge.models import LoadedMarkdownDocument

_FRONT_MATTER_PATTERN = re.compile(
    r"\A---[ \t]*\r?\n(?P<yaml>.*?)\r?\n---[ \t]*(?:\r?\n|\Z)",
    flags=re.DOTALL,
)


class DocumentLoadError(ValueError):
    """Report a missing, unreadable, or malformed Markdown source document."""


def load_markdown_documents(
    directory: str | Path,
    *,
    excluded_filenames: Collection[str] = ("README.md",),
) -> list[LoadedMarkdownDocument]:
    """Load every Markdown source below a directory except its catalogue README.

    The SOP directory's README is a catalogue, not an SOP source. It is excluded
    explicitly by default; every other Markdown file is parsed or reported as an
    error rather than silently skipped.
    """
    root = Path(directory)
    if not root.is_dir():
        raise DocumentLoadError(f"Markdown document directory not found: {root}")

    excluded_paths = {Path(name).as_posix().casefold() for name in excluded_filenames}
    try:
        directory_entries = list(root.iterdir())
    except OSError as error:
        raise DocumentLoadError(
            f"Could not list Markdown document directory {root}: {error}"
        ) from error
    markdown_paths = sorted(
        (
            path
            for path in directory_entries
            if path.is_file()
            and path.suffix.casefold() == ".md"
            and path.relative_to(root).as_posix().casefold() not in excluded_paths
        ),
        key=lambda path: path.relative_to(root).as_posix().casefold(),
    )
    if not markdown_paths:
        raise DocumentLoadError(f"No Markdown SOP documents found in {root}")

    documents: list[LoadedMarkdownDocument] = []
    for path in markdown_paths:
        source_path = path.relative_to(root).as_posix()
        try:
            markdown = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            raise DocumentLoadError(
                f"Could not read UTF-8 Markdown file {source_path}: {error}"
            ) from error
        documents.append(_separate_front_matter(markdown, source_path))
    return documents


def _separate_front_matter(
    markdown: str, source_path: str
) -> LoadedMarkdownDocument:
    match = _FRONT_MATTER_PATTERN.match(markdown)
    if match is None:
        raise DocumentLoadError(
            f"{source_path}: missing YAML front matter; expected an opening and "
            "closing '---' delimiter."
        )

    try:
        front_matter: Any = yaml.safe_load(match.group("yaml"))
    except yaml.YAMLError as error:
        raise DocumentLoadError(
            f"{source_path}: malformed YAML front matter: {error}"
        ) from error
    if not isinstance(front_matter, dict):
        raise DocumentLoadError(
            f"{source_path}: YAML front matter must be a mapping of metadata fields."
        )

    body = markdown[match.end() :]
    if not body.strip():
        raise DocumentLoadError(f"{source_path}: Markdown body is empty.")
    return LoadedMarkdownDocument(
        source_path=source_path,
        front_matter=front_matter,
        body=body,
    )
