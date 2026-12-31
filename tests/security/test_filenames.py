"""A filename must never choose where a file is written."""
import pytest

NAMES = [
    "../escaped.txt", "..\\escaped.txt", "..\\..\\..\\escaped.txt", "/etc/escaped.txt", "C:\\escaped.txt",
    "C:escaped.txt", "\\\\server\\share\\escaped.txt", "CON.txt", "nul.txt", "a/../../escaped.txt",
    "x" * 400 + ".txt", "tab\tname.txt", "عدالت.txt", "a.txt:stream.txt", "..%2fescaped.txt",
]


@pytest.mark.parametrize("name", NAMES)
def test_nothing_is_written_outside_uploads(client, case_id, isolated, uploads, name):
    before = {p for p in isolated.rglob("*")}
    r = client.post(f"/upload?case_id={case_id}", files={"file": (name, b"some ordinary text")})
    assert r.status_code == 200, r.text
    new = {p for p in isolated.rglob("*") if p.is_file()} - before
    new = {p for p in new if not p.name.startswith("test.db")}
    assert len(new) == 1
    (stored,) = new
    assert stored.parent == uploads and len(stored.stem) == 32 and stored.suffix == ".txt"
    shown = r.json()["filename"]
    assert "/" not in shown and "\\" not in shown and len(shown) <= 200


@pytest.mark.parametrize("name", ["x.exe", "x.pdf.exe", "x", ".txt", "x.txt:evil", "x.html", "x.svg"])
def test_other_types_are_refused(client, case_id, uploads, name):
    r = client.post(f"/upload?case_id={case_id}", files={"file": (name, b"x")})
    assert r.status_code in (400, 422)
    assert not list(uploads.iterdir())
