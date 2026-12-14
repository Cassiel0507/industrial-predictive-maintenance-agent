"""Explicitly download the official UCI AI4I CSV into the ignored raw-data folder."""

import argparse
import csv
import json
import logging
import tempfile
from datetime import UTC, datetime
from io import BytesIO, TextIOWrapper
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

UCI_DATASET_URL = (
    "https://archive.ics.uci.edu/static/public/601/"
    "ai4i+2020+predictive+maintenance+dataset.zip"
)
DATASET_ID = 601
DATASET_DOI = "10.24432/C5HS5C"
DATASET_LICENSE = "CC BY 4.0"
CSV_FILENAME = "ai4i2020.csv"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = PROJECT_ROOT / "data" / "raw" / CSV_FILENAME
logger = logging.getLogger(__name__)


def download_dataset(
    destination: Path, *, overwrite: bool = False
) -> dict[str, object]:
    """Fetch and preserve the official CSV, returning its verified basic metadata."""
    if destination.exists() and not overwrite:
        raise FileExistsError(
            f"{destination} already exists. Use --overwrite only if replacement "
            "is intentional."
        )

    request = Request(
        UCI_DATASET_URL,
        headers={"User-Agent": "industrial-predictive-maintenance-analysis/0.1"},
    )
    with urlopen(request, timeout=60) as response:
        archive_bytes = response.read()

    try:
        with ZipFile(BytesIO(archive_bytes)) as archive:
            csv_members = [
                member
                for member in archive.infolist()
                if Path(member.filename).name.casefold() == CSV_FILENAME.casefold()
            ]
            if len(csv_members) != 1:
                raise ValueError(
                    f"Expected one {CSV_FILENAME} in the official UCI archive; "
                    f"found {[member.filename for member in csv_members]}."
                )
            csv_bytes = archive.read(csv_members[0])
    except BadZipFile as error:
        raise ValueError("The UCI download was not a valid ZIP archive.") from error

    header, row_count = _inspect_csv(csv_bytes)
    if not header:
        raise ValueError("The official CSV has an empty header.")

    metadata: dict[str, object] = {
        "source_url": UCI_DATASET_URL,
        "dataset_id": DATASET_ID,
        "doi": DATASET_DOI,
        "license": DATASET_LICENSE,
        "downloaded_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "file_name": destination.name,
        "row_count": row_count,
        "column_count": len(header),
        "column_names": header,
    }

    _write_atomically(destination, csv_bytes)
    metadata_path = destination.with_name("ai4i2020_metadata.json")
    _write_atomically(
        metadata_path,
        json.dumps(metadata, indent=2, ensure_ascii=False).encode("utf-8"),
    )
    return metadata


def _inspect_csv(csv_bytes: bytes) -> tuple[list[str], int]:
    """Read the CSV header and count non-empty records without altering the file."""
    text = TextIOWrapper(BytesIO(csv_bytes), encoding="utf-8-sig", newline="")
    reader = csv.reader(text)
    try:
        header = next(reader)
    except StopIteration:
        return [], 0
    row_count = sum(1 for row in reader if row)
    return header, row_count


def _write_atomically(destination: Path, content: bytes) -> None:
    """Write a file via a sibling temporary file to avoid partial outputs."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=destination.parent, delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(content)
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_DESTINATION,
        help=f"CSV destination (default: {DEFAULT_DESTINATION})",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing destination only when explicitly requested.",
    )
    arguments = parser.parse_args()
    metadata = download_dataset(arguments.output, overwrite=arguments.overwrite)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    logger.info("Downloaded and verified UCI dataset metadata:\n%s", json.dumps(
        metadata, indent=2, ensure_ascii=False
    ))


if __name__ == "__main__":
    main()
