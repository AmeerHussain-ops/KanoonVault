"""
Shared route helpers — audit logging, case resolution, trash management.
"""
import json
import asyncio
import os
from pathlib import Path

from fastapi import HTTPException, Request

import config
import database as db

TRASH_RETENTION_DAYS = int(os.getenv("TRASH_AUTO_PURGE_AFTER_DAYS", "30"))
PURGE_INTERVAL_SEC = int(os.getenv("TRASH_PURGE_INTERVAL_SEC", "86400"))

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

MAX_TEXT_PREVIEW_BYTES = 512 * 1024


def max_upload_bytes() -> int:
    return config.MAX_UPLOAD_MB * 1024 * 1024


def too_large_message() -> str:
    return (f"This file is too large. The limit is {config.MAX_UPLOAD_MB} MB. "
            "Split it, or change MAX_UPLOAD_MB in the .env file and restart the app.")
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "bmp", "tiff", "webp"}


# ── Audit helpers ─────────────────────────────────────────────────────────────

def client_ip(request: Request | None) -> str | None:
    if not request or not request.client:
        return None
    return request.client.host


def audit(
    request: Request | None,
    action: str,
    case_id: int | None = None,
    details: str | None = None,
    user_id: str | None = None,
):
    db.log_audit(
        action,
        case_id=case_id,
        user_id=user_id,
        details=details,
        ip_address=client_ip(request),
    )


# ── Case resolution helpers ──────────────────────────────────────────────────

def case_row(case_id: int):
    """Return case row if it exists."""
    row = db.get_case_row(case_id)
    if not row:
        raise HTTPException(404, "Case not found")
    return row


def resolve_case(case_id: int, allow_trash: bool) -> dict:
    """Require active case unless allow_trash."""
    row = case_row(case_id)
    deleted = db.row_is_deleted(row)
    if allow_trash:
        if not deleted:
            raise HTTPException(400, "Trash access applies only to cases in Trash.")
        return row
    if deleted:
        raise HTTPException(404, "Case not found")
    return row


def require_document_in_case(
    document_id: int,
    case_id: int,
    *,
    allow_trash: bool,
) -> dict:
    doc = db.get_document(document_id)
    if not doc or doc["case_id"] != case_id:
        raise HTTPException(404, "Document not found")
    resolve_case(case_id, allow_trash)
    return doc


# ── Trash / purge logic ──────────────────────────────────────────────────────

def purge_case_physical(case_id: int) -> tuple[bool, int, list[str]]:
    """
    Vector + SQLite cascade + unlink files.
    Returns (ok, document_count_removed, skipped_paths).
    """
    if not db.get_case_row(case_id):
        return False, 0, []

    conn = db.get_conn()
    try:
        rc = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE case_id=?", (case_id,)
        ).fetchone()
        n_docs = int(rc[0] if rc else 0)
    finally:
        conn.close()

    from services.vector_memory_service import delete_vector_embeddings_for_case
    delete_vector_embeddings_for_case(case_id)

    paths, ok = db.delete_case_cascade_sql(case_id)
    if not ok:
        return False, n_docs, paths

    # Again, in case a document was being added while the records were removed.
    try:
        delete_vector_embeddings_for_case(case_id)
    except RuntimeError as e:
        print(f"[Delete] Second search index cleanup failed: {type(e.__cause__).__name__}")

    for p in paths:
        try:
            fp = Path(p)
            if fp.is_file():
                fp.unlink()
        except OSError:
            pass

    return True, n_docs, paths


def run_permanent_delete(
    case_id: int,
    *,
    request: Request | None,
    audit_action: str,
    automated: bool = False,
):
    """Permanent delete exposed to HTTP; raises HTTPException."""
    conn = db.get_conn()
    try:
        existed = conn.execute("SELECT id FROM cases WHERE id=?", (case_id,)).fetchone()
    finally:
        conn.close()
    if not existed:
        raise HTTPException(404, "Case not found")

    try:
        ok, n_docs, paths = purge_case_physical(case_id)
    except Exception as e:
        raise HTTPException(503, detail=f"Permanent deletion failed: {e}") from e

    if not ok:
        raise HTTPException(404, "Case not found")

    detail = {"document_count_removed": int(n_docs or 0), "automated": automated}
    audit(request, audit_action, case_id=case_id, details=json.dumps(detail))


def purge_case_scheduled(case_id: int) -> None:
    """Background retention purge."""
    ok, n_docs, _paths = purge_case_physical(case_id)
    if not ok:
        raise RuntimeError(f"purge failed for case_id={case_id}")
    detail = {"document_count_removed": int(n_docs or 0), "automated": True}
    audit(None, "case_deleted_permanent", case_id=case_id, details=json.dumps(detail))


def soft_delete(case_id: int, request: Request | None, deleted_by: str | None):
    """Move case to Trash (recoverable)."""
    row = case_row(case_id)
    if db.row_is_deleted(row):
        raise HTTPException(409, "Case is already in Trash.")
    ok = db.soft_delete_case(case_id, deleted_by=deleted_by)
    if not ok:
        raise HTTPException(404, "Case not found")
    audit(
        request,
        "case_moved_to_trash",
        case_id=case_id,
        details=json.dumps({"deleted_by": deleted_by}),
    )


async def trash_auto_purge_loop():
    """Permanently remove soft-deleted cases past retention."""
    await asyncio.sleep(120)
    while True:
        try:
            stale = db.case_ids_soft_deleted_before(TRASH_RETENTION_DAYS)
            for cid in stale:
                try:
                    purge_case_scheduled(cid)
                except Exception as ex:
                    print(f"[purge] Failed case_id={cid}: {ex}")
        except Exception as ex:
            print(f"[purge] Loop error: {ex}")
        await asyncio.sleep(max(PURGE_INTERVAL_SEC, 3600))
