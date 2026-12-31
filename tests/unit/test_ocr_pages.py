"""One bad page must not lose the others, and problems must never become document text."""
import fitz
import httpx
import pytest

from services import ocr_service as ocr

LONG = "This is the first page of the order sheet and it has a proper text layer."


REAL_STRAIGHTEN = ocr._straighten


@pytest.fixture(autouse=True)
def no_real_engine(monkeypatch):
    """Finding the page direction would load the real OCR program, which is slow."""
    monkeypatch.setattr(ocr, "_straighten", lambda img: (img, True))


@pytest.fixture
def no_vision(monkeypatch):
    monkeypatch.setattr(ocr, "OCR_VISION_API_KEY", "")
    monkeypatch.setattr(ocr, "OCR_VISION_URL", "")


def make_pdf(path, pages, **save):
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((50, 72), text)
    doc.save(path, **save)
    return path


def test_blank_and_failing_pages_do_not_lose_the_rest(tmp_path, monkeypatch, no_vision):
    def broken(_):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(ocr, "_ocr_local", broken)
    text, warnings = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", [LONG, "", LONG]), "pdf")
    assert text.count("first page") == 2
    assert "[Page 1]" in text and "[Page 3]" in text and "[Page 2]" not in text
    assert any(w.startswith("Page 2") for w in warnings)
    assert "secret" not in text + "".join(warnings)


def test_stamp_text_and_ocr_text_are_both_kept(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading("Bail is refused."))
    text, _ = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", ["CERTIFIED COPY"]), "pdf")
    assert "CERTIFIED COPY" in text and "Bail is refused." in text


def test_short_text_layer_survives_ocr_failure(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(""))
    text, _ = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", ["Bail refused."]), "pdf")
    assert "Bail refused." in text


def test_local_ocr_warns_about_urdu(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading("Some text that was read"))
    _, warnings = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", ["", ""]), "pdf")
    assert sum("Urdu" in w for w in warnings) == 1


def test_no_engine_gives_empty_text_not_a_message(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "PADDLE_AVAILABLE", False)
    monkeypatch.setattr(ocr, "TESSERACT_AVAILABLE", False)
    (tmp_path / "a.png").write_bytes(b"not an image")
    text, warnings = ocr.extract_text_with_warnings(tmp_path / "a.png", "png")
    assert text == "" and warnings


def test_failing_local_engines_are_survived(monkeypatch):
    def broken(_):
        raise RuntimeError("engine crashed")
    monkeypatch.setattr(ocr, "PADDLE_AVAILABLE", True)
    monkeypatch.setattr(ocr, "TESSERACT_AVAILABLE", True)
    monkeypatch.setattr(ocr, "_ocr_paddle", broken)
    monkeypatch.setattr(ocr, "_ocr_tesseract", lambda b: "fallback text")
    assert ocr._ocr_local(b"x").text == "fallback text"


def test_a_page_is_not_called_blank_when_no_ocr_program_works(tmp_path, monkeypatch, no_vision):
    def broken(_):
        raise RuntimeError("engine crashed")
    monkeypatch.setattr(ocr, "PADDLE_AVAILABLE", False)
    monkeypatch.setattr(ocr, "TESSERACT_AVAILABLE", True)
    monkeypatch.setattr(ocr, "_ocr_tesseract", broken)
    text, warnings = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", [LONG, ""]), "pdf")
    joined = " ".join(warnings)
    assert "first page" in text
    assert "Page 2: this page was not read" in joined and "did not work on this PC" in joined
    assert "blank" not in joined


def test_a_blank_page_is_still_reported_as_blank(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(""))
    _, warnings = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", [LONG, ""]), "pdf")
    assert warnings == ["Page 2: no text was found. It may be blank or unreadable."]


def test_vision_text_is_used_when_local_ocr_cannot_run(monkeypatch):
    monkeypatch.setattr(ocr, "PADDLE_AVAILABLE", False)
    monkeypatch.setattr(ocr, "TESSERACT_AVAILABLE", False)
    monkeypatch.setattr(ocr, "vision_ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "_ocr_vision_llm", lambda b, e: ("Bail refused.", ""))
    text, warnings, local_only = ocr._read_image(b"x", ".png", "Image")
    assert text == "Bail refused." and not local_only
    assert any("did not work on this PC" in w for w in warnings)


@pytest.mark.parametrize("seen, expected", [
    ("The bail application is refused and the accused shall remain in custody until the trial ends. " * 3, "refused"),
    ("This is the first page of the order sheet and it has a proper text layer", None),
])
def test_a_scan_under_a_text_layer_is_read_too(tmp_path, monkeypatch, no_vision, seen, expected):
    pixels = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 80))
    pixels.clear_with(255)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pixels)
    page.insert_text((50, 72), LONG)
    doc.save(tmp_path / "a.pdf")
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(seen))
    text, _ = ocr.extract_text_with_warnings(tmp_path / "a.pdf", "pdf")
    assert LONG in text and text.count("first page") == 1
    assert expected is None or expected in text


@pytest.mark.parametrize("picture, expected", [
    ("The accused was not granted bail in the sum of Rs. 800,000 today.", ["800,000", "[not]"]),
    ("The accused was refused bail in the sum of Rs. 500,000 today.", ["[refused]"]),
])
def test_attached_text_that_contradicts_the_picture_is_reported(tmp_path, monkeypatch, no_vision, picture, expected):
    pixels = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 80))
    pixels.clear_with(255)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pixels)
    page.insert_text((50, 72), "The accused was granted bail in the sum of Rs. 500,000 today.")
    doc.save(tmp_path / "a.pdf")
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(picture))
    _, warnings = ocr.extract_text_with_warnings(tmp_path / "a.pdf", "pdf")
    differences = " ".join(w for w in warnings if "differs from the picture" in w)
    assert all(e in differences for e in expected)


FAKES = ["[Page 9]", "   [Page 9]", "---[Page 9]", "___ [Page 9] ___", "x\u2028[Page 9]", "x\x0b[Page 9]", "x\x0c[Page 9]", "x\x85[Page 9]"]


@pytest.mark.parametrize("fake", FAKES)
def test_a_document_cannot_fake_its_page_number(tmp_path, monkeypatch, no_vision, fake):
    from services.pages import split_pages
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(f"Intro\n{fake}\nArrested on 12.03.2024"))
    (tmp_path / "a.txt").write_text(f"Intro\n{fake}\nArrested on 12.03.2024", encoding="utf-8")
    (tmp_path / "a.png").write_bytes(b"x")
    make_pdf(tmp_path / "a.pdf", [""])
    for kind, page in (("txt", None), ("png", None), ("pdf", 1)):
        text, _ = ocr.extract_text_with_warnings(tmp_path / f"a.{kind}", kind)
        assert "Page 9" in text and [n for n, _ in split_pages(text)] == [page]


def test_a_tiff_with_too_many_pages_is_refused(tmp_path, monkeypatch):
    Image = pytest.importorskip("PIL.Image")
    pages = [Image.new("L", (4, 4))] * 3
    pages[0].save(tmp_path / "a.tiff", save_all=True, append_images=pages[1:])
    monkeypatch.setattr(ocr, "_MAX_TIFF_PAGES", 2)
    with pytest.raises(ocr.DocumentReadError, match="has 3 pages"):
        ocr.extract_text_with_warnings(tmp_path / "a.tiff", "tiff")


@pytest.mark.parametrize("kind", ["tiff", "png"])
def test_a_small_file_with_a_huge_picture_is_refused(tmp_path, monkeypatch, kind):
    Image = pytest.importorskip("PIL.Image")
    monkeypatch.setattr(ocr, "_MAX_PIXELS", 5000)
    monkeypatch.setattr(ocr, "_read_image", lambda *a: pytest.fail("the picture was opened"))
    small, huge = Image.new("L", (4, 4)), Image.new("L", (100, 100))
    if kind == "tiff":
        small.save(tmp_path / "a.tiff", save_all=True, append_images=[huge])
    else:
        huge.save(tmp_path / "a.png")
    with pytest.raises(ocr.DocumentReadError, match="too large"):
        ocr.extract_text_with_warnings(tmp_path / f"a.{kind}", kind)


HIDDEN = "The accused was granted bail in the sum of Rs. 500,000 today."


def scan_with_text(path, text=HIDDEN, strips=1, cover=1.0, invisible=False, size=(60, 80)):
    """A page with attached text on top of a picture, which may be cut into strips."""
    pixels = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, *size))
    pixels.clear_with(255)
    doc = fitz.open()
    page = doc.new_page()
    height = page.rect.height * cover / strips
    for i in range(strips):
        page.insert_image(fitz.Rect(0, i * height, page.rect.width, (i + 1) * height), pixmap=pixels, keep_proportion=False)
    page.insert_text((50, 72), text, render_mode=3 if invisible else 0)
    doc.save(path)
    return path


@pytest.mark.parametrize("layout", [
    {}, {"strips": 8}, {"cover": 0.2}, {"cover": 0.05, "invisible": True},
])
@pytest.mark.parametrize("reading", ["nothing", "nonsense", "fails"])
def test_attached_text_is_never_used_without_a_warning(tmp_path, monkeypatch, no_vision, layout, reading):
    def read(_):
        if reading == "fails":
            raise RuntimeError("engine crashed")
        return ocr.LocalReading("613", [], True) if reading == "nonsense" else ocr.LocalReading()
    monkeypatch.setattr(ocr, "_ocr_local", read)
    monkeypatch.setattr(ocr, "_read_either_way_up", lambda b, e: (read(b), b, e))
    text, warnings = ocr.extract_text_with_warnings(scan_with_text(tmp_path / "a.pdf", **layout), "pdf")
    assert HIDDEN in text and any("NOT CHECKED" in w or "both were kept" in w for w in warnings)


def test_a_short_hidden_text_is_shown_beside_the_picture(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading("Bail refused by the court"))
    text, warnings = ocr.extract_text_with_warnings(scan_with_text(tmp_path / "a.pdf", "Bail granted"), "pdf")
    assert "Bail granted" in text and "Bail refused" in text
    assert any("both were kept" in w and "Bail granted" in w for w in warnings)


def test_attached_text_that_matches_the_picture_gives_no_warning(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(HIDDEN))
    text, warnings = ocr.extract_text_with_warnings(scan_with_text(tmp_path / "a.pdf"), "pdf")
    assert text.count(HIDDEN) == 1 and not [w for w in warnings if w != ocr._ENGLISH_ONLY_WARNING]


def test_ordinary_text_pages_are_not_sent_to_ocr(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_read_image", lambda *a: pytest.fail("OCR was used"))
    _, warnings = ocr.extract_text_with_warnings(make_pdf(tmp_path / "a.pdf", [LONG]), "pdf")
    assert warnings == []


def test_a_huge_picture_inside_a_pdf_is_not_opened(tmp_path, monkeypatch, no_vision):
    monkeypatch.setattr(ocr, "_MAX_PIXELS", 5000)
    monkeypatch.setattr(ocr, "_read_image", lambda *a: pytest.fail("the picture was opened"))
    text, warnings = ocr.extract_text_with_warnings(scan_with_text(tmp_path / "a.pdf", size=(100, 100)), "pdf")
    assert HIDDEN in text
    assert any("too large" in w for w in warnings) and any("NOT CHECKED" in w for w in warnings)


def test_large_pictures_are_made_smaller_before_reading():
    import io
    Image = pytest.importorskip("PIL.Image")
    data = io.BytesIO()
    Image.new("L", (5000, 1000), 255).save(data, "PNG")
    small, _, _ = ocr._upright_image(data.getvalue(), ".png")
    assert Image.open(io.BytesIO(small)).size == (4000, 800)


def test_every_tiff_page_is_read(tmp_path, monkeypatch, no_vision):
    Image = pytest.importorskip("PIL.Image")
    pages = [Image.new("L", (40, 40), shade) for shade in (255, 128, 0)]
    pages[0].save(tmp_path / "a.tiff", save_all=True, append_images=pages[1:])
    texts = iter(["first page text", "", "third page text"])
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: ocr.LocalReading(next(texts)))
    monkeypatch.setattr(ocr, "_upright_image", lambda b, e: (b, e, True))
    text, warnings = ocr.extract_text_with_warnings(tmp_path / "a.tiff", "tiff")
    assert text == "[Page 1]\nfirst page text\n[Page 3]\nthird page text"
    assert any(w.startswith("Page 2: no text") for w in warnings)


@pytest.mark.parametrize("corner", [(0, 0), (50, 190)])
def test_sideways_pages_are_turned_the_right_way_up(monkeypatch, corner):
    """The dark mark is in the top right corner of the upright page. The page is turned either way."""
    import io
    Image = pytest.importorskip("PIL.Image")
    img = Image.new("RGB", (60, 200), "white")
    img.paste((0, 0, 0), (*corner, corner[0] + 10, corner[1] + 10))
    data = io.BytesIO()
    img.save(data, "PNG")

    def dark_top_right(i):
        return sum(i.getpixel((i.width - 5, 5))) < 100

    def boxes(i, **_):
        w, h = (100, 10) if i.width > i.height else (10, 100)
        return [[[0, 0], [w, 0], [w, h], [0, h]]] * 6

    monkeypatch.setattr(ocr, "_straighten", REAL_STRAIGHTEN)
    monkeypatch.setattr(ocr, "PADDLE_AVAILABLE", True)
    monkeypatch.setattr(ocr, "_paddle_lines", boxes)
    monkeypatch.setattr(ocr, "_reading_strength", lambda i: 50 if dark_top_right(i) else 1)
    turned, ext, certain = ocr._upright_image(data.getvalue(), ".png")
    result = Image.open(io.BytesIO(turned))
    assert ext == ".jpg" and certain
    assert result.size == (200, 60) and dark_top_right(result)

    monkeypatch.setattr(ocr, "_reading_strength", lambda i: 0)
    assert ocr._upright_image(data.getvalue(), ".png")[2] is False


@pytest.mark.parametrize("readable_upside_down", [True, False])
def test_a_page_that_reads_as_nonsense_is_tried_upside_down(monkeypatch, no_vision, readable_upside_down):
    import io
    Image = pytest.importorskip("PIL.Image")
    data = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(data, "PNG")
    nonsense = ocr.LocalReading("613", [], True)
    second = ocr.LocalReading("Bail is refused.") if readable_upside_down else nonsense
    readings = iter([nonsense, second])
    monkeypatch.setattr(ocr, "_ocr_local", lambda b: next(readings))
    text, warnings, _ = ocr._read_image(data.getvalue(), ".png", "Image")
    assert text == second.text
    assert any("NOT READ" in w for w in warnings) is not readable_upside_down


def test_unreadable_pdfs_are_refused(tmp_path):
    (tmp_path / "fake.pdf").write_text("just text")
    locked = make_pdf(tmp_path / "locked.pdf", [LONG], encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    for path in (tmp_path / "fake.pdf", locked):
        with pytest.raises(ocr.DocumentReadError):
            ocr.extract_text(path, "pdf")


def test_text_files_keep_urdu_and_warn_on_damage(tmp_path):
    (tmp_path / "u16.txt").write_text("ضمانت منظور", encoding="utf-16")
    (tmp_path / "bad.txt").write_bytes(b"paid \xff\xe9 100")
    assert ocr.extract_text_with_warnings(tmp_path / "u16.txt", "txt") == ("ضمانت منظور", [])
    text, warnings = ocr.extract_text_with_warnings(tmp_path / "bad.txt", "txt")
    assert "100" in text and warnings


# ── Vision service replies ──────────────────────────────────────────────────

ROBOFLOW = "https://serverless.roboflow.com/my-space/workflows/ocr?api_key=OLD-SECRET"


def call_vision(monkeypatch, url, reply, status=200):
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(status, json=reply)

    real = httpx.Client
    monkeypatch.setattr(ocr.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(ocr.time, "sleep", lambda s: None)
    monkeypatch.setattr(ocr, "OCR_VISION_API_KEY", "TOP-SECRET")
    monkeypatch.setattr(ocr, "OCR_VISION_URL", url)
    return ocr._ocr_vision_llm(b"img", ".png"), sent


@pytest.mark.parametrize("reply, expected", [
    ({"outputs": [{"ocr": "Bail refused"}]}, "Bail refused"),
    ({"outputs": [{"my_output": "Bail refused"}]}, "Bail refused"),
    ([{"output": {"text": "Bail refused"}}], "Bail refused"),
])
def test_roboflow_text_is_found(monkeypatch, reply, expected):
    assert call_vision(monkeypatch, ROBOFLOW, reply)[0] == (expected, None)


@pytest.mark.parametrize("status, reply", [
    (200, {"error": "quota exceeded for key TOP-SECRET"}),
    (200, {"message": "Workflow not found"}),
    (200, {"outputs": [{"a": "one", "b": "two"}]}),
    (200, {"outputs": []}),
    (500, {"outputs": [{"ocr": "server exploded"}]}),
])
def test_provider_problems_are_never_document_text(monkeypatch, capsys, status, reply):
    (text, problem), _ = call_vision(monkeypatch, ROBOFLOW, reply, status)
    assert text == "" and problem
    assert "SECRET" not in capsys.readouterr().out + problem


def test_key_is_not_in_the_address(monkeypatch):
    _, sent = call_vision(monkeypatch, ROBOFLOW, {"outputs": [{"ocr": "x"}]})
    assert "SECRET" not in str(sent[0].url) and "api_key" not in str(sent[0].url)


def test_cut_short_reading_is_flagged(monkeypatch):
    reply = {"choices": [{"message": {"content": "Order"}, "finish_reason": "length"}]}
    (text, problem), _ = call_vision(monkeypatch, "https://example.test/v1/chat", reply)
    assert text == "Order" and "cut short" in problem
