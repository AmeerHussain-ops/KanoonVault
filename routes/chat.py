"""
Chat routes — LLM streaming via Server-Sent Events.
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

import database as db
from models import ChatQuery
from services.llm_service import stream_response, format_source_references

router = APIRouter(tags=["chat"])


@router.post("/chat/query")
async def chat_query(body: ChatQuery):
    """Stream LLM response grounded in relevant case chunks via SSE."""
    if body.case_id is not None and db.get_case(body.case_id) is None:
        raise HTTPException(404, "Case not found or in Trash")

    source_metadata = None

    async def event_generator():
        nonlocal source_metadata
        try:
            async for token, metadata in stream_response(body.question, body.case_id):
                if metadata and source_metadata is None:
                    source_metadata = metadata
                yield f"data: {token}\n\n"
        except Exception as e:
            yield f"data: [ERROR: {e}]\n\n"

        # Send sources after streaming
        if source_metadata:
            if isinstance(source_metadata, dict) and source_metadata.get("special_command"):
                yield f"data: {source_metadata['file_link']}\n\n"
            else:
                sources_text = format_source_references(source_metadata)
                yield f"data: \nSources:\n{sources_text}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
