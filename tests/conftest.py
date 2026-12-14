"""Shared deterministic test fixtures."""

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES_DIRECTORY = Path(__file__).parent / "fixtures"


@pytest.fixture
def sensor_record() -> dict[str, Any]:
    """Return a synthetic AI4I-shaped sensor record."""
    return json.loads((FIXTURES_DIRECTORY / "sensor_sample.json").read_text())


@pytest.fixture
def mocked_retrieval_response() -> dict[str, Any]:
    """Return a deterministic example response from a future retrieval adapter."""
    return json.loads(
        (FIXTURES_DIRECTORY / "mock_retrieval_response.json").read_text()
    )
