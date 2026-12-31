# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]
### Changed behaviour
- The app opens only on the PC it runs on. Other devices, websites and host names are refused.
- `POST /ocr/process` is removed.
- Vision OCR is off unless both `OCR_VISION_API_KEY` and `OCR_VISION_URL` are set. There is no default address, and no other service's key is used.
- `/chat/query` sends JSON events. Setup routes take API keys in the request body only.
- Uploads are stored under a name made by the server. Existing files still open.

- Reading warnings are saved with each document (new table `document_checks`) and shown in Documents, on timeline events and with chat answers. Older documents show "Never checked" and a **Check now** button.
- An older database is copied to `backups/` before it is upgraded. If the copy fails, the app doesn't start and nothing is changed.

### Fixed
- OCR no longer deletes words when two engines disagree. The differences are shown as warnings.
- One unreadable page no longer fails the whole document, and error messages are never stored as document text.
- Chat keeps line breaks, shows its source documents and says when an answer is incomplete.
- Search finds passages for ordinary questions and says when nothing matched.
- The timeline stores only real dates, reads more formats (including Urdu) and uses the nearest event label.
- You are warned when text comes from vision OCR, when OCR left out unclear lines, when OCR did not work on this PC, when most of a page could not be read (Urdu or handwriting), and when it is not clear which way up a page is.
- Scans are straightened before OCR: sideways, upside-down and tilted pages. Image preparation was chosen by measurement (`docs/OCR_ACCURACY.md`).
- Every page of a multi-page TIFF is read, and scans with attached text are read again by OCR.
- Timeline events and chat sources carry the correct page number.
- A timeline event gets a label only when its own statement says it happened, such as "was arrested on". Text in a document can't fake a page number.
- You are warned when a scan reads differently from the text attached to it. A TIFF can have at most 100 pages.
- Text attached to a scanned page is always compared with the picture. You are warned if they differ, or if the picture could not be read.
- Files over 100 MB are refused. Change `MAX_UPLOAD_MB` in `.env` for another limit. Pictures over 60 million pixels are refused.
- Timeline events that the document calls disputed, alleged or denied are marked "Check".
- The app keeps working while a document is read. Scans and PDFs are read one at a time.
- Chat is told when a page has two different readings, and the app itself shows both with the answer.
- A letter o or l read inside a number is no longer reported as a difference.
- A date from the AI that is not in the document is removed.
- The vision OCR service is told to mark unclear words instead of guessing.
- ChromaDB usage statistics are turned off.
- An upload that fails part-way is removed from the case, so it can be tried again.
- Search understands "will" and "May" as legal words, and finds dates written in another style.
- The setup key test no longer depends on an AI model.
- Dates and case status are validated and shown as plain text.
- The documentation no longer claims that data is encrypted or never leaves the PC.

### Earlier
- Add OCR image fallback using `pytesseract` + system Tesseract binary.
- Add FTS5 query sanitization to avoid syntax errors for case-scoped queries.
- Add `.gitignore`, `.env.example`, and `config.py` environment variable handling.
- Add `README.md`, `LICENSE` (MIT), `scripts/ci_smoke.py`, and GitHub Actions workflow.
- Update `start.bat` to prefer Python 3.10 for PaddleOCR compatibility.

## [0.1.0] - 2026-05-16
- Initial stabilization and repository preparation for public release.
