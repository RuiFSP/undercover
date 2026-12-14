import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["UNDERCOVER_DB"] = str(Path(tempfile.mkdtemp()) / "undercover.db")

from backend import schema  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    schema.reset_db()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
