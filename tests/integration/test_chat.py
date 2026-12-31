"""Chat keeps all its text, names its sources and says when an answer is incomplete."""
import json

import httpx
import pytest

import core.database as db
from services import llm_service as llm


def chunk(text=None, finish=None, **extra):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": finish}], **extra})


@pytest.fixture
def ask(client, case_id, monkeypatch):
    """ask(question, *replies) → (events, requests). A reply is a list of SSE lines, a status code or an exception."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-TOP-SECRET")
    doc = db.create_document(case_id=case_id, original_filename="order.pdf", stored_file_path="x", mime_type="pdf")
    db.create_text_chunk(case_id, doc, "Bail was granted on 20.01.2024 by the Sessions Court.", 0)

    def run(question, *replies, case=case_id):
        replies, sent = list(replies), []

        def handler(request):
            sent.append(json.loads(request.content))
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            if isinstance(reply, int):
                return httpx.Response(reply, text="provider detail sk-TOP-SECRET")
            return httpx.Response(200, text="\n\n".join(reply) + "\n\n")

        real = httpx.AsyncClient
        with monkeypatch.context() as m:
            m.setattr(llm.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
            body = client.post("/chat/query", json={"question": question, "case_id": case}).text
        lines = [l for l in body.split("\n") if l]
        assert all(l.startswith("data: ") for l in lines), "every line must be one whole event"
        events = [json.loads(l[6:]) for l in lines]
        assert events[-1] == {"type": "done"}
        assert "SECRET" not in body
        return events[:-1], sent

    return run


def kinds(events):
    return [e["type"] for e in events]


def text(events):
    return "".join(e["text"] for e in events if e["type"] == "token")


ANSWER = "Bail:\n- granted on 20.01.2024\n\nعدالت"


def test_line_breaks_and_sources_survive(ask):
    events, _ = ask("Was bail granted?", [": keep-alive", chunk("Bail:\n"), chunk("- granted on 20.01.2024"),
                                          chunk("\n\n"), chunk("عدالت"), chunk(finish="stop"), "data: [DONE]"])
    assert text(events) == ANSWER
    assert events[-1]["type"] == "sources"
    assert events[-1]["sources"][0]["filename"] == "order.pdf" and events[-1]["sources"][0]["matched"]
    assert "incomplete" not in kinds(events) and "notice" not in kinds(events)


@pytest.mark.parametrize("ending", [
    [chunk(finish="length"), "data: [DONE]"],
    [chunk(finish="content_filter"), "data: [DONE]"],
    ["data: " + json.dumps({"error": {"code": 502, "message": "sk-TOP-SECRET"}})],
    ["data: {broken"],
    ['data: {"choices": "text"}'],
    ['data: {"choices": [{"delta": {"content": 5}}]}'],
    [],
])
def test_early_stop_is_marked_and_models_are_never_mixed(ask, ending):
    events, sent = ask("Was bail granted?", [chunk("Bail was")] + ending)
    assert text(events) == "Bail was"
    assert "incomplete" in kinds(events)
    assert len(sent) == 1, "a second model must not continue the first one's answer"


def test_fallback_is_used_only_when_there_was_no_text(ask):
    events, sent = ask("Was bail granted?", 429, [chunk("Yes"), chunk(finish="stop")])
    assert [s["model"] for s in sent] == ["test/primary", "test/fallback"]
    assert text(events) == "Yes" and "incomplete" not in kinds(events)


@pytest.mark.parametrize("reply", [401, 404, 500, httpx.ConnectError("x"), httpx.ReadTimeout("x"), ["data: [DONE]"]])
def test_total_failure_is_an_error_not_an_answer(ask, reply):
    events, _ = ask("Was bail granted?", reply, reply)
    assert kinds(events) == ["error"]


def test_no_match_gives_a_notice_first(ask):
    events, _ = ask("photosynthesis", [chunk("Not found in case memory."), chunk(finish="stop")])
    assert events[0]["type"] == "notice"
    assert not events[-1]["sources"][0]["matched"]


def test_missing_key_is_an_error(ask, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    events, sent = ask("Was bail granted?")
    assert kinds(events) == ["error"] and not sent


def test_open_document_request_needs_no_ai(ask):
    events, sent = ask("show original file")
    assert not sent and events[-1]["type"] == "sources"


def test_other_case_text_is_never_sent(ask):
    other = db.create_case("Other")
    doc = db.create_document(case_id=other, original_filename="secret.pdf", stored_file_path="x", mime_type="pdf")
    db.create_text_chunk(other, doc, "Zeeshan was granted bail in another matter.", 0)
    for question in ("Who was granted bail?", "Zeeshan"):
        events, sent = ask(question, [chunk("x"), chunk(finish="stop")])
        assert "another matter" not in json.dumps(sent)
        assert "secret.pdf" not in json.dumps(events)
