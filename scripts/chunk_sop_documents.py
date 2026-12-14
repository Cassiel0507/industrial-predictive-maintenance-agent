"""Parse and semantically chunk the local synthetic SOP Markdown corpus."""

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from industrial_maintenance.knowledge.chunking import (  # noqa: E402
    DEFAULT_OVERLAP_WORDS,
    DEFAULT_TARGET_WORDS,
    chunk_documents,
    count_words,
    serialize_chunks_json,
)
from industrial_maintenance.knowledge.document_loader import (  # noqa: E402
    load_markdown_documents,
)
from industrial_maintenance.knowledge.document_parser import (  # noqa: E402
    parse_documents,
)

logger = logging.getLogger(__name__)
DEFAULT_SOURCE = PROJECT_ROOT / "documents" / "sop"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "processed" / "sop_chunks.json"


def main() -> None:
    """Write the parsed SOP chunks as local JSON without external services."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--target-words", type=int, default=DEFAULT_TARGET_WORDS
    )
    parser.add_argument(
        "--overlap-words", type=int, default=DEFAULT_OVERLAP_WORDS
    )
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    loaded_documents = load_markdown_documents(arguments.source_dir)
    parsed_documents = parse_documents(loaded_documents)
    chunks = chunk_documents(
        parsed_documents,
        target_words=arguments.target_words,
        overlap_words=arguments.overlap_words,
    )

    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        serialize_chunks_json(chunks) + "\n",
        encoding="utf-8",
    )
    chunk_sizes = [count_words(chunk.text) for chunk in chunks]
    logger.info(
        "Parsed %d documents into %d chunks (min=%d, max=%d, average=%.1f words); "
        "wrote %s",
        len(parsed_documents),
        len(chunks),
        min(chunk_sizes),
        max(chunk_sizes),
        sum(chunk_sizes) / len(chunk_sizes),
        arguments.output,
    )


if __name__ == "__main__":
    main()
