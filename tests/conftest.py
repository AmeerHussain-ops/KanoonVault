"""
Shared set-up. Tests never use real cases, saved API keys or the internet:
the database and uploads are temporary, ChromaDB and the credential store are
fake, and connections to other computers are blocked.
"""
import os
import socket
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Set before the app is imported. An existing value stops .env from filling it in.
for name in ("OPENROUTER_API_KEY", "TIMELINE_API_KEY", "OCR_VISION_API_KEY", "OCR_VISION_URL", "ROBOFLOW_API_KEY"):
    os.environ[name] = ""
os.environ["OPENROUTER_URL"] = "https://openrouter.ai/api/v1/chat/completions"
os.environ["TIMELINE_URL"] = "https://openrouter.ai/api/v1/chat/completions"
os.environ["OPENROUTER_MODEL"] = "test/primary"
os.environ["OPENROUTER_FALLBACK_MODEL"] = "test/fallback"


class _FakeCollection:
    def add(self, **kwargs):
        pass

    def delete(self, **kwargs):
        pass


class _FakeChroma:
    def __init__(self, *args, **kwargs):
        pass

    def get_collection(self, name):
        return _FakeCollection()

    create_collection = get_collection


# The real client creates chroma_db/ in the project as soon as it is imported.
_chroma = types.ModuleType("chromadb")
_chroma.PersistentClient = _FakeChroma
sys.modules["chromadb"] = _chroma
_chroma.config = types.ModuleType("chromadb.config")
_chroma.config.Settings = dict
sys.modules["chromadb.config"] = _chroma.config


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    import core.credentials as credentials
    import core.database as database
    import routes.documents as documents
    import routes.helpers as helpers

    uploads = tmp_path / "data" / "uploads"
    uploads.mkdir(parents=True)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "data" / "test.db")
    monkeypatch.setattr(helpers, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(documents, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(credentials, "load_api_key", lambda key_type: None)
    monkeypatch.setattr(credentials, "save_api_key", lambda key_type, key: True)

    real_connect = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"A test tried to use the network: {address[0]}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    database.init_db()
    return tmp_path


@pytest.fixture
def uploads(isolated):
    return isolated / "data" / "uploads"


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app, base_url="http://127.0.0.1:8000")


@pytest.fixture
def case_id(client):
    return client.post("/case/create", json={"case_name": "State vs Test"}).json()["case_id"]
