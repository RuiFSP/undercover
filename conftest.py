import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["UNDERCOVER_DB"] = str(Path(tempfile.mkdtemp()) / "undercover.db")

from backend import db  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    db.reset_db()
    yield
    db.reset_db()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
