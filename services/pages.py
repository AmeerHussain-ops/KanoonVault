"""Page markers. Text read from a multi-page file has a "[Page 3]" line before each page."""
import re

_MARKER = re.compile(r"^\[Page (\d+)\][ \t]*$", re.MULTILINE)


def mark_page(number: int, text: str) -> str:
    """Add the marker. Clean the text first: cleaning can turn other text into a marker."""
    return f"[Page {number}]\n" + remove_markers(text)


def remove_markers(text: str) -> str:
    """Change lines in the document itself that look like a marker, so they can't fake a page number."""
    return _MARKER.sub(r"(Page \1)", text)


def split_pages(text: str) -> list[tuple[int | None, str]]:
    """Return (page number, text) for each page. The number is None if the file has no pages."""
    markers = list(_MARKER.finditer(text))
    if not markers:
        return [(None, text)]
    pages = [(None, text[:markers[0].start()])]
    for m, following in zip(markers, markers[1:] + [None]):
        pages.append((int(m.group(1)), text[m.end():following.start() if following else len(text)]))
    return [(number, body.strip()) for number, body in pages if body.strip()]
