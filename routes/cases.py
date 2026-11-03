"""
Case CRUD routes — create, list, update, soft-delete, restore, permanent delete.
"""
import json
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

import database as db
from models import CaseCreate, CaseUpdate
from routes.helpers import audit, case_row, resolve_case, soft_delete, run_permanent_delete

router = APIRouter(tags=["cases"])


@router.get("/cases")
def list_cases():
    return db.list_cases()


@router.post("/case/create")
def case_create(request: Request, body: CaseCreate):
    today = date.today().isoformat()
    cid = db.create_case(case_name=body.case_name, notes=body.notes, opened_on=today)
    audit(request, "case_created", case_id=cid, details=json.dumps({"case_name": body.case_name}))
    return {"case_id": cid, "case_name": body.case_name}


@router.post("/case/update/{case_id}")
def case_update(request: Request, case_id: int, body: CaseUpdate):
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    db.update_case_status(case_id, body.status, body.date)
    audit(request, "case_status_changed", case_id=case_id, details=json.dumps({"status": body.status, "date": body.date}))
    return {"ok": True}


@router.get("/cases/trash")
def list_trash():
    """Soft-deleted cases (Trash)."""
    return db.list_trash_cases()


@router.get("/case/{case_id}")
def case_detail(case_id: int, allow_trash: bool = Query(False)):
    case = resolve_case(case_id, allow_trash)
    docs = db.list_documents(case_id)
    timeline = db.get_timeline(case_id)
    return {**case, "documents": docs, "timeline": timeline}


@router.delete("/cases/{case_id}")
def delete_case_to_trash(
    case_id: int,
    request: Request,
    deleted_by: str | None = Query(None, description="Optional actor label"),
):
    """Move case to Trash (soft delete — recoverable)."""
    soft_delete(case_id, request, deleted_by)
    return {"ok": True, "message": "Case moved to Trash."}


@router.post("/cases/{case_id}/restore")
def restore_deleted_case(case_id: int, request: Request):
    row = case_row(case_id)
    if not db.row_is_deleted(row):
        raise HTTPException(409, "Case is not in Trash.")
    ok = db.restore_case(case_id)
    if not ok:
        raise HTTPException(404, "Case not found")
    audit(request, "case_restored", case_id=case_id)
    return {"ok": True, "message": "Case restored successfully."}


@router.delete("/cases/{case_id}/permanent")
def delete_case_permanent(case_id: int, request: Request):
    """Irreversible delete (from Trash or dev tools)."""
    run_permanent_delete(case_id, request=request, audit_action="case_deleted_permanent")
    return {"ok": True, "message": "Case permanently deleted."}
