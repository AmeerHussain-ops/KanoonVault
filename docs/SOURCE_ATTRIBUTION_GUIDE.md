# Source Attribution System Implementation Guide

## Overview
After each AI answer, KanoonVault lists the documents whose text was given to the AI, with links to the originals. This shows where to check. It does **not** prove that a statement in the answer is supported by a document. Page numbers are shown for PDFs and multi-page TIFFs uploaded after this change; older documents need to be uploaded again.

## Architecture

### 1. Database Schema
**Documents Table** stores complete file metadata:
- `id`: Unique document identifier
- `case_id`: Associated case
- `original_filename`: User-facing filename
- `stored_file_path`: Full path to file on disk
- `mime_type`: Document MIME type (pdf, image, text, etc.)
- `file_size`: Document size in bytes
- `uploaded_at`: Upload timestamp

**Text Chunks Table** stores content and source metadata:
- `source_metadata`: JSON string containing:
  - `document_id`: Reference to document
  - `original_file_name`: Filename
  - `page_number`: Not filled in yet
  - `case_id`: Associated case
  - `upload_date`: When document was uploaded

### 2. Backend Pipeline

#### Retrieval System (`services/vector_memory_service.py`)
```python
retrieve_relevant_chunks(question, case_id, max_results=8)
# Returns: (context_string, source_metadata_list)
```
- Uses keyword search (SQLite FTS5). Vector search is off by default
- Marks each source `matched: False` if nothing matched and the newest text was used instead
- Returns text content alongside complete source metadata
- Includes document IDs for direct file access and preview rendering

#### Streaming (`services/llm_service.py`)
```python
async def stream_response(question: str, case_id: int) -> AsyncIterator[dict]
```
- Yields the events listed in `routes/chat.py`: text, notices, incomplete, error and sources
- The fallback model is tried only if the first gave no text, so one answer never mixes two models
- `build_sources()` makes the source list from the database, not from the AI's text

### 3. API Endpoints

#### GET `/documents/{document_id}/preview`
Returns plain text / OCR preview of the document.

#### GET `/documents/{document_id}/open`
Serves raw documents for browser inline viewing or download:
- **Parameter**: `document_id` — Integer document ID
- **Returns**: Original file payload with proper MIME type

#### POST `/chat/query`
- **Request**: `{ question, case_id, stream: true }`
- **Response**: Server-Sent Events, one JSON object each. The last one is `{"type": "done"}`

### 4. Frontend Integration (`frontend/app.js`)

`frontend/chat_stream.js` reads the events and `app.js` shows the sources as links. Links written by the AI itself are ignored.

## Workflow Summary

1. **Upload**: Text is read with PyMuPDF or OCR.
2. **Chunking**: Document IDs are saved in `text_chunks`.
3. **Retrieval**: Relevant chunks are pulled during `chat/query`.
4. **Attribution**: The documents given to the AI are listed under the answer.

---
*Last Updated: December 2026*
