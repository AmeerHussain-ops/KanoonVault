"""
KanoonVault Pydantic Models
"""
import re
from datetime import date as _date

from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional


def _check_date(value: str) -> str:
    """Accept only a real calendar date written as YYYY-MM-DD."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use the format YYYY-MM-DD")
    try:
        _date.fromisoformat(value)
    except ValueError:
        raise ValueError("This is not a real date") from None
    return value


class CaseCreate(BaseModel):
    case_name: str
    notes: str = ""


class CaseUpdate(BaseModel):
    status: Literal["active", "closed", "reopened"]
    date: str    # YYYY-MM-DD

    _valid_date = field_validator("date")(_check_date)


class TimelineEventCreate(BaseModel):
    case_id: int
    event_date: Optional[str] = None   # YYYY-MM-DD or None
    event_desc: str
    source_file: Optional[str] = None

    @field_validator("event_date")
    @classmethod
    def _valid_event_date(cls, value):
        return _check_date(value) if value else None


class ChatQuery(BaseModel):
    question: str
    case_id: Optional[int] = None      # None = global search
    stream: bool = True


class ApiKeyTest(BaseModel):
    # Printable ASCII without spaces, so a key can't add lines to .env or a header.
    api_key: str = Field(min_length=1, max_length=500, pattern=r"^[!-~]+$")


class ApiKeySave(ApiKeyTest):
    key_type: Literal["OPENROUTER", "ROBOFLOW", "OCR_VISION", "TIMELINE"] = "OPENROUTER"


class UploadRequest(BaseModel):
    case_id: int  # REQUIRED - must have active case workspace


class UploadResponse(BaseModel):
    document_id: int
    case_id: int
    case_name: str
    filename: str
    ocr_preview: str
    events_extracted: int
    warnings: list[str] = []  # shown at upload; not saved yet
    # Note: is_new_case removed - files always belong to current case workspace


class CaseResponse(BaseModel):
    id: int
    case_name: str
    case_number: Optional[str]
    court_name: Optional[str]
    status: str
    case_opened_on: Optional[str]
    case_closed_on: Optional[str]
    doc_count: int
    created_at: str


class TimelineEvent(BaseModel):
    id: int
    case_id: int
    event_date: Optional[str]
    event_desc: str
    source_file: Optional[str]
    created_at: str
