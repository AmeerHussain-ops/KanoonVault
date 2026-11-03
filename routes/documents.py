"""
Document routes — upload, open, preview, list, standalone OCR.
"""
import json
import shutil
import mimetypes
from pathlib import Path
from datetime import datetime

from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse

import database as db
from routes.helpers import (
    audit, resolve_case, require_document_in_case,
    UPLOAD_DIR, IMAGE_EXTENSIONS, MAX_TEXT_PREVIEW_BYTES,
)
from services.ocr_service import extract_text, get_file_type
from services.case_service import process_upload

router = APIRouter(tags=["documents"])

ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "bmp", "tiff", "webp", "txt"}


@router.post("/upload")
async def upload_file(request: Request, file: UploadFile = File(...), case_id: int = None):
    """Upload must belong to currently active case workspace."""
    if case_id is None:
        raise HTTPException(400, "Please open or create a case before uploading documents.")

    case = db.get_case(case_id)
    if not case:
        raise HTTPException(404, f"Case {case_id} not found")

    file_type = get_file_type(file.filename)
    if file_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type: .{file_type}")

    # Save file (avoid name collision)
    dest = UPLOAD_DIR / file.filename
    if dest.exists():
        stem = Path(file.filename).stem
        ext = Path(file.filename).suffix
        dest = UPLOAD_DIR / f"{stem}_{int(datetime.now().timestamp())}{ext}"

    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # OCR
    try:
        ocr_text, chunks = extract_text(str(dest), file_type)
    except Exception as e:
        raise HTTPException(500, f"OCR failed: {e}")

    if not ocr_text.strip():
        ocr_text = "[No text could be extracted from this document]"

    # Process upload pipeline
    try:
        result = process_upload(
            ocr_text=ocr_text,
            filename=dest.name,
            filepath=str(dest),
            file_type=file_type,
            case_id=case_id,
        )
    except Exception as e:
        raise HTTPException(500, f"Upload processing failed: {e}")

    audit(
        request, "document_uploaded", case_id=case_id,
        details=json.dumps({"document_id": result.get("document_id"), "filename": result.get("filename")}),
    )
    return JSONResponse(result)


@router.post("/ocr/process")
async def ocr_process(file: UploadFile = File(...)):
    """Extract raw OCR text from a file without creating a case."""
    file_type = get_file_type(file.filename)
    dest = UPLOAD_DIR / f"__ocr_temp_{file.filename}"
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        text, chunks = extract_text(str(dest), file_type)
    finally:
        dest.unlink(missing_ok=True)
    return {"text": text, "chunks": chunks, "chunk_count": len(chunks)}


@router.get("/cases/{case_id}/documents")
def list_case_documents(
    case_id: int,
    allow_trash: bool = Query(False, description="Allow listing for trashed cases"),
):
    """All uploaded files for a case with metadata."""
    resolve_case(case_id, allow_trash)
    rows = db.list_documents_with_meta(case_id)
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
        })
    return {"case_id": case_id, "documents": documents}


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
