"""
Chat routes — LLM streaming via Server-Sent Events.

Each event is one line of JSON: data: {"type": ..., ...}
  token       {"text"}      part of the answer
  notice      {"message"}   something the user must know about the answer
  warning     {"message"}   the text used may have been read wrongly; shown above the answer
  incomplete  {"message"}   the answer stopped early
  error       {"message"}   there is no answer
  sources     {"sources": [{"document_id", "filename", "page", "matched", "checked", "warnings"}]}
  done                      always last; if it is missing, the connection was cut
"""
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

import database as db
from models import ChatQuery
from services.llm_service import stream_response

router = APIRouter(tags=["chat"])


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/chat/query")
async def chat_query(body: ChatQuery):
    """Stream an answer based on the case's documents."""
    if body.case_id is not None and db.get_case(body.case_id) is None:
        raise HTTPException(404, "Case not found or in Trash")

    async def event_generator():
        try:
            async for event in stream_response(body.question, body.case_id):
                yield _sse(event)
        except Exception as e:
            print(f"[Chat] {type(e).__name__}")
            yield _sse({"type": "error", "message": "Something went wrong while answering. Please try again."})
        yield _sse({"type": "done"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
