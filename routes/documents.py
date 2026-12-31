"""
Document routes — upload, open, preview, list.
"""
import contextlib
import json
import shutil
import mimetypes
import threading
import unicodedata
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse

import database as db
from routes.helpers import (
    audit, resolve_case, require_document_in_case,
    UPLOAD_DIR, IMAGE_EXTENSIONS, MAX_TEXT_PREVIEW_BYTES, max_upload_bytes, too_large_message,
)
from services.ocr_service import (
    DocumentReadError, check_image_limits, extract_text_with_warnings, get_file_type,
    saved_text_warnings, vision_ocr_available,
)
from services.case_service import process_upload

router = APIRouter(tags=["documents"])

# PyMuPDF and the OCR program can't be used by two threads at once, so documents are read in turn.
_reading = threading.Lock()
# Each waiting upload holds a thread that other pages of the app also need, so only a few may wait.
_MAX_UPLOADS = 4
_upload_slots = threading.BoundedSemaphore(_MAX_UPLOADS)

ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "bmp", "tiff", "webp", "txt"}


def display_name(filename: str | None) -> str:
    """The user's filename, for display only. It is never used as a path."""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if unicodedata.category(c) != "Cc").strip()
    if len(name) > 200:
        suffix = Path(name).suffix[:10]
        name = name[: 200 - len(suffix)] + suffix
    return name


@router.get("/upload/limit")
def upload_limit():
    """Lets the page refuse a large file before sending it."""
    return {"max_bytes": max_upload_bytes(), "message": too_large_message()}


@router.post("/upload")
def upload_file(request: Request, file: UploadFile = File(...), case_id: int = None):
    """
    Upload must belong to currently active case workspace.

    Not `async`: FastAPI then runs it in its own thread, so the app keeps working
    while a long document is read.
    """
    with _slot():
        return _add_document(request, file, case_id)


@contextlib.contextmanager
def _slot():
    if not _upload_slots.acquire(blocking=False):
        raise HTTPException(503, f"{_MAX_UPLOADS} documents are still being read. Wait for one to finish, then try again.")
    try:
        yield
    finally:
        _upload_slots.release()


def _read(path: Path, file_type: str) -> tuple[str, list[str]]:
    check_image_limits(path, file_type)  # before waiting
    with contextlib.nullcontext() if file_type == "txt" else _reading:
        return extract_text_with_warnings(path, file_type)


def _add_document(request: Request, file: UploadFile, case_id: int | None) -> JSONResponse:
    if case_id is None:
        raise HTTPException(400, "Please open or create a case before uploading documents.")

    case = db.get_case(case_id)
    if not case:
        raise HTTPException(404, f"Case {case_id} not found")

    if (file.size or 0) > max_upload_bytes():
        raise HTTPException(413, too_large_message())

    original_name = display_name(file.filename)
    file_type = get_file_type(original_name)
    if file_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Unsupported file type. Use PDF, JPG, PNG, BMP, TIFF, WEBP or TXT.")

    # The server picks the stored name, so a filename can't choose where a file goes.
    dest = UPLOAD_DIR / f"{uuid.uuid4().hex}.{file_type}"
    with open(dest, "xb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        ocr_text, warnings = _read(dest, file_type)
    except DocumentReadError as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(422, str(e)) from None
    except Exception as e:
        dest.unlink(missing_ok=True)
        print(f"[Upload] Reading failed: {type(e).__name__}")
        raise HTTPException(500, "This document could not be read. It was not added to the case.") from None

    # Process upload pipeline
    try:
        result = process_upload(
            ocr_text=ocr_text,
            filename=original_name,
            filepath=str(dest),
            file_type=file_type,
            case_id=case_id,
            warnings=warnings,
        )
    except db.CaseGone:
        dest.unlink(missing_ok=True)
        raise HTTPException(409, "The case was deleted while this document was being read, so it was not added.") from None
    except Exception as e:
        print(f"[Upload] Processing failed: {type(e).__name__}")
        # Keep the file only if its record could not be removed.
        if any(d["stored_file_path"] == str(dest) for d in db.list_documents(case_id)):
            raise HTTPException(500, "The document was only partly added to the case. Check the case before uploading it again.") from None
        dest.unlink(missing_ok=True)
        raise HTTPException(500, "Adding this document failed, so it was not added to the case. You can try again.") from None

    audit(
        request, "document_uploaded", case_id=case_id,
        details=json.dumps({"document_id": result.get("document_id"), "filename": result.get("filename")}),
    )
    return JSONResponse(result)


@router.get("/cases/{case_id}/documents")
def list_case_documents(
    case_id: int,
    allow_trash: bool = Query(False, description="Allow listing for trashed cases"),
):
    """All uploaded files for a case with metadata."""
    resolve_case(case_id, allow_trash)
    rows = db.list_documents_with_meta(case_id)
    checks = db.get_document_checks([d["id"] for d in rows])
    documents = []
    for d in rows:
        fname = d["original_filename"]
        ext = Path(fname).suffix.lower().lstrip(".") or (d.get("mime_type") or "")
        documents.append({
            "document_id": d["id"],
            "case_id": d["case_id"],
            "filename": fname,
            "uploaded_at": d["uploaded_at"],
            "file_type": ext or "unknown",
            "file_size": d["file_size"],
            "page_count": d["page_count"],
            "mime_type": d.get("mime_type"),
            "checked": d["id"] in checks,  # False: added before warnings were saved
            "checked_at": checks.get(d["id"], {}).get("checked_at"),
            "warnings": checks.get(d["id"], {}).get("warnings", []),
        })
    # The page asks first if checking would send pages to the vision OCR service.
    return {"case_id": case_id, "documents": documents, "check_sends_pages": vision_ocr_available()}


@router.post("/documents/{document_id}/check")
def check_document(request: Request, document_id: int, case_id: int = Query(...)):
    """
    Read the original again and save the warnings. The saved text, search index and
    timeline are not changed: where the new reading differs, that becomes a warning.
    """
    doc = require_document_in_case(document_id, case_id, allow_trash=False)
    path = Path(doc["stored_file_path"])
    if not path.is_file():
        raise HTTPException(404, "The original file is missing, so this document can't be checked.")
    with _slot():
        try:
            text, warnings = _read(path, get_file_type(path.name))
        except DocumentReadError as e:
            raise HTTPException(422, str(e)) from None
        except Exception as e:
            print(f"[Check] Reading failed: {type(e).__name__}")
            raise HTTPException(500, "This document could not be read, so it was not checked.") from None
        warnings = saved_text_warnings(db.get_ocr_text(document_id), text) + warnings
    if not db.save_document_check(document_id, warnings):
        raise HTTPException(409, "This document was deleted while it was being checked.")
    audit(
        request, "document_checked", case_id=case_id,
        details=json.dumps({"document_id": document_id, "warnings": len(warnings)}),
    )
    return {"document_id": document_id, "checked": True, "warnings": warnings}


@router.get("/documents/{document_id}/open")
def open_document(
    request: Request,
    document_id: int,
    case_id: int = Query(..., description="Case workspace (must own document)"),
    allow_trash: bool = Query(False),
):
    """Serve the original file; isolated by case_id."""
    doc = require_document_in_case(document_id, case_id, allow_trash=allow_trash)
    audit(
        request, "source_file_opened", case_id=case_id,
        details=json.dumps({"document_id": document_id, "filename": doc.get("original_filename")}),
    )
    file_path = Path(doc["stored_file_path"])
    if not file_path.exists():
        raise HTTPException(404, "File not found on disk")

    guessed, _ = mimetypes.guess_type(doc["original_filename"])
    media = guessed
    if not media:
        ext_hint = (doc.get("mime_type") or Path(doc["original_filename"]).suffix).lower().lstrip(".")
        media = mimetypes.types_map.get(f".{ext_hint}") or "application/octet-stream"

    return FileResponse(path=str(file_path), filename=doc["original_filename"], media_type=media)


@router.get("/documents/{document_id}/preview")
def preview_document(
    document_id: int,
    case_id: int = Query(..., description="Case workspace (must own document)"),
    allow_trash: bool = Query(False),
):
    """Preview-friendly response: inline PDF/images, JSON text for .txt, or unsupported marker."""
    doc = require_document_in_case(document_id, case_id, allow_trash=allow_trash)
    file_path = Path(doc["stored_file_path"])
    if not file_path.exists():
        raise HTTPException(404, "File not found on disk")

    ext = file_path.suffix.lower().lstrip(".")
    fname = doc["original_filename"].lower()

    if ext == "pdf" or fname.endswith(".pdf"):
        return FileResponse(
            path=str(file_path), media_type="application/pdf",
            filename=doc["original_filename"], content_disposition_type="inline",
        )

    if ext in IMAGE_EXTENSIONS:
        guessed, _ = mimetypes.guess_type(doc["original_filename"])
        mt = guessed or ("image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}")
        return FileResponse(
            path=str(file_path), media_type=mt,
            filename=doc["original_filename"], content_disposition_type="inline",
        )

    if ext == "txt" or fname.endswith(".txt"):
        raw = file_path.read_bytes()[:MAX_TEXT_PREVIEW_BYTES]
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
        truncated = file_path.stat().st_size > len(raw)
        return JSONResponse({"preview_type": "text", "text": text, "truncated": truncated})

    return JSONResponse(
        status_code=415,
        content={
            "preview_type": "unsupported",
            "message": "Preview not available for this file type. Use Open to download the original.",
            "filename": doc["original_filename"],
        },
    )
