"""Only the app's own pages on this PC may call it, and only valid values are stored."""
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
LOCAL = "http://127.0.0.1:8000"


@pytest.mark.parametrize("headers", [
    {"host": "evil.example"}, {"host": "evil.example:8000"}, {"host": "192.168.1.5:8000"}, {"host": ""},
    {"host": "localhost.evil.example"}, {"host": "127.0.0.1@evil.example"}, {"host": "["}, {"host": "evil@localhost"},
    {"origin": "https://evil.example"}, {"origin": "null"}, {"origin": "http://localhost:3000"},
    {"origin": "http://127.0.0.1:8000.evil.example"}, {"origin": ""},
    {"sec-fetch-site": "cross-site", "sec-fetch-mode": "no-cors", "sec-fetch-dest": "image"},
    {"sec-fetch-site": "same-site", "sec-fetch-mode": "cors", "sec-fetch-dest": "empty"},
    {"sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate", "sec-fetch-dest": "iframe"},
])
@pytest.mark.parametrize("path", ["/cases", "/", "/static/app.js"])
def test_other_sites_and_hosts_are_refused(client, headers, path):
    r = client.get(path, headers=headers)
    assert r.status_code == 403
    assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize("headers", [
    {}, {"origin": LOCAL}, {"host": "localhost:8000", "origin": "http://localhost:8000"}, {"host": "[::1]:8000"},
    {"sec-fetch-site": "same-origin"}, {"sec-fetch-site": "none", "sec-fetch-mode": "navigate"},
    {"sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate", "sec-fetch-dest": "document"},
])
def test_own_pages_are_allowed(client, headers):
    assert client.get("/cases", headers=headers).status_code == 200


def test_other_sites_cannot_change_data(client, case_id):
    evil = {"origin": "https://evil.example", "sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate", "sec-fetch-dest": "document"}
    assert client.post("/case/create", json={"case_name": "x"}, headers=evil).status_code == 403
    assert client.delete(f"/cases/{case_id}", headers=evil).status_code == 403
    assert client.options("/cases", headers={**evil, "access-control-request-method": "DELETE"}).status_code == 403


def test_start_script_listens_on_this_pc_only():
    for name in ("start.bat", "CONTRIBUTING.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "0.0.0.0" not in text and "--host 127.0.0.1" in text


SCRIPT = "<img src=x onerror=alert(1)>"


@pytest.mark.parametrize("value", [SCRIPT, "2024-02-31", "2024-1-5", "2024-01-05" + SCRIPT, "۲۰۲۴-۰۱-۰۵", "2024-01-05\n"])
def test_bad_dates_are_not_stored(client, case_id, value):
    assert client.post("/timeline/event", json={"case_id": case_id, "event_date": value, "event_desc": "x"}).status_code == 422
    assert client.post(f"/case/update/{case_id}", json={"status": "closed", "date": value}).status_code == 422
    assert client.get(f"/timeline/{case_id}").json()["events"] == []


def test_bad_status_is_not_stored(client, case_id):
    assert client.post(f"/case/update/{case_id}", json={"status": SCRIPT, "date": "2024-01-05"}).status_code == 422
    assert client.get("/cases").json()[0]["status"] == "active"


def test_good_values_are_stored(client, case_id):
    assert client.post(f"/case/update/{case_id}", json={"status": "closed", "date": "2024-01-05"}).status_code == 200
    for value in ("2024-01-05", None, ""):
        assert client.post("/timeline/event", json={"case_id": case_id, "event_date": value, "event_desc": "x"}).status_code == 200
    assert [e["event_date"] for e in client.get(f"/timeline/{case_id}").json()["events"]] == ["2024-01-05", None, None]


# ── API keys ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status, valid", [(200, True), (401, False), (429, False), (500, False), (404, False)])
def test_key_test_uses_no_model_and_keeps_the_key_private(client, monkeypatch, capsys, status, valid):
    from services import api_key_service
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(status, text="detail sk-TOP-SECRET")

    real = httpx.AsyncClient
    monkeypatch.setattr(api_key_service.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    r = client.post("/api/setup/test-api-key", json={"api_key": "sk-TOP-SECRET"})
    assert r.json()["valid"] is valid
    assert str(sent[0].url) == "https://openrouter.ai/api/v1/key" and not sent[0].content
    assert "SECRET" not in r.text + capsys.readouterr().out


def test_keys_are_refused_in_the_address(client):
    for route in ("test-api-key", "save-api-key"):
        assert client.post(f"/api/setup/{route}?api_key=sk-x").status_code == 422
    page = (ROOT / "frontend" / "setup.html").read_text(encoding="utf-8")
    assert "api_key=" not in page


@pytest.mark.parametrize("body", [
    {"api_key": ""}, {"api_key": "a b"}, {"api_key": "a\nOCR_VISION_URL=https://evil.example"},
    {"api_key": "ok", "key_type": "PATH"},
])
def test_bad_keys_are_not_saved(client, body):
    assert client.post("/api/setup/save-api-key", json=body).status_code == 422


def test_a_refused_key_is_not_repeated_back(client):
    r = client.post("/api/setup/test-api-key", json={"api_key": "sk-TOP SECRET"})
    assert r.status_code == 422 and "TOP" not in r.text and r.json()["detail"][0]["msg"]


def test_keys_are_not_shared_between_services(monkeypatch):
    from core import config
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert config.get_api_key("OCR_VISION") == "" and config.get_api_key("ROBOFLOW") == ""


def test_vision_ocr_is_off_without_both_key_and_address(tmp_path):
    """Reads the config in a new process, as a real start does."""
    import os, subprocess, sys
    code = "from services.ocr_service import vision_ocr_available as v; print('ON' if v() else 'OFF')"

    def state(**env):
        full = {**os.environ, "OCR_VISION_API_KEY": "", "OCR_VISION_URL": "", "PYTHONDONTWRITEBYTECODE": "1", **env}
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=full, capture_output=True, text=True).stdout.split()[-1]

    assert state(TIMELINE_API_KEY="t", OPENROUTER_API_KEY="o", OCR_VISION_URL="https://x.test") == "OFF"
    assert state(OCR_VISION_API_KEY="k") == "OFF"
    assert state(OCR_VISION_API_KEY="k", OCR_VISION_URL="https://x.test") == "ON"


def test_no_personal_workspace_address_is_shipped():
    for name in ("core/config.py", ".env.example", "packaging/launcher.py", "README.md"):
        assert "ameer-hussain" not in (ROOT / name).read_text(encoding="utf-8")
