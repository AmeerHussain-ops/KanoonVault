"""Saved reading warnings: which ones belong to a page, and how they are given to the AI."""
import re

import database as db

_PAGE = re.compile(r"^Page (\d+):")
_MAX_FOR_AI = 30
_MAX_LENGTH_FOR_AI = 500


def as_int(value) -> int | None:
    """The search index stores numbers as text, and "unknown" for a missing page."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def warnings_for_page(warnings: list[str], page: int | None) -> list[str]:
    """
    Warnings about this page first, then those about the whole document.
    If the page is not known, every warning may matter, so all are returned.
    """
    if page is None:
        return list(warnings)
    pages = [(_PAGE.match(w), w) for w in warnings]
    return [w for m, w in pages if m and int(m[1]) == page] + [w for m, w in pages if not m]


def add_checks(rows: list[dict], page_key: str = "page_number") -> list[dict]:
    """
    Add "checked" and "warnings" to rows that have a document and a page.
    checked is False for a document added before warnings were saved, and None
    for a row that did not come from a document.
    """
    checks = db.get_document_checks({as_int(r.get("document_id")) for r in rows} - {None})
    for row in rows:
        document_id = as_int(row.get("document_id"))
        check = checks.get(document_id)
        from_document = document_id is not None or row.get("source_file")
        row["checked"] = bool(check) if from_document else None
        row["warnings"] = warnings_for_page(check["warnings"], as_int(row.get(page_key))) if check else []
    return rows


def _is_about(warning: str, text: str) -> bool:
    """Whether the words quoted in a warning are in this text."""
    text = " ".join(text.split())
    quoted = re.search(r"kept “(.*?)”, other reading", warning)
    if not quoted:
        return True
    parts = [p.strip() for p in re.split(r"[\[\]]", quoted[1])]
    return any(p and p != "(nothing)" and p in text for p in parts)


def note_for_ai(text: str, checked: bool, warnings: list[str]) -> str:
    """What the AI must know about one passage. Warnings about its own words come first."""
    if not checked:
        return "[READING NOT CHECKED: this text was never compared with the original.]\n"
    if not warnings:
        return ""
    ordered = sorted(warnings, key=lambda w: not _is_about(w, text))
    lines = [w if len(w) <= _MAX_LENGTH_FOR_AI else w[:_MAX_LENGTH_FOR_AI] + "…" for w in ordered[:_MAX_FOR_AI]]
    if len(ordered) > _MAX_FOR_AI:
        lines.append(f"{len(ordered) - _MAX_FOR_AI} more warnings are not listed here.")
    return "[READING WARNINGS for this text:\n- " + "\n- ".join(lines) + "\n]\n"
