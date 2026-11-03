# Source Attribution System Implementation Guide

## Overview
KanoonVault features a legal source attribution system where every AI response attaches verified document citations and source links, allowing legal practitioners to directly preview or view the original case documents.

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
  - `page_number`: Page where chunk originated
  - `case_id`: Associated case
  - `upload_date`: When document was uploaded

### 2. Backend Pipeline

#### Retrieval System (`services/vector_memory_service.py`)
```python
retrieve_relevant_chunks(question, case_id, max_results=8)
# Returns: (context_string, source_metadata_list)
```
- Uses hybrid search (SQLite FTS5 + vector similarity)
- Returns text content alongside complete source metadata
- Includes document IDs for direct file access and preview rendering

#### Streaming Response & Fallback (`services/llm_service.py`)
```python
async def stream_response(question: str, case_id: int) -> AsyncIterator[Tuple[str, List[Dict]]]
```
- Streams LLM tokens while preserving source citations
- Uses primary model (`z-ai/glm-5.2:free`) and automatically fails over to (`google/gemma-4-26b-a4b-it:free`) on stream errors/rate limits
- For special file commands (e.g., "show original document"): yields metadata immediately without generating unnecessary chat completion

#### Source Formatting (`services/llm_service.py`)
```python
format_source_references(source_metadata: List[Dict]) -> str
```
Formats citations in the standard structure:
```
Sources:
[Document Name] — Page [123] — [DOC_ID:456]
[Another Document] — [DOC_ID:789]
```

### 3. API Endpoints

#### GET `/documents/{document_id}/preview`
Returns plain text / OCR preview of the document.

#### GET `/documents/{document_id}/open`
Serves raw documents for browser inline viewing or download:
- **Parameter**: `document_id` — Integer document ID
- **Returns**: Original file payload with proper MIME type

#### POST `/chat/query`
- **Request**: `{ question, case_id, stream: true }`
- **Response**: Server-Sent Events (SSE) stream returning token stream followed by `Sources:` tags and `[DONE]`

### 4. Frontend Integration (`frontend/app.js`)

Source tags are automatically parsed into interactive UI links:
- `[DOC_ID:456]` → Clickable link opening `/documents/456/open` in browser or preview modal.

## Workflow Summary

1. **Upload**: Document is processed by Roboflow GLM-OCR / PyMuPDF / PaddleOCR.
2. **Chunking**: Page numbers and document IDs are saved in `text_chunks`.
3. **Retrieval**: Relevant chunks are pulled during `chat/query`.
4. **Attribution**: LLM output includes grounded citation footnotes with direct file links.

---
*Last Updated: August 2026*
