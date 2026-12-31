

https://github.com/user-attachments/assets/ea5d6b9d-c3c5-4a30-8c0a-1325331e1ab4

# KanoonVault — Legal Memory OS

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)

**KanoonVault** is a self-hosted legal case workspace. Upload PDFs and images, extract text with **PyMuPDF** and **PaddleOCR**, build an automatic **case timeline**, and chat with an AI model that is told to answer from your uploaded documents. It can still be wrong, so check every answer against the original.

> **Not legal advice.** KanoonVault helps you find and organise what is in your documents.
>
> **Some data leaves your PC.** Files and the database are stored on your PC, but the AI features send text or images to outside services. See [What leaves your PC](#what-leaves-your-pc).

## Table of contents

- [What leaves your PC](#what-leaves-your-pc)
- [Features](#features)
- [System requirements](#system-requirements)
- [Installation](#installation--setup)
- [Configuration](#configuration)
- [Architecture](#architecture--how-it-works)
- [API endpoints](#api-endpoints)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Publish on GitHub](#publish-on-github)
- [License](#license)

## What leaves your PC

| Feature | Where it runs | What is sent |
|---|---|---|
| PDF text, PaddleOCR, Tesseract | Your PC | Nothing |
| Search, database, file storage | Your PC | Nothing |
| Chat | OpenRouter | Your question and up to 8 passages from your documents |
| Timeline, if an OpenRouter or timeline key is set and fewer than 3 events are found locally | OpenRouter by default | Up to 8,000 characters of the document |
| Vision OCR, only if you set both `OCR_VISION_API_KEY` and `OCR_VISION_URL` | The address you set | The full image of each scanned page |

- OpenRouter passes the text to the company that runs the chosen model. Free models may have different data rules, so check them before using client documents.
- Files and the database on your PC are **not encrypted** by KanoonVault.
- There is **no login**. The app accepts connections only from this PC, but anyone who can use this PC can open it.
- To keep all document text on your PC, don't set any API key. Chat won't work without one.

## Features

✨ **OCR & Document Processing**
- Supports PDF, images (JPG/PNG/BMP/TIFF/WebP), and plain text files

📄 **PDF processing (PyMuPDF)** — required for all PDF uploads
- **Text-layer PDFs**: PyMuPDF (`fitz`) extracts embedded text directly (fast, no OCR)
- **Scanned PDFs**: PyMuPDF renders each page to an image, then OCR runs on that page. Scans that already have attached text are read too
- Sideways, upside-down and slightly tilted pages are straightened before reading. See [measured accuracy](docs/OCR_ACCURACY.md)
- Installed automatically via `requirements.txt` (`PyMuPDF==1.24.14`)

🔍 **OCR** (images and scanned PDF pages):
  1. **PaddleOCR** on your PC (Python 3.10.x). It reads printed English only, and downloads its models from the internet on first use. A page of Urdu or handwriting is not read, and you are warned
  2. **Tesseract** on your PC, if PaddleOCR finds little text
  3. **Vision OCR** (optional, sends the page image out). It is the only engine here that can read Urdu, but it can misread or invent words and dates, so check every page against the original
  4. If two engines read a page, the full text of one is kept and every difference is shown as a warning. Warnings are saved with the document and shown in Documents, on timeline events and with chat answers that use that page
  5. If a scan has hidden text attached that differs from the picture, the hidden text is the one used by search, chat and the timeline when it is a full copy of the page. If it is much shorter than the picture's text, both are used. You get a warning either way, and chat is told that neither version is certain
  6. Documents added before warnings were saved show "Never checked". **Check now** reads the original again and saves the warnings. It doesn't change the saved text or timeline

- Intelligent text chunking by legal sections (FIR, Court Orders, Affidavits, etc.)

🤖 **AI-Powered Chat & Resilient Model Fallback**
- Case-specific chat based on passages from your documents
- Primary model: **OpenRouter** `nvidia/nemotron-3-ultra-550b-a55b:free`
- **Fallback**: tries `google/gemma-4-26b-a4b-it:free` if the first model gives no answer. One answer never mixes two models
- Tells you when an answer is incomplete, or when nothing in the case matched your question
- Keyword search (SQLite FTS5). Search by meaning needs an extra package and is off by default
- Per-case isolated chat histories
- Links to the documents given to the AI, with page numbers for PDFs and multi-page TIFFs

📅 **Case Timeline**
- Built automatically on **document upload** and when you **open the Timeline panel** (auto-sync if OCR exists but events are missing)
- **Regex extraction** first — supports `DD.MM.YYYY`, `DD/MM/YYYY`, month names, ordinals (e.g. “20th day of March, 2023”), and noisy OCR
- An **AI model** (`TIMELINE_MODEL`) is asked when fewer than 3 events are found locally. The default model name isn't listed on OpenRouter, so set your own
- Events linked to source filename; undated events show as “Date unknown”
- Keywords: FIR, hearings, petitions, circuit bench, notifications, court orders, and more

💾 **Storage Location Manager & Case Control**
- Customizable storage directory (defaults to `%APPDATA%\KanoonVault` or custom folder)
- Create and organize multiple legal cases
- Case status tracking (active, closed, reopened)
- Soft delete + trash recovery with configurable retention
- Audit logging for all actions

🔒 **Privacy & Data Security**
- API keys are kept in the Windows Credential Manager. If it isn't available, they are saved as plain text in `.env`
- Database stored on your PC, without encryption
- Document file storage in local `uploads/` directory

📦 **Standalone Packaging**
- Single `.exe` standalone application via PyInstaller (`dist/KanoonVault/KanoonVault.exe`)
- Windows Installer build script via Inno Setup (`packaging/windows/build_windows_package.bat`)

## System Requirements

### Minimum
- **Windows 10+, Linux, or macOS**
- **2GB RAM** (more recommended for embeddings)
- **500MB disk space** (grows with uploads)
- No local Python required when using the standalone `.exe` package!

## Installation & Setup

### Quick Start (Standalone Executable)

1. Download or locate `KanoonVault.exe` from `dist/KanoonVault/`
2. Run `KanoonVault.exe`
3. Configure API keys on first run via the web setup interface (`/static/setup.html`)

### Developer Setup

1. **Clone or download the project**
   ```bash
   cd KanoonVault
   ```

2. **Ensure Python 3.10+ is installed**
   - Check: `python --version`
   - Download from [python.org](https://www.python.org/downloads/)

3. **Configure API keys** (copy `.env.example` → `.env`)
   ```bash
   copy .env.example .env
   ```
   Set your OpenRouter key for chat and the timeline. Vision OCR is optional. See [Configuration](#configuration).

4. **Run the startup script**
   ```bash
   .\start.bat
   ```
   This will:
   - Install dependencies (first run only)
   - Start the FastAPI server at `http://localhost:8000`

5. **Open the app**
   - Browser: [http://localhost:8000](http://localhost:8000)
   - Upload a legal document to get started

## Configuration

All secrets and model names live in Windows DPAPI / keyring or local **`.env`** file.

### Environment variables

| Variable | Purpose | Default / Endpoint |
|----------|---------|--------------------|
| `OPENROUTER_API_KEY` | Case chat (Q&A) | — |
| `OPENROUTER_MODEL` | Primary chat model | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `OPENROUTER_FALLBACK_MODEL` | Automatic fallback model | `google/gemma-4-26b-a4b-it:free` |
| `OCR_VISION_API_KEY` | Vision OCR key (optional) | — |
| `OCR_VISION_URL` | Vision OCR address (optional) | None: vision OCR is off |
| `OCR_VISION_MODEL` | Vision OCR model, if the address isn't Roboflow | `GLM-OCR` |
| `TIMELINE_API_KEY` | Timeline date/event extraction | The OpenRouter key, if the timeline also uses OpenRouter |
| `TIMELINE_MODEL` | Timeline model | `GLM-OCR` |
| `MAX_CONTEXT_CHARS` | Max OCR text sent to chat LLM | `6000` |
| `PORT` | Server port | `8000` |

Example `.env`:

```env
# Chat — OpenRouter with automatic fallback
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
OPENROUTER_FALLBACK_MODEL=google/gemma-4-26b-a4b-it:free

# Vision OCR (optional). Sends full page images to this address
OCR_VISION_API_KEY=
OCR_VISION_URL=https://serverless.roboflow.com/YOUR-WORKSPACE/workflows/YOUR-WORKFLOW

# Timeline extraction
TIMELINE_API_KEY=sk-or-v1-...
TIMELINE_MODEL=GLM-OCR
```

Each key is used only for its own service. The OpenRouter key is never sent to the vision OCR service.

**Free API keys:** https://openrouter.ai — models above are free-tier eligible.

### Test OCR locally

```bash
py -3.10 scripts\test_dual_ocr.py path\to\scan.png
```

On server startup, logs show the active OCR engines, e.g. `Primary OCR engine: pymupdf+paddleocr`. `vision` is added when vision OCR is on.

## Architecture & How It Works

### Document Processing Pipeline
```
Upload → Read text or OCR → Text Chunks → FTS5 Index → Storage
```

1. **OCR Service** extracts text:
   - **All PDFs** opened with **PyMuPDF** (`import fitz`)
   - PDF with selectable text → `page.get_text()` (no OCR)
   - PDF with scanned/empty pages → PyMuPDF `get_pixmap()` → OCR
   - Standalone images → same OCR (no PyMuPDF)
2. **Text Chunking** splits content by legal sections
3. **Embedding Creation** runs only if `sentence-transformers` is installed
4. **Dual Indexing**:
   - **FTS5** (full-text search) for keyword queries
   - **ChromaDB** (vector search) for semantic similarity

### Chat/Query Flow
```
User Question → Retrieve Chunks (FTS + Vector) → LLM Prompt → Stream Response
```

1. Drops common words and finds passages with any of the rest, best match first
2. If nothing matches, uses the case's newest text and tells you so
3. Sends the passages and the question to OpenRouter
4. Streams the answer as JSON events (listed in `routes/chat.py`)
5. Lists the documents that were given to the AI

### Timeline Pipeline
```
Upload OCR text → extract_timeline_events() → timeline_events table
Open Timeline panel → GET /timeline/{case_id} → auto-sync if empty but OCR exists
```

1. **On upload** — `process_upload()` runs timeline extraction and stores events per document
2. **On open** — if a case has stored OCR but no timeline rows, the server rebuilds from all documents automatically (no manual action)
3. **Extraction order** — regex dates + legal keywords → optional AI model → heuristic keyword fallback → minimum one “document processed” event if text is substantial

### Case Isolation
- Each case has its own document collection
- Chat history stored per-case (restored when case is reopened)
- Query results filtered to active cases only
- Trash cases excluded from default queries

## Recommended Open Source Repos
These repositories are strong references for KanoonVault’s legal memory, retrieval, OCR, and memory OS architecture.

### Semantic RAG / Retrieval
- LlamaIndex — https://github.com/run-llama/llama_index
  - Core inspiration for chunk indexing, hierarchical retrieval, and metadata-aware search.
  - Your system is a simplified LlamaIndex + SQL control layer.
- LangChain — https://github.com/langchain-ai/langchain
  - Multi-step retrieval orchestration and tool-calling patterns.
  - Used as a design reference only, not a runtime dependency.
- RAG — https://github.com/ThomasJay/RAG
  - Minimal RAG pipeline reference.
  - Validates chunk injection and retrieval correctness.
- Ragent — https://github.com/nageoffer/ragent
  - Query decomposition and retrieval ranking inspiration.
  - Improves hybrid ranking logic design.

### Memory OS / Persistent Memory
- MemoryOS — https://github.com/BAI-LAB/MemoryOS
  - Persistent multi-layer memory design.
  - Inspires case isolation, timeline storage, and structured memory retrieval.
- EverOS — https://github.com/EverMind-AI/EverOS
  - Full AI OS architecture reference.
  - Useful for future tool + memory + agent integration.
- AgentOS — https://github.com/SpharxTeam/AgentOS
  - Multi-agent workflows for OCR, timeline, and retrieval agents.
- Memvid — https://github.com/memvid/memvid
  - Experimental long-term memory compression.
  - Useful for archiving old legal cases and reducing storage footprint.

### OCR & PDF Stack
- **PyMuPDF** — https://github.com/pymupdf/PyMuPDF
  - Required for every PDF: text extraction and page rendering for scanned pages.
  - Python package: `PyMuPDF` (import as `fitz`).
- PaddleOCR — https://github.com/PaddlePaddle/PaddleOCR
  - Primary local OCR engine (Python 3.10.x). Used after PyMuPDF renders scanned PDF pages, and for images.
- Paddle2ONNX — https://github.com/PaddlePaddle/Paddle2ONNX
  - Converts OCR models for production speed and faster inference.
- PaddleOCR-json — https://github.com/hiroi-sora/PaddleOCR-json
  - Converts raw OCR output to structured JSON.
  - Improves timeline extraction and case metadata detection.

## Design References
For a broader architectural view, see [`docs/DESIGN_REFERENCES.md`](docs/DESIGN_REFERENCES.md).

## API Endpoints

### Cases
- `GET /cases` — List all active cases
- `POST /case/create` — Create a new case
- `GET /case/{case_id}` — Get case details
- `POST /case/update/{case_id}` — Update case status
- `POST /case/delete/{case_id}` — Soft delete a case

### Documents
- `POST /upload?case_id={id}` — Upload document to case
- `GET /documents/{doc_id}/preview` — Preview document text
- `GET /documents/{doc_id}/open` — Download/view full document
- `POST /documents/{doc_id}/check?case_id={id}` — Read the original again and save its warnings

### Chat & Search
- `POST /chat/query` — Stream LLM response (Server-Sent Events)

### Timeline
- `GET /timeline/{case_id}` — List timeline events (auto-builds from stored OCR if the timeline is empty)
- `POST /timeline/event` — Manually add a timeline event

## Troubleshooting

### "Python 3.10.x is required"
- **Issue**: Running Python 3.11+ (no PaddleOCR)
- **Solution**: 
  - Install Python 3.10.20 alongside, OR
  - Install Tesseract OCR (fallback for images)

### PDF upload fails or no text from PDF
- **Issue**: PDFs not processed
- **Solutions**:
  1. Ensure PyMuPDF is installed: `py -3.10 -m pip install PyMuPDF==1.24.14`
  2. Re-run `start.bat` or `pip install -r requirements.txt`
  3. For scanned PDFs, also need PaddleOCR (Python 3.10) and optionally vision OCR

### "Image OCR not available"
- **Issue**: Images not being OCR'd
- **Solutions**:
  1. Use Python 3.10: `py -3.10 -m pip install paddlepaddle==2.6.2 paddleocr==2.9.1`
  2. Install Tesseract: [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)
  3. Ensure `pytesseract` is installed: `pip install pytesseract`

### Vision OCR not running
- **Solution**: Set both `OCR_VISION_API_KEY` and `OCR_VISION_URL` in `.env`, then restart. This sends the full image of each scanned page to that address.
- **Check**: the startup log should include `vision`. Test with `py -3.10 scripts\test_dual_ocr.py your-image.png`
- **Note**: if the service fails, the text read on your PC is kept and you see a warning

### The app doesn't open from another device
- This is on purpose. There is no login, so the app accepts connections only from this PC.

### Chat uses wrong model
- **Issue**: Chat should use Nemotron, not Gemma
- **Solution**: Keep `OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free` for chat.

### Timeline empty after upload
- **Issue**: Documents uploaded but Timeline panel shows “No timeline events yet”
- **Causes**:
  - Server was not restarted after a timeline code update (old uploads may have 0 events stored)
  - OpenRouter **429 rate limit** on timeline LLM (regex/heuristics still run without the API)
- **Solutions**:
  1. Restart the server (`start.bat` or `py -3.10 -m uvicorn main:app`)
  2. Open the case → click **Timeline** — auto-sync runs if OCR text exists
  3. Check the upload message for `Timeline events found: N` (should be > 0 for dated documents)
  4. Check server logs for `[Timeline] Total N events for ...`
  5. Set `TIMELINE_API_KEY` in `.env` for LLM-assisted extraction (same key as OpenRouter is fine)

### Vector Search Not Working
- **Issue**: Embeddings disabled or models not loaded
- **Why**: sentence-transformers requires significant installation
- **Current State**: Optional — system falls back to FTS5 if unavailable
- **To Enable**: `pip install sentence-transformers`

### Restore a database backup
Before an upgrade that changes the database, the app saves a dated copy in the `backups` folder, next to `kanoonvault.db`. If the copy can't be made, the app doesn't start and the database isn't changed.

To go back to a copy:
1. Close KanoonVault.
2. Move `kanoonvault.db`, `kanoonvault.db-wal` and `kanoonvault.db-shm` (if they are there) to another folder. Keep them until you have checked the result.
3. Copy the backup next to where `kanoonvault.db` was and rename the copy to `kanoonvault.db`.
4. Start KanoonVault. It upgrades the restored database again, after making a new backup.

Cases and documents added after the backup won't be in the restored database. The backup holds the database only, not the files in `uploads`.

Backups contain your case data, and permanently deleting a case doesn't remove it from them. Delete old backups yourself when you no longer need them.

### Port 8000 Already in Use
- **Solution**: Change PORT in `config.py` or use:
  ```bash
  python -m uvicorn main:app --port 8080
  ```

## Database Schema

### Core Tables
- **cases** — Legal case metadata (name, number, status, dates)
- **documents** — Uploaded files (path, MIME type, upload date)
- **text_chunks** — Chunked text with metadata (for LLM context)
- **timeline_events** — Extracted dates and events
- **document_checks** — Reading warnings for each document (no row means never checked)
- **audit_logs** — User actions and access logs

### Full-Text Search (FTS5)
- **chunk_texts** — Virtual FTS5 table for keyword search
- **ocr_texts** — Virtual FTS5 table for raw OCR content

### Vector Search
- **chroma_db/** — Persistent ChromaDB vector embeddings

## Development Notes

### Adding a New Document Type
1. Update `ocr_service.py` with extraction logic
2. Add MIME type to allowed list in `main.py`
3. Test via `/upload` endpoint

### Customizing AI Behavior
- Edit system prompts in `llm_service.py` (lines ~30-50)
- Adjust token budget/context in `.env` (`MAX_CONTEXT_CHARS`)
- Chat model: `OPENROUTER_MODEL` in `.env`
- Vision OCR model: `OCR_VISION_MODEL` in `.env`
- Timeline model: `TIMELINE_MODEL` in `.env`

### Extending Timeline Extraction
- Date/event regex and keywords: `services/timeline_service.py` (`DATE_PATTERNS`, `EVENT_KEYWORDS`)
- Auto-sync logic: `main.py` (`GET /timeline/{case_id}`) and `services/case_service.py` (`sync_case_timeline`)
- Adjust `TIMELINE_EXTRACTION_PROMPT` for LLM-based extraction

## License

KanoonVault is released under the **[MIT License](LICENSE)** (SPDX: `MIT`).

You may use, copy, modify, merge, publish, distribute, sublicense, and sell copies of the software, subject to including the copyright notice and license text in distributions.

To use your own name in the copyright line, edit the `Copyright (c)` line in `LICENSE` before publishing.

### Third-party components

KanoonVault depends on (not exhaustive):

- **FastAPI**, **SQLite**, **ChromaDB**, **PyMuPDF**, **PaddleOCR**, **Tesseract**, **OpenRouter** — each under their own licenses; see upstream projects for terms.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup and pull request guidelines.

Report security issues privately — see [SECURITY.md](SECURITY.md).

## Publish on GitHub

Use this checklist before making the repository public.

### 1. Verify nothing sensitive is tracked

```bash
git status
```

Confirm these are **not** staged or committed:

| Path | Why |
|------|-----|
| `.env` | API keys |
| `kanoonvault.db` | Case data |
| `uploads/` | Uploaded documents |
| `chroma_db/` | Embeddings |
| `.venv/` | Local virtualenv |

All are listed in [`.gitignore`](.gitignore).

### 2. Create `.env` locally (never commit)

```bash
copy .env.example .env   # Windows
cp .env.example .env     # macOS/Linux
```

Add your [OpenRouter](https://openrouter.ai) API key(s). See [Configuration](#configuration).

### 3. Initialize git and push

```bash
git init
git add .
git status   # double-check no .env or database files
git commit -m "Initial public release: KanoonVault Legal Memory OS"
```

Create an empty repository on GitHub. When prompted for a license, choose **MIT** (or skip — this repo already includes [`LICENSE`](LICENSE)), then:

```bash
git remote add origin https://github.com/YOUR_USERNAME/KanoonVault.git
git branch -M main
git push -u origin main
```

### 4. GitHub Actions (optional)

Workflow: [`.github/workflows/ci.yml`](.github/workflows/ci.yml)

- Runs all tests offline on Windows and Linux on every push (no API keys required).
- If you add repository secrets, API key checks run too:
  - `OPENROUTER_API_KEY`
  - `TIMELINE_API_KEY` (optional if same as OpenRouter)
  - `OCR_VISION_API_KEY` (optional)

Settings → **Secrets and variables** → **Actions** → **New repository secret**

### 5. Recommended repository settings

- Add a short **Description** and topics: `legal-tech`, `ocr`, `paddleocr`, `fastapi`, `rag`, `sqlite`
- Enable **Issues** for bug reports
- Set default branch to `main`

---

## Project Structure

```
KanoonVault/
├── main.py                 # FastAPI entry point
├── config.py               # Environment & model configuration
├── database.py             # SQLite + FTS5 data layer
├── models.py               # Pydantic request/response models
├── credentials.py          # Windows DPAPI keyring integration
├── storage_manager.py      # Storage location management
├── folder_dialog.py        # Native folder selection dialog
├── launcher.py             # Windows standalone launcher
├── start.bat               # Quick start script
├── requirements.txt        # Python dependencies
├── services/               # Business logic modules
│   ├── llm_service.py      #   Chat LLM streaming
│   ├── ocr_service.py      #   OCR
│   ├── case_service.py     #   Case processing
│   ├── timeline_service.py #   Timeline extraction
│   ├── vector_memory_service.py  # ChromaDB embeddings
│   └── api_key_service.py  #   API key validation
├── frontend/               # Static web UI
│   ├── index.html          #   Main application
│   ├── app.js              #   Frontend logic
│   ├── chat_stream.js      #   Reads the chat reply
│   ├── style.css           #   Styles
│   └── setup.html          #   First-run setup wizard
├── docs/                   # Documentation
│   ├── API_KEY_SETUP.md
│   ├── INSTALL_GUIDE.md
│   ├── WINDOWS_BUILD_GUIDE.md
│   └── ...                 #   13 guide documents
├── scripts/                # Dev/test utilities
│   ├── ci_smoke.py
│   ├── create_icon.py
│   └── test_*.py
├── tests/                  # Automated tests
├── packaging/windows/      # Build & installer configs
│   ├── build_windows_package.bat
│   ├── kanoonvault-installer.iss
│   └── KanoonVault.spec
├── README.md
├── LICENSE
├── CHANGELOG.md
├── CONTRIBUTING.md
└── SECURITY.md
```

---

**KanoonVault** · [MIT License](LICENSE) · Python 3.10+ · 2026
