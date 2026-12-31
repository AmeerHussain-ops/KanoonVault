"""
KanoonVault – FastAPI Backend
The brain connecting OCR, Case Memory, Timeline and LLM chat.
"""
import asyncio
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers

import database as db
from services.ocr_service import get_ocr_engine
from routes.helpers import FRONTEND_DIR, max_upload_bytes, too_large_message, trash_auto_purge_loop

from routes.setup import router as setup_router
from routes.cases import router as cases_router
from routes.documents import router as documents_router
from routes.timeline import router as timeline_router
from routes.chat import router as chat_router

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="KanoonVault", version="1.0.0")

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc):
    """Say what is wrong without repeating the value, which may be an API key."""
    return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]}, 422)


def _host_of(netloc: str) -> str | None:
    if "@" in netloc:
        return None
    try:
        return urlsplit(f"//{netloc}").hostname
    except ValueError:
        return None


def refusal_reason(method: str, headers) -> str | None:
    """
    The app has no login, so only its own pages on this PC may call it.
    Returns why a request is refused, or None if it is allowed.
    """
    # A web address that secretly points at this PC still shows its own name here.
    host = headers.get("host", "")
    if _host_of(host) not in LOCAL_HOSTS:
        return "This app can only be opened on this PC, at http://localhost."

    # Browsers send Origin when a page makes a request. It must be our own page.
    origin = headers.get("origin")
    if origin is not None and origin.lower() != f"http://{host}".lower():
        return "Requests from other websites are not allowed."

    # Images, scripts and frames on other sites send no Origin, but do send this.
    # Following a link to the app is fine.
    if headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
        followed_link = (
            method == "GET"
            and headers.get("sec-fetch-mode") == "navigate"
            and headers.get("sec-fetch-dest") == "document"
        )
        if not followed_link:
            return "Requests from other websites are not allowed."
    return None


class LocalOnlyMiddleware:
    """Checks each request before any route runs. Doesn't buffer streamed replies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})  # the app has none
            return
        if scope["type"] == "http":
            reason = refusal_reason(scope["method"], Headers(scope=scope))
            if reason:
                await JSONResponse({"detail": reason}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


class SizeLimitMiddleware:
    """
    Stops a request that is larger than one upload may be. The declared size is checked
    first. The bytes are counted too, because the declared size can be missing or false.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = max_upload_bytes() + 64 * 1024  # room for the form around the file; the route checks the file itself
        refuse = JSONResponse({"detail": too_large_message()}, status_code=413)
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isascii() and declared.isdigit() and int(declared) > limit:
            await refuse(scope, receive, send)
            return

        received, too_large = 0, False

        async def counted_receive():
            nonlocal received, too_large
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                too_large = True
                return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            if not too_large:
                await send(message)

        try:
            await self.app(scope, counted_receive, guarded_send)
        except Exception:
            if not too_large:
                raise
        if too_large:
            await refuse(scope, receive, send)


app.add_middleware(SizeLimitMiddleware)
app.add_middleware(LocalOnlyMiddleware)  # added last, so it runs first

# ── Register routers ─────────────────────────────────────────────────────────
app.include_router(setup_router)
app.include_router(cases_router)
app.include_router(documents_router)
app.include_router(timeline_router)
app.include_router(chat_router)

# ── Static frontend ──────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


# ── Startup ──────────────────────────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    db.init_db()
    print(f"[KanoonVault] Primary OCR engine: {get_ocr_engine()}")
    asyncio.create_task(trash_auto_purge_loop())