"""No critical fact may be dropped without a warning when the OCR engines disagree."""
import pytest

from services import ocr_service as ocr


def read(monkeypatch, local, vision, problem=None):
    monkeypatch.setattr(ocr, "OCR_VISION_API_KEY", "k")
    monkeypatch.setattr(ocr, "OCR_VISION_URL", "https://example.test/ocr")
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(local))
    monkeypatch.setattr(ocr, "_ocr_vision_llm", lambda b, e: (vision, problem))
    return ocr._read_image(b"x", ".png", "Page 1")


@pytest.mark.parametrize("local, vision, facts", [
    ("The bail application is not allowed by this Court", "The bail application is allowed by this Court", ["not"]),
    ("The bail application is allowed by this Court", "The bail application is not allowed by this Court", ["not"]),
    ("Rs. 500,000 was paid to the plaintiff", "Rs. 50,000 was paid to the plaintiff", ["500,000", "50,000"]),
    ("Order dated 12.03.2024 passed by court", "Order dated 12.08.2024 passed by court", ["12.03.2024", "12.08.2024"]),
    ("Muhammad Aslam son of Karim Bakhsh", "Muhammad Aslam son of Rahim Bakhsh", ["Karim", "Rahim"]),
    ("Order passed by the learned court", "Order passed by the learned court\nBail refused", ["Bail refused"]),
    ("Section 1.5, plot 12/3 in the suit", "Section 15, plot 123 in the suit", ["1.5", "12/3", "123"]),
    ("Section 302 PPC (not proved)", "Section 302 PPC (proved)", ["(not"]),
])
def test_both_readings_are_reported(monkeypatch, local, vision, facts):
    text, warnings, _ = read(monkeypatch, local, vision)
    assert text in (local, vision), "one engine's text must be kept whole"
    for fact in facts:
        assert any(fact in w for w in warnings), f"{fact!r} was lost without a warning"


def test_urdu_is_kept_when_only_vision_reads_it(monkeypatch):
    vision = "FIR No. 12/2024\nملزم کو عدالت میں پیش نہیں کیا گیا"
    text, warnings, _ = read(monkeypatch, "FIR No. 12/2024\nLgls jlo wl", vision)
    assert text == vision
    assert any("Lgls" in w for w in warnings)


@pytest.mark.parametrize("local", ["", "Lgls"])
def test_text_from_vision_always_carries_a_warning(monkeypatch, local):
    text, warnings, _ = read(monkeypatch, local, "روکین آرایے 14 فروری 2014")
    assert "2014" in text
    assert any("can misread or invent" in w for w in warnings)


@pytest.mark.parametrize("local, vision", [("paid .5 share", "paid 5 share"), ("loss (500) total", "loss 500 total")])
def test_marks_that_change_a_number_are_differences(monkeypatch, local, vision):
    _, warnings, _ = read(monkeypatch, local, vision)
    assert len(warnings) == 1


def test_unclear_lines_are_reported_not_silently_dropped(monkeypatch):
    lines = [[[None, ("bail is", 0.95)], [None, ("not", 0.38)], [None, ("granted", 0.95)]]]
    reading = ocr._parse_paddle_result(lines)
    assert (reading.text, reading.unclear) == ("bail is\ngranted", ["not"])
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: reading)
    monkeypatch.setattr(ocr, "vision_ocr_available", lambda: False)
    _, warnings, _ = ocr._read_image(b"x", ".png", "Page 1")
    assert any("“not”" in w for w in warnings)


def test_a_page_the_engine_cannot_read_is_flagged_and_its_nonsense_dropped(monkeypatch):
    lines = [[[None, (word, 0.62)] for word in ("Lgls", "jlo", "wl", "Sua", "aij")] + [[None, ("61340", 0.99)]]]
    reading = ocr._parse_paddle_result(lines)
    assert (reading.text, reading.unclear, reading.mostly_unread) == ("61340", [], True)
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: reading)
    monkeypatch.setattr(ocr, "vision_ocr_available", lambda: False)
    monkeypatch.setattr(ocr, "_read_either_way_up", lambda b, e: (reading, b, e))
    _, warnings, _ = ocr._read_image(b"x", ".png", "Page 1")
    assert "NOT READ" in warnings[0]


def test_important_differences_are_first_and_not_cut_off():
    noise = [f"word{chr(97 + i % 26)}{chr(97 + i // 26)}x" for i in range(60)]
    kept = " same ".join(noise + ["granted"] + ["500"] * 30)
    other = " same ".join([w[:-1] + "y" for w in noise] + ["refused"] + ["800"] * 30)
    warnings = ocr._difference_warnings(kept, other, "Page 1")
    assert "[granted]" in warnings[0] and all("[500]" in w for w in warnings[1:31])
    assert len(warnings) == 32 and "60 more differences" in warnings[-1]
    assert ocr._difference_warnings(kept, kept, "Page 1") == []


def test_same_reading_gives_no_warning(monkeypatch):
    text, warnings, _ = read(monkeypatch, "Bail granted.", "bail granted")
    assert (text, warnings) == ("Bail granted.", [])


def test_long_lists_put_critical_facts_first_and_count_the_rest(monkeypatch):
    local = " ".join(f"same alpha{chr(97 + i)}" for i in range(26)) + " same not end"
    vision = " ".join(f"same betas{chr(97 + i)}" for i in range(26)) + " same end"
    _, warnings, _ = read(monkeypatch, local, vision)
    assert "[not]" in warnings[0]
    assert "7 more differences" in warnings[-1]


def test_vision_failure_keeps_local_text_and_warns(monkeypatch):
    text, warnings, _ = read(monkeypatch, "Bail refused by the Court", "", ocr._VISION_FAILED)
    assert text == "Bail refused by the Court"
    assert len(warnings) == 1 and "failed" in warnings[0]


def test_cleaning_keeps_short_lines_and_separates_numbers():
    assert ocr._clean_ocr_text("5\nو\n100---200\n\n*\n_____") == "5\nو\n100 200"


def test_letters_read_inside_a_number_are_not_reported():
    from services.ocr_service import _describe_differences
    assert _describe_differences("Rs. 500,000 paid 2011", "Rs. 500,o00 paid 20l1") == ([], [])
    for kept, other in (("Section 10-I", "Section 10-1"), ("Rs. 500", "Rs. 5000"), ("Rs. 500,000", "Rs. 500,800")):
        assert _describe_differences(kept, other)[0], (kept, other)
