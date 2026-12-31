"""Only real dates are stored, and each gets the label of the closest event."""
import httpx
import pytest

from services import timeline_service as tl


def dates(text):
    return [d for _, d in tl._find_dates_in_text(text)]


@pytest.mark.parametrize("text, expected", [
    ("01.12.2025", "2025-12-01"),
    ("12th March, 2024", "2024-03-12"),
    ("20TH DAY OF MARCH, 2023", "2023-03-20"),
    ("this 12th day of March 2024", "2024-03-12"),
    ("29.02.2024", "2024-02-29"),
    ("Dated 25/03/2024", "2024-03-25"),
    ("12 Mar 2024", "2024-03-12"),
    ("12-March-2024", "2024-03-12"),
    ("12-Mar-24", "2024-03-12"),
    ("12th of March 2024", "2024-03-12"),
    ("March 12th, 2024", "2024-03-12"),
    ("12 . 03 . 2024", "2024-03-12"),
    ("2024/03/12", "2024-03-12"),
    ("۱۲.۰۳.۲۰۲۴", "2024-03-12"),
    ("٢٠٢٤-٠٣-١٢", "2024-03-12"),
    ("۱۲ مارچ ۲۰۲۴", "2024-03-12"),
    ("DOB 12.03.48", "1948-03-12"),
    ("2024-03-12T10:30", "2024-03-12"),
])
def test_real_dates(text, expected):
    assert dates(text) == [expected]


@pytest.mark.parametrize("text, expected", [
    ("Remand from 01.01.2024-05.01.2024", ["2024-01-01", "2024-01-05"]),
    ("Remand 01/01/2024-05/01/2024.", ["2024-01-01", "2024-01-05"]),
    ("Remand 01.01.24-05.01.24", ["2024-01-01", "2024-01-05"]),
    ("Remand 01.01.2024 - 05.01.2024", ["2024-01-01", "2024-01-05"]),
    ("Remand 01.01.2024–05.01.2024", ["2024-01-01", "2024-01-05"]),
    ("Order dt.12.03.2024", ["2024-03-12"]),
    ("Order dated.12.03.2024", ["2024-03-12"]),
    ("Order Dated-12.03.2024", ["2024-03-12"]),
    ("Dated-12 March 2024", ["2024-03-12"]),
    ("signed ....12/03/2024....", ["2024-03-12"]),
    ("Date: ___12.03.2024___", ["2024-03-12"]),
    ("2024-01-01-2024-01-05", ["2024-01-01", "2024-01-05"]),
    ("1 January 2024-5 January 2024", ["2024-01-01", "2024-01-05"]),
    ("01/01/2024/05/01/2024", ["2024-01-01", "2024-01-05"]),
])
def test_ranges_and_dates_joined_to_a_word(text, expected):
    assert dates(text) == expected


@pytest.mark.parametrize("text", [
    "FIR 5/12/03/2024", "W.P.12-3-2024", "C.A.5-6-2023", "No.12-3-2024", "Dated 12.03.202", "31.02.2024", "29.02.2023", "30 February 2024", "45 March 2024",
    "2024-13-45", "Filed 03/25/2024", "W.P. No. 12-3-2024", "Suit No: 5/6/2023", "1.2.3.2024",
])
def test_not_dates(text):
    assert dates(text) == []


@pytest.mark.parametrize("text", [
    "FIR registered on 05.01.2024\nAccused arrested on 07.01.2024\nBail granted on 20.01.2024\nNext hearing 15.02.2024",
    "FIR No. 123/2024 was registered at P.S. Saddar on 05.01.2024. The accused was arrested on 07.01.2024. "
    "Bail was granted on 20.01.2024. The next hearing is fixed for 15.02.2024.",
])
def test_each_date_gets_its_own_label(text):
    events = tl.extract_timeline_events(text, "a.pdf")
    labels = [(e["event_date"], e["event_desc"].split(" — ")[0]) for e in events]
    assert labels == [
        ("2024-01-05", "FIR Registered"), ("2024-01-07", "Arrest"),
        ("2024-01-20", "Bail Decision"), ("2024-02-15", "Court Hearing"),
    ]


@pytest.mark.parametrize("text, expected", [
    ("FIR was registered on 05.01.2024, accused arrested 07.01.2024, hearing on 15.02.2024",
     ["FIR Registered", "Arrest", "Court Hearing"]),
    ("On 05.01.2024 the FIR was registered, on 07.01.2024 he was arrested and on 15.02.2024 there was a hearing",
     ["FIR Registered", "Arrest", "Court Hearing"]),
    ("The accused was arrested on 07.01.2024; bail was granted on 20.01.2024", ["Arrest", "Bail Decision"]),
    # No label is better than a wrong one.
    ("The petitioner was not granted bail on 05.03.2024\nFIR No. 128/2024 was registered on 14.03.2024",
     [None, "FIR Registered"]),
    ("In this petition, on 05.01.2024 FIR was registered and on 07.01.2024 the accused was arrested.",
     ["FIR Registered", "Arrest"]),
    ("The complainant paid on 01.02.2024 and the accused was arrested on 07.02.2024", [None, "Arrest"]),
    ("Judgment reserved on 01.02.2024 was announced on 10.02.2024 and notice issued on 11.02.2024",
     [None, None, "Notice Issued"]),
    ("Date of order 12.03.2024 Date of hearing 13.03.2024", ["Court Order Issued", "Court Hearing"]),
    ("Payment was made on 01.02.2024 before the hearing", [None]),
])
def test_dates_in_one_sentence_keep_their_own_labels(text, expected):
    events = tl._extract_timeline_regex(text, "a.pdf")
    assert [e["event_desc"].split(" — ")[0] if " — " in e["event_desc"] else None for e in events] == expected


def test_a_date_with_no_keyword_of_its_own_gets_no_label():
    events = tl._extract_timeline_regex("He was arrested on 07.01.2024 and released on bail on 20.01.2024", "a.pdf")
    assert events[0]["event_desc"].startswith("Arrest — ")
    assert " — " not in events[1]["event_desc"]


def label_of(event):
    return event["event_desc"].split(" — ")[0] if " — " in event["event_desc"] else None


@pytest.mark.parametrize("text", [
    "The accused was allegedly arrested on 12.03.2024.",
    "He denies that he was arrested on 12.03.2024.", "The accused denied his arrest on 12.03.2024.",
    "Whether the FIR was registered on 12.03.2024 is not clear.",
    "The petition was filed on 12.03.2024, a fact which the respondent disputes.",
    "It is alleged by the complainant in the application that\nthe accused was arrested on 12.03.2024 at Saddar.",
    "The accused was arrested on 12.03.2024 at Saddar according to the\nstatement, which is disputed by the other side.",
])
def test_events_in_dispute_are_marked_check_and_still_shown(text):
    (event,) = tl._extract_timeline_regex(text, "a.pdf")
    assert label_of(event) == "Check" and "12.03.2024" in event["event_desc"]


@pytest.mark.parametrize("text, label", [
    ("Bail was denied on 12.03.2024.", "Bail Decision"), ("The court denied him bail on 12.03.2024.", "Bail Decision"),
    ("The title is disputed. The accused was arrested on 12.03.2024.", "Arrest"),
    ("Theft is alleged.\nThe accused was arrested on 12.03.2024.", "Arrest"),
    ("It is undisputed that the accused was arrested on 12.03.2024.", "Arrest"),
])
def test_other_events_are_not_marked_check(text, label):
    (event,) = tl._extract_timeline_regex(text, "a.pdf")
    assert label_of(event) == label


def test_ai_events_in_dispute_are_marked_check(monkeypatch):
    rows = '[{"event_date":"2024-03-12","event_desc":"Accused arrested"},{"event_date":"2024-03-20","event_desc":"Bail granted"}]'
    real = httpx.Client
    monkeypatch.setattr(tl.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"choices": [{"message": {"content": rows}}]})), **kw))
    text = "The accused denies the arrest of 12.03.2024. Bail was granted on 20.03.2024."
    assert [e["event_desc"] for e in tl._extract_timeline_llm(text, "a.pdf", "key")] == [
        "Check — Accused arrested", "Bail granted"]


@pytest.mark.parametrize("sentence", [
    "The FIR was quashed", "FIR No. 12 was cancelled", "The petition was dismissed", "The petition was withdrawn",
    "The judgment was set aside", "The accused wasn't arrested", "The accused wasn’t arrested",
    "Police failed to arrest him", "He was released from arrest", "Pre-arrest bail was sought",
    "Arrest warrants were issued", "The hearing was cancelled", "The notification was withdrawn",
    "In the FIR it is alleged that the car was stolen", "According to the petition the sale took place",
    "The FIR registered against him was quashed", "The FIR was registered for a theft",
    "The bail granted by the lower court was cancelled", "He denies that he was arrested",
    "He will be arrested", "No FIR was registered", "The petition filed by him says the plot was sold",
    "The case was adjourned to", "Notice issued to appear", "He was arrested in connection with an incident", "Limitation to challenge the judgment announced expires",
    "Summons issued for appearance", "Notice issued for hearing", "The order passed takes effect",
    "It is wrong that the accused was arrested",
    "He was acquitted after being arrested earlier", "The accused was nearly arrested",
    "It was rumoured that he was arrested",
])
def test_a_wrong_label_is_never_given(sentence):
    (event,) = tl._extract_timeline_regex(f"{sentence} on 12.03.2024", "a.pdf")
    assert label_of(event) in (None, "Check")


@pytest.mark.parametrize("sentence", [
    "On 12.03.2024 he learnt that an FIR was registered", "Whether the accused was arrested on 12.03.2024 is disputed",
    "The accused was arrested on 12.03.2024 according to a forged memo",
    "After 12.03.2024 the accused was arrested", "The hearing on 12.03.2024 was cancelled",
    "On 12.03.2024 the FIR registered earlier was quashed", "On 12.03.2024 the accused was not arrested",
])
def test_a_wrong_label_is_never_given_when_the_date_comes_first(sentence):
    (event,) = tl._extract_timeline_regex(sentence, "a.pdf")
    assert label_of(event) in (None, "Check")


@pytest.mark.parametrize("sentence, label", [
    ("FIR No. 12/2024 dated 12.03.2024 was quashed", "FIR Registered"),
    ("The FIR was registered against the accused at P.S. Saddar on 12.03.2024", "FIR Registered"),
    ("Police arrested Saeed Ahmed on 12.03.2024", "Arrest"),
    ("On 12.03.2024 the bail application was refused by the learned Judge", "Bail Decision"),
    ("Judgment was announced on 12.03.2024", "Judgment Issued"),
    ("The petitioner filed a writ petition on 12.03.2024", "Petition Filed"),
    ("The hearing was held on 12.03.2024", "Court Hearing"),
    ("Date of arrest: 12.03.2024", "Arrest"), ("Date of order: 12.03.2024", "Court Order Issued"),
    ("Date of FIR: 12.03.2024", "FIR Registered"), ("Judgment dated 12.03.2024", "Judgment Issued"),
    ("The impugned order dated 12.03.2024 is illegal", "Court Order Issued"),
    ("That the petitioner was arrested on 12.03.2024", "Arrest"),
    ("The case was adjourned on 12.03.2024", "Hearing Adjourned"),
    ("Notification No. 5-A dated 12.03.2024", "Official Notification"),
])
def test_plain_statements_keep_their_label(sentence, label):
    (event,) = tl._extract_timeline_regex(sentence, "a.pdf")
    assert event["event_desc"].startswith(f"{label} — ")


def test_neither_nor_is_not_an_event():
    (event,) = tl._extract_timeline_regex("He was neither arrested nor charged on 07.01.2024", "a.pdf")
    assert not event["event_desc"].startswith("Arrest")


def test_never_arrested_is_not_an_arrest():
    (event,) = tl.extract_timeline_events("The accused was never arrested as of 07.01.2024", "a.pdf")
    assert not event["event_desc"].startswith("Arrest")


def test_ai_events_need_real_dates_and_bad_rows_are_skipped(monkeypatch):
    rows = ('[{"event_date":"2024-03-12","event_desc":"Good"},{"event_date":20240312,"event_desc":"Number"},'
            '{"event_date":"2024-03-12<b>x</b>","event_desc":"Markup"},{"event_date":"2024-99-99","event_desc":"Fake"},'
            '{"event_date":"2024-01-01","event_desc":5},"junk"]')
    reply = {"choices": [{"message": {"content": rows}}]}
    real = httpx.Client
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=reply))
    monkeypatch.setattr(tl.httpx, "Client", lambda **kw: real(transport=transport, **kw))
    events = tl._extract_timeline_llm("Seen on 12.03.2024", "a.pdf", "key")
    assert [(e["event_desc"], e["event_date"]) for e in events] == [
        ("Good", "2024-03-12"), ("Number", None), ("Markup", None), ("Fake", None)]


def test_an_ai_date_must_be_in_the_document(monkeypatch):
    rows = '[{"event_date":"2024-03-12","event_desc":"Real"},{"event_date":"2024-03-21","event_desc":"Made up"}]'
    reply = {"choices": [{"message": {"content": rows}}]}
    real = httpx.Client
    monkeypatch.setattr(tl.httpx, "Client", lambda **kw: real(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=reply)), **kw))
    good, made_up = tl._extract_timeline_llm("[Page 1]\nIntro\n[Page 2]\nSeen on 12.03.2024", "a.pdf", "key")
    assert (good["event_date"], good["page_number"]) == ("2024-03-12", 2)
    assert made_up["event_date"] is None and "2024-03-21" in made_up["event_desc"]


def test_a_long_paragraph_shows_the_words_near_each_date():
    text = "Background words. " * 30 + "The accused was arrested on 07.01.2024 at Saddar. " + "More words. " * 30
    (event,) = tl._extract_timeline_regex(text, "a.pdf")
    assert event["event_desc"].startswith("Arrest — …") and "arrested on 07.01.2024 at Saddar" in event["event_desc"]
    assert len(event["event_desc"]) < 180


def test_events_carry_their_page_number():
    text = "[Page 1]\nFIR registered on 05.01.2024\n[Page 3]\nAccused arrested on 07.01.2024"
    events = tl._extract_timeline_regex(text, "a.pdf")
    assert [(e["event_date"], e["page_number"]) for e in events] == [("2024-01-05", 1), ("2024-01-07", 3)]


def test_openrouter_key_goes_only_to_openrouter(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert tl._timeline_api_key() == "or-key"
    monkeypatch.setattr(tl, "TIMELINE_URL", "https://other.example/v1/chat")
    assert tl._timeline_api_key() == ""
