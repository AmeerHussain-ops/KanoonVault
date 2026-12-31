"""
Timeline routes — list events, add events, auto-sync.
"""
import json

from fastapi import APIRouter, HTTPException, Query, Request

import database as db
from models import TimelineEventCreate
from routes.helpers import audit, resolve_case
from services.case_service import sync_case_timeline
from services.checks import add_checks

router = APIRouter(tags=["timeline"])


@router.get("/timeline/{case_id}")
def get_timeline(case_id: int, allow_trash: bool = Query(False)):
    case = resolve_case(case_id, allow_trash)
    events = db.get_timeline(case_id)
    if not events and db.list_case_documents_with_ocr(case_id):
        try:
            sync_case_timeline(case_id)
            events = db.get_timeline(case_id)
        except Exception as e:
            print(f"[Timeline] Auto-sync failed for case {case_id}: {e}")
    return {"case_id": case_id, "case_name": case["case_name"], "events": add_checks(events)}


@router.post("/timeline/event")
def add_event(request: Request, body: TimelineEventCreate):
    case = db.get_case(body.case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    db.add_timeline_event(
        case_id=body.case_id,
        event_date=body.event_date,
        event_desc=body.event_desc,
        source_file=body.source_file,
    )
    audit(
        request, "timeline_modified", case_id=body.case_id,
        details=json.dumps({"event_date": body.event_date, "preview": (body.event_desc or "")[:200]}),
    )
    return {"ok": True}
