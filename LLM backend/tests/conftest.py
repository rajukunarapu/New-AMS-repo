"""Keep regression conversations isolated from real chat state."""
from pathlib import Path
from tempfile import NamedTemporaryFile

import pytest


@pytest.fixture(autouse=True)
def conversation_database(monkeypatch):
    with NamedTemporaryFile(dir=Path(__file__).resolve().parents[1], suffix=".sqlite", delete_on_close=False) as database:
        database.close()
        monkeypatch.setenv("AMS_CONVERSATION_DB_PATH", database.name)
        yield database.name
