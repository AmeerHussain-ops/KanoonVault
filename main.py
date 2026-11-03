"""
KanoonVault – FastAPI Backend
The brain connecting OCR, Case Memory, Timeline and LLM chat.
"""
import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import database as db
from services.ocr_service import get_ocr_engine
from routes.helpers import FRONTEND_DIR, trash_auto_purge_loop

from routes.setup import router as setup_router
from routes.cases import router as cases_router
from routes.documents import router as documents_router
from routes.timeline import router as timeline_router
from routes.chat import router as chat_router

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="KanoonVault", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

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