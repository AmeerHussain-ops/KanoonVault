"""Reading warnings are saved with each document, survive a restart and are shown wherever its text is used."""
import json
import sqlite3

import pytest

import core.database as db
from routes import documents
from services import llm_service as llm
from services.checks import note_for_ai, warnings_for_page

GRANTED = "Page 2: the text attached to this page differs from the picture: kept “bail is [granted] today”, other reading “bail is [refused] today”"
FIRST = "Page 1: no text was found. It may be blank or unreadable."
WHOLE = "Scanned pages were read with English-only OCR on this PC."
SAVED = "[Page 1]\nThe hearing took place on 05.01.2024 in court.\n\n[Page 2]\nThe application for bail is granted today 20.01.2024 by the court."
REAL_BACKUP = sqlite3.Connection.backup


@pytest.fixture
def upload(client, case_id, monkeypatch):
    def run(warnings=(FIRST, GRANTED, WHOLE), text=SAVED, case=case_id):
        monkeypatch.setattr(documents, "extract_text_with_warnings", lambda *a: (text, list(warnings)))
        r = client.post(f"/upload?case_id={case}", files={"file": ("order.pdf", b"x")})
        assert r.status_code == 200, r.text
        return r.json()["document_id"]
    return run


def listed(client, case_id):
    return client.get(f"/cases/{case_id}/documents").json()["documents"]


def rows(path, table):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(f"SELECT * FROM {table}").fetchall()
    finally:
        conn.close()


def make_old(path):
    """Turn the test database into one from before warnings were saved."""
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE document_checks")
    conn.commit()
    conn.close()


def backups(path):
    folder = path.parent / "backups"
    return sorted(folder.iterdir()) if folder.exists() else []


# ── Saving ─────────────────────────────────────────────────────────────────

def test_warnings_are_saved_and_survive_a_restart(client, case_id, upload):
    upload()
    db.init_db()  # what starting the app again does
    doc = listed(client, case_id)[0]
    assert doc["checked"] and doc["warnings"] == [FIRST, GRANTED, WHOLE]


def test_no_warnings_is_not_the_same_as_never_checked(client, case_id, upload):
    upload(warnings=())
    db.create_document(case_id=case_id, original_filename="old.pdf", stored_file_path="x")
    status = {d["filename"]: (d["checked"], d["warnings"]) for d in listed(client, case_id)}
    assert status == {"order.pdf": (True, []), "old.pdf": (False, [])}


def test_warnings_stay_through_trash_and_go_with_permanent_delete(client, case_id, upload):
    upload()
    db.soft_delete_case(case_id)
    db.restore_case(case_id)
    assert listed(client, case_id)[0]["warnings"]
    db.delete_case_cascade_sql(case_id)
    assert rows(db.DB_PATH, "document_checks") == []


def test_nothing_is_saved_for_a_deleted_document():
    assert db.save_document_check(999, ["x"]) is False
    assert rows(db.DB_PATH, "document_checks") == []


# ── Upgrading an older database ────────────────────────────────────────────

def test_upgrade_backs_up_first_keeps_every_row_and_can_be_restored(client, case_id, upload):
    upload()
    make_old(db.DB_PATH)
    tables = ("cases", "documents", "ocr_texts", "text_chunks", "timeline_events")
    before = {t: rows(db.DB_PATH, t) for t in tables}
    assert all(before.values())

    db.init_db()
    [backup] = backups(db.DB_PATH)
    assert backup.suffix == ".db"
    assert {t: rows(db.DB_PATH, t) for t in tables} == before
    assert {t: rows(backup, t) for t in tables} == before
    assert not listed(client, case_id)[0]["checked"]

    db.init_db()
    assert backups(db.DB_PATH) == [backup], "the second start must not upgrade again"

    # Restore, as the README says: damage the database, then put the backup in its place.
    db.soft_delete_case(case_id)
    for suffix in ("", "-wal", "-shm"):
        db.DB_PATH.with_name(db.DB_PATH.name + suffix).unlink(missing_ok=True)
    db.DB_PATH.write_bytes(backup.read_bytes())
    db.init_db()
    assert {t: rows(db.DB_PATH, t) for t in tables} == before
    assert client.get("/cases").status_code == 200 and listed(client, case_id)[0]["filename"] == "order.pdf"


def test_rows_still_in_the_write_ahead_file_are_in_the_backup(case_id):
    make_old(db.DB_PATH)
    writer = db.get_conn()
    writer.execute("PRAGMA wal_autocheckpoint=0")
    with writer:
        writer.execute("INSERT INTO cases (case_name) VALUES ('Only in the WAL')")
    db.init_db()
    [backup] = backups(db.DB_PATH)
    assert "Only in the WAL" in str(rows(backup, "cases"))
    writer.close()


class BadBackup(sqlite3.Connection):
    problem = None

    def backup(self, target, **kw):
        if self.problem == "disk full":
            raise sqlite3.OperationalError("database or disk is full")
        REAL_BACKUP(self, target, **kw)
        target.execute("DELETE FROM cases")
        target.commit()


@pytest.mark.parametrize("problem", ["disk full", "wrong copy", "no folder"])
def test_failed_backup_stops_the_upgrade_and_changes_nothing(case_id, monkeypatch, problem):
    make_old(db.DB_PATH)
    before = db.DB_PATH.read_bytes()
    if problem == "no folder":
        (db.DB_PATH.parent / "backups").write_text("a file is in the way")
    else:
        real = sqlite3.connect
        monkeypatch.setattr(BadBackup, "problem", problem)
        monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: real(*a, **{**kw, "factory": BadBackup}))
    with pytest.raises(db.BackupFailed, match="was not changed"):
        db.init_db()
    assert db.DB_PATH.read_bytes() == before
    if problem != "no folder":
        assert backups(db.DB_PATH) == [], "a failed copy must not look like a backup"


def test_a_damaged_database_is_not_upgraded(tmp_path, monkeypatch):
    path = tmp_path / "broken.db"
    path.write_bytes(b"not a database" * 100)
    monkeypatch.setattr(db, "DB_PATH", path)
    with pytest.raises(db.BackupFailed):
        db.init_db()
    assert path.read_bytes() == b"not a database" * 100


def test_a_new_database_needs_no_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "new.db")
    db.init_db()
    assert backups(tmp_path / "new.db") == []


# ── Check now ──────────────────────────────────────────────────────────────

def test_check_now_saves_warnings_and_changes_nothing_else(client, case_id, upload, monkeypatch):
    doc = upload()
    make_old(db.DB_PATH)
    db.init_db()
    tables = ("ocr_texts", "text_chunks", "chunk_texts", "timeline_events")
    before = {t: rows(db.DB_PATH, t) for t in tables}

    new = SAVED.replace("granted", "refused")
    monkeypatch.setattr(documents, "extract_text_with_warnings", lambda *a: (new, [WHOLE]))
    for _ in range(2):  # a second check replaces the first
        result = client.post(f"/documents/{doc}/check?case_id={case_id}").json()
        assert result["checked"] and result["warnings"][-1] == WHOLE and len(result["warnings"]) == 2
        assert result["warnings"][0].startswith("Page 2: the text saved in this app differs")
        assert "[granted]" in result["warnings"][0] and "[refused]" in result["warnings"][0]
        assert listed(client, case_id)[0]["warnings"] == result["warnings"]
    assert {t: rows(db.DB_PATH, t) for t in tables} == before


def test_check_now_on_the_same_reading_finds_no_difference(client, case_id, upload):
    doc = upload(warnings=())
    assert client.post(f"/documents/{doc}/check?case_id={case_id}").json()["warnings"] == []


def test_a_failed_check_leaves_the_document_never_checked(client, case_id, uploads, monkeypatch):
    doc = db.create_document(case_id=case_id, original_filename="old.pdf", stored_file_path=str(uploads / "gone.pdf"))
    assert client.post(f"/documents/{doc}/check?case_id={case_id}").status_code == 404
    (uploads / "gone.pdf").write_bytes(b"not a pdf")
    def fail(*a):
        raise RuntimeError("SECRET PAGE TEXT")
    monkeypatch.setattr(documents, "extract_text_with_warnings", fail)
    r = client.post(f"/documents/{doc}/check?case_id={case_id}")
    assert r.status_code == 500 and "SECRET" not in r.text
    assert not listed(client, case_id)[0]["checked"]


def test_check_now_needs_the_right_case(client, upload):
    doc = upload()
    other = client.post("/case/create", json={"case_name": "Other"}).json()["case_id"]
    assert client.post(f"/documents/{doc}/check?case_id={other}").status_code == 404


def test_the_audit_log_does_not_hold_the_warnings(client, case_id, upload):
    doc = upload()
    client.post(f"/documents/{doc}/check?case_id={case_id}")
    log = str(rows(db.DB_PATH, "audit_logs"))
    assert "document_checked" in log and "granted" not in log


# ── Where the warnings are shown ───────────────────────────────────────────

def test_timeline_events_carry_the_warnings_of_their_page(client, case_id, upload):
    upload()
    db.add_timeline_event(case_id, "2024-01-01", "Added by hand")
    events = {e["event_date"]: e for e in client.get(f"/timeline/{case_id}").json()["events"]}
    assert events["2024-01-05"]["warnings"] == [FIRST, WHOLE]
    assert events["2024-01-20"]["warnings"] == [GRANTED, WHOLE]
    assert events["2024-01-01"]["checked"] is None and events["2024-01-01"]["warnings"] == []


def test_old_timeline_events_are_never_checked(client, case_id, upload):
    upload()
    make_old(db.DB_PATH)
    db.init_db()
    assert {e["checked"] for e in client.get(f"/timeline/{case_id}").json()["events"]} == {False}


def ask(client, case_id, monkeypatch, question="Was the application for bail granted?"):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    seen = []
    async def model(name, system, q, key):
        seen.append(system)
        yield "Bail was granted."
    monkeypatch.setattr(llm, "_stream_model", model)
    body = client.post("/chat/query", json={"question": question, "case_id": case_id}).text
    return [json.loads(l[6:]) for l in body.split("\n") if l], seen[0]


def test_chat_shows_both_versions_even_if_the_ai_names_one(client, case_id, upload, monkeypatch):
    upload()
    events, prompt = ask(client, case_id, monkeypatch)
    kinds = [e["type"] for e in events]
    assert kinds.index("warning") < kinds.index("token")
    message = next(e for e in events if e["type"] == "warning")["message"]
    assert "Two readings differ in order.pdf (page 2), and neither is certain" in message
    page = next(s for s in events[-2]["sources"] if s["page"] == 2)
    assert page["warnings"] == [GRANTED, WHOLE]
    assert "[refused]" in prompt and "Never choose one" in prompt


def test_chat_says_when_a_document_was_never_checked(client, case_id, upload, monkeypatch):
    upload()
    make_old(db.DB_PATH)
    db.init_db()
    events, prompt = ask(client, case_id, monkeypatch)
    assert "Never checked" in next(e for e in events if e["type"] == "warning")["message"]
    assert "READING NOT CHECKED" in prompt and not events[-2]["sources"][0]["checked"]


def test_chat_has_no_warning_when_there_is_nothing_to_warn_about(client, case_id, upload, monkeypatch):
    upload(warnings=())
    events, _ = ask(client, case_id, monkeypatch)
    assert "warning" not in [e["type"] for e in events]


def test_unknown_page_gets_every_warning():
    assert warnings_for_page([FIRST, GRANTED], None) == [FIRST, GRANTED]
    assert warnings_for_page([GRANTED.replace("Page 2", "Page 20")], 2) == []


def test_the_warning_about_a_passage_is_never_cut_for_the_ai():
    others = [f"Page 2: x differs: kept “aa [{n}] bb”, other reading “aa [0] bb”" for n in range(100, 200)]
    note = note_for_ai("The application for bail is granted today by the court.", True, others + [GRANTED])
    assert "refused" in note and "71 more warnings" in note
