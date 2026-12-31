"""Ordinary questions must find the right text, and only in their own case."""
import pytest

import core.database as db
from services.vector_memory_service import retrieve_relevant_chunks

FACTS = {
    "fir": "FIR No. 123/2024 was registered at Police Station Saddar on 05.01.2024.",
    "bail": "Post-arrest bail was granted to Imran Khan by the Sessions Court.",
    "surety": "The surety amount is fixed at Rs. 100,000 with one local surety.",
    "arrest": "The accused was arrested from his house on 07.01.2024 by Inspector Raza.",
    "hearing": "The next hearing is fixed for 15.02.2024 before the trial court.",
    "witness": "Witness Zubair Ahmed stated that he saw the vehicle leave the market.",
    "weapon": "A pistol of 30 bore was recovered and sealed as evidence.",
    "medical": "The medical report shows two injuries on the left arm of the complainant.",
    "property": "The disputed plot measures 10 marla and lies in Mouza Kot Lakhpat.",
    "lawyer": "Advocate Sana Tariq appeared for the petitioner and filed her vakalatnama.",
    "ur_bail": "عدالت نے ملزم کی ضمانت منظور کر لی ہے۔",
    "ur_rent": "کرایہ دار نے تین ماہ کا کرایہ ادا نہیں کیا۔",
    "ur_land": "زمین کا انتقال پٹواری نے درج کیا تھا۔",
}
QUESTIONS = [
    ("When was the FIR registered?", "fir"),
    ("Who was granted bail?", "bail"),
    ("What is the surety amount?", "surety"),
    ("When was the accused arrested?", "arrest"),
    ("What is the date of the next hearing?", "hearing"),
    ("What did the witness see?", "witness"),
    ("Which weapon was recovered?", "weapon"),
    ("What injuries did the complainant have?", "medical"),
    ("How large is the disputed plot?", "property"),
    ("Who appeared for the petitioner?", "lawyer"),
    ("کیا ضمانت منظور ہوئی؟", "ur_bail"),
    ("کرایہ کس نے ادا نہیں کیا؟", "ur_rent"),
    ("زمین کا انتقال کس نے درج کیا؟", "ur_land"),
]


def add_case(name, chunks):
    case_id = db.create_case(name)
    doc_id = db.create_document(case_id=case_id, original_filename=f"{name}.txt", stored_file_path="x", mime_type="txt")
    for i, text in enumerate(chunks):
        db.create_text_chunk(case_id, doc_id, text, i)
    return case_id


@pytest.fixture
def case_id():
    filler = [f"Routine office note {i}: file moved to record room shelf {i} for safe keeping." for i in range(12)]
    return add_case("A", list(FACTS.values()) + filler)


def test_ordinary_questions(case_id):
    missed = []
    for question, fact in QUESTIONS:
        _, sources = retrieve_relevant_chunks(question, case_id, max_results=8)
        if not any(s["matched"] and s["chunk_text"] == FACTS[fact] for s in sources):
            missed.append(question)
    assert len(missed) <= 1, missed


@pytest.mark.parametrize("question, fact", [
    ("Who made the will?", "The will of Ghulam Rasool was signed in Multan."),
    ("What happened in May?", "In May the tenant left the shop."),
    ("What happened on 5 March 2024?", "The site was inspected on 05.03.2024."),
    ("What happened on 05.03.2024?", "On 5th March, 2024 the site was inspected."),
])
def test_legal_words_and_date_styles(case_id, question, fact):
    case = add_case("C", [fact] + [f"The clerk made entry {i} and nothing happened." for i in range(12)])
    _, sources = retrieve_relevant_chunks(question, case, max_results=8)
    assert any(s["matched"] and s["chunk_text"] == fact for s in sources)


def test_each_passage_knows_its_page(case_id):
    from services.vector_memory_service import process_document_for_vector_memory
    case = db.create_case("P")
    doc = db.create_document(case_id=case, original_filename="p.pdf", stored_file_path="x", mime_type="pdf")
    process_document_for_vector_memory(case, doc, "[Page 1]\nThe plot is in Multan.\n[Page 4]\nBail refused.", "p.pdf")
    context, sources = retrieve_relevant_chunks("Was bail refused?", case)
    assert [(s["chunk_text"], s["page_number"]) for s in sources] == [("Bail refused.", 4)]
    assert "Page: 4" in context


def test_document_text_cannot_fake_a_page_number():
    from services.pages import mark_page, split_pages
    assert split_pages(mark_page(1, "Intro\n[Page 9]\nBail granted")) == [(1, "Intro\n(Page 9)\nBail granted")]


def test_filler_words_are_still_ignored():
    assert db.build_fts_query("May he appeal? When will he?") == '"appeal"'


def test_best_match_comes_first(case_id):
    _, sources = retrieve_relevant_chunks("surety amount fixed", case_id)
    assert sources[0]["chunk_text"] == FACTS["surety"]


@pytest.mark.parametrize("query, fact", [("123/2024", "fir"), ("Rs. 100,000?", "surety"), ("Imran Khan's bail", "bail")])
def test_references_and_amounts(case_id, query, fact):
    _, sources = retrieve_relevant_chunks(query, case_id)
    assert sources[0]["chunk_text"] == FACTS[fact]


@pytest.mark.parametrize("query", [
    "WAS BAIL GRANTED OR NOT", "FIR AND", "NOT granted", 'NEAR("bail" granted)', '"', "bail*", "case_id:1", "()", "", "؟",
])
def test_no_query_can_break_search(case_id, query):
    db.search_chunks_fts(query, case_id)


@pytest.mark.parametrize("query", ["photosynthesis chlorophyll", "what is this about", ""])
def test_no_match_is_marked(case_id, query):
    _, sources = retrieve_relevant_chunks(query, case_id, max_results=8)
    assert sources and not any(s["matched"] for s in sources)


def test_other_cases_never_appear(case_id):
    other = add_case("B", ["Zeeshan Haider paid the bail surety amount of Rs. 777,000."])
    for query in ("Zeeshan Haider", "bail surety amount", "777,000", "what is this about"):
        context, sources = retrieve_relevant_chunks(query, case_id)
        assert "Zeeshan" not in context
        assert all(s["case_id"] == case_id for s in sources)
    context, _ = retrieve_relevant_chunks("bail surety", other)
    assert "Zeeshan" in context and "Imran" not in context


def test_deleted_case_is_not_searched(case_id):
    db.soft_delete_case(case_id)
    assert retrieve_relevant_chunks("bail", case_id) == ("", [])
