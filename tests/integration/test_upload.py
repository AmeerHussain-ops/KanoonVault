"""Uploading through the real HTTP route."""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import core.database as db
from routes import documents

TEXT = "FIR registered on 05.01.2024 at Police Station Saddar against the accused."


def send(client, case_id, name="order.txt", data=TEXT.encode()):
    return client.post(f"/upload?case_id={case_id}", files={"file": (name, data)})


def test_upload_then_open(client, case_id):
    result = send(client, case_id).json()
    assert result["filename"] == "order.txt" and result["warnings"] == []
    assert result["events_extracted"] == 1
    opened = client.get(f"/documents/{result['document_id']}/open?case_id={case_id}")
    assert opened.text == TEXT and "order.txt" in opened.headers["content-disposition"]
    assert client.get(f"/documents/{result['document_id']}/preview?case_id={case_id}").json()["text"] == TEXT


def test_files_stored_under_their_old_names_still_open(client, case_id, uploads):
    (uploads / "old name.txt").write_text(TEXT)
    doc = db.create_document(case_id=case_id, original_filename="old name.txt",
                             stored_file_path=str(uploads / "old name.txt"), mime_type="txt")
    assert client.get(f"/documents/{doc}/open?case_id={case_id}").text == TEXT


def test_same_name_twice_keeps_both(client, case_id, uploads):
    names = [send(client, case_id).json()["filename"] for _ in range(2)]
    assert names == ["order.txt", "order.txt"]
    assert len(list(uploads.iterdir())) == 2


def slow_reading(monkeypatch):
    """Reading waits until `finish` is set. Returns (started, finish, most readings at once)."""
    started, finish, running, most = threading.Event(), threading.Event(), [], []
    def read(*a):
        running.append(1)
        most.append(len(running))
        started.set()
        finish.wait(10)
        running.pop()
        return TEXT, []
    monkeypatch.setattr(documents, "extract_text_with_warnings", read)
    return started, finish, most


def test_the_app_answers_while_a_document_is_read(client, case_id, monkeypatch):
    started, finish, most = slow_reading(monkeypatch)
    with client, ThreadPoolExecutor() as pool:
        uploads = [pool.submit(send, client, case_id, f"{n}.pdf") for n in range(2)]
        assert started.wait(5)
        try:
            assert pool.submit(client.get, "/cases").result(timeout=5).status_code == 200
        finally:
            finish.set()
        assert [u.result().status_code for u in uploads] == [200, 200]
    assert most == [1, 1]


def test_waiting_uploads_leave_room_for_the_rest_of_the_app(client, case_id, monkeypatch):
    started, finish, _ = slow_reading(monkeypatch)
    with client, ThreadPoolExecutor(60) as pool:
        uploads = [pool.submit(send, client, case_id, f"{n}.pdf") for n in range(50)]
        assert started.wait(5)
        try:
            assert pool.submit(client.get, "/cases").result(timeout=5).status_code == 200
        finally:
            finish.set()
        codes = [u.result().status_code for u in uploads]
    assert set(codes) == {200, 503} and codes.count(200) >= documents._MAX_UPLOADS


def test_a_failed_reading_does_not_block_the_next_upload(client, case_id):
    for _ in range(documents._MAX_UPLOADS + 1):
        assert send(client, case_id, "fake.pdf", b"just text").status_code == 422
    assert send(client, case_id).status_code == 200
    assert not documents._reading.locked()


def test_opening_the_timeline_during_an_upload_adds_nothing_twice(client, case_id, monkeypatch):
    from services import case_service
    extract, calls = case_service.extract_timeline_events, []
    def read_events(text, name):
        calls.append(name)
        if len(calls) == 1:  # the text is stored, the events are not
            assert client.get(f"/timeline/{case_id}").json()["events"] == []
        return extract(text, name)
    monkeypatch.setattr(case_service, "extract_timeline_events", read_events)
    assert send(client, case_id).status_code == 200
    assert len(calls) == 1 and len(client.get(f"/timeline/{case_id}").json()["events"]) == 1


@pytest.mark.parametrize("events", [[], [{"event_date": "2024-03-12", "event_desc": "Arrest", "source_file": "a"}]])
def test_a_case_purged_while_its_document_is_added_leaves_nothing(client, case_id, uploads, monkeypatch, events):
    from routes.helpers import purge_case_physical
    from services import case_service, vector_memory_service as vectors
    def purge(*a):
        purge_case_physical(case_id)
        return events
    monkeypatch.setattr(case_service, "extract_timeline_events", purge)
    removed = []
    monkeypatch.setattr(case_service, "delete_document_chunks", lambda c, d: removed.append(d))
    assert send(client, case_id).status_code == 409
    assert removed and not list(uploads.iterdir())
    for table in ("documents", "ocr_texts", "text_chunks", "chunk_texts", "timeline_events"):
        assert db.get_conn().execute(f"SELECT COUNT(*) FROM {table} WHERE case_id=?", (case_id,)).fetchone()[0] == 0


def test_purging_clears_the_search_index_after_the_records_too(client, case_id, monkeypatch):
    """A document being added can store index entries after the first cleanup."""
    from routes.helpers import purge_case_physical
    from services import vector_memory_service as vectors
    case_still_there = []
    monkeypatch.setattr(vectors, "delete_vector_embeddings_for_case",
                        lambda c: case_still_there.append(db.get_case_row(c) is not None))
    assert purge_case_physical(case_id)[0]
    assert case_still_there == [True, False]


def test_a_case_deleted_during_reading_gets_no_document(client, case_id, uploads, monkeypatch):
    def read(*a):
        db.soft_delete_case(case_id)
        return TEXT, []
    monkeypatch.setattr(documents, "extract_text_with_warnings", read)
    r = send(client, case_id)
    assert r.status_code == 409 and "deleted" in r.json()["detail"]
    assert not list(uploads.iterdir()) and not db.list_documents(case_id)


def test_hidden_text_that_contradicts_the_picture_is_reported(client, case_id, tmp_path, monkeypatch):
    """The attached text says granted, the picture says refused. Everything else is the same."""
    from tests.unit.test_ocr_pages import HIDDEN, scan_with_text
    from services import ocr_service as ocr
    seen = HIDDEN.replace("granted", "refused")
    monkeypatch.setattr(ocr, "_read_either_way_up", lambda b, e: (ocr.LocalReading(seen), b, e))
    pdf = scan_with_text(tmp_path / "order.pdf", invisible=True).read_bytes()
    result = send(client, case_id, "order.pdf", pdf).json()
    assert any("[granted]" in w and "[refused]" in w for w in result["warnings"])


@pytest.fixture
def limit_1mb(monkeypatch):
    import config
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 1)
    return 1024 * 1024


def test_upload_limit(client, case_id, uploads, limit_1mb):
    assert client.get("/upload/limit").json()["max_bytes"] == limit_1mb
    assert send(client, case_id, data=b"a" * limit_1mb).status_code == 200
    kept = len(list(uploads.iterdir()))
    for size in (limit_1mb + 1, 3 * limit_1mb):  # just over, and refused by its declared size
        r = send(client, case_id, data=b"a" * size)
        assert r.status_code == 413 and "The limit is 1 MB" in r.json()["detail"]
    assert len(list(uploads.iterdir())) == kept and len(db.list_documents(case_id)) == 1


@pytest.mark.parametrize("declared", [{}, {"content-length": "10"}])
def test_upload_limit_counts_bytes_when_the_size_is_missing_or_false(client, case_id, uploads, limit_1mb, declared):
    def body():
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
        for _ in range(30):
            yield b"a" * 100_000
        yield b"\r\n--x--\r\n"
    r = client.post(f"/upload?case_id={case_id}", content=body(),
                    headers={"content-type": "multipart/form-data; boundary=x", **declared})
    assert r.status_code == 413 and "too large" in r.json()["detail"]
    assert not list(uploads.iterdir()) and not db.list_documents(case_id)


@pytest.mark.parametrize("value, expected", [
    ("", 100), ("25", 25), (" 7 ", 7), ("0", 100), ("-5", 100), ("abc", 100), ("1.5", 100), ("²", 100)])
def test_a_bad_limit_setting_uses_the_default(monkeypatch, value, expected):
    from core.config import _positive_int
    monkeypatch.setenv("MAX_UPLOAD_MB", value)
    assert _positive_int("MAX_UPLOAD_MB", 100) == expected


def test_unreadable_file_is_refused_and_removed(client, case_id, uploads):
    r = send(client, case_id, "fake.pdf", b"just text")
    assert r.status_code == 422 and "PDF" in r.json()["detail"]
    assert not list(uploads.iterdir()) and not db.list_documents(case_id)


def test_no_text_is_a_warning_not_content(client, case_id):
    result = send(client, case_id, "blank.txt", b"   ").json()
    assert result["warnings"] and result["ocr_preview"] == ""
    assert db.list_case_documents_with_ocr(case_id)[0]["content"] == ""


def test_error_detail_is_not_shown(client, case_id, uploads, monkeypatch):
    def broken(*a):
        raise RuntimeError("C:/secret/path")
    monkeypatch.setattr(documents, "extract_text_with_warnings", broken)
    r = send(client, case_id)
    assert r.status_code == 500 and "secret" not in r.text
    assert not list(uploads.iterdir())


def test_failed_upload_leaves_nothing_behind(client, case_id, uploads, monkeypatch):
    from services import case_service
    send(client, case_id, "first.txt")
    before = [db.get_conn().execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("documents", "ocr_texts", "text_chunks", "chunk_texts", "timeline_events")]
    def broken(*a):
        raise RuntimeError("C:/secret/path")
    monkeypatch.setattr(case_service, "extract_timeline_events", broken)
    r = send(client, case_id, "second.txt")
    assert r.status_code == 500 and "secret" not in r.text and "not added" in r.json()["detail"]
    after = [db.get_conn().execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
             for t in ("documents", "ocr_texts", "text_chunks", "chunk_texts", "timeline_events")]
    assert after == before and len(list(uploads.iterdir())) == 1


def test_standalone_ocr_route_is_gone(client):
    assert client.post("/ocr/process", files={"file": ("a.txt", b"x")}).status_code in (404, 405)


def test_document_needs_its_own_case(client, case_id):
    doc = send(client, case_id).json()["document_id"]
    other = client.post("/case/create", json={"case_name": "Other"}).json()["case_id"]
    assert client.get(f"/documents/{doc}/open?case_id={other}").status_code == 404
