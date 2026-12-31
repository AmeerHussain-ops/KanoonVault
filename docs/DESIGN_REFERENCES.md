# KanoonVault Design References

This document captures the architecture inspirations, open-source references, and vision/LLM pipelines used across KanoonVault.

## Vision & OCR Intelligence Pipeline

- **Roboflow GLM-OCR Serverless Workflow** — optional; use your own workflow address in `OCR_VISION_URL`
  - Primary cloud vision model endpoint for legal document OCR and structured text extraction.

- **PyMuPDF (`fitz`)** — https://github.com/pymupdf/PyMuPDF
  - Text-layer extraction and PDF page image rendering engine for scanned documents.

- **PaddleOCR** — https://github.com/PaddlePaddle/PaddleOCR
  - Local fallback OCR engine for scanned legal documents and structural text alignment.

- **Paddle2ONNX** — https://github.com/PaddlePaddle/Paddle2ONNX
  - Reference for converting OCR models to optimized runtime environments.

- **PaddleOCR-json** — https://github.com/hiroi-sora/PaddleOCR-json
  - Reference for converting raw OCR output into structured JSON for timeline extraction.

## Semantic Retrieval & RAG

- **LlamaIndex** — https://github.com/run-llama/llama_index
  - Inspiration for chunk-based retrieval, hierarchical retrieval logic, and metadata-aware search.

- **LangChain** — https://github.com/langchain-ai/langchain
  - Design reference for multi-step retrieval orchestration and tool-calling patterns.

- **RAG** — https://github.com/ThomasJay/RAG
  - Minimal RAG pipeline reference for injection correctness.

- **Ragent** — https://github.com/nageoffer/ragent
  - Inspiration for query decomposition, ranking boosts, and fallback hierarchy in `services/vector_memory_service.py`.

## Memory OS & Resilient Model Architecture

- **OpenRouter Fallback Architecture**
  - Primary model: `nvidia/nemotron-3-ultra-550b-a55b:free`
  - Automatic fallback model: `google/gemma-4-26b-a4b-it:free`
  - Seamless stream failover on 429/503 rate limit and availability events.

- **MemoryOS** — https://github.com/BAI-LAB/MemoryOS
  - Persistent multi-layer memory design reference (case isolation, timeline storage, structured retrieval).

- **EverOS** — https://github.com/EverMind-AI/EverOS
  - AI OS architecture reference for memory, credentials (DPAPI Keyring), and multi-agent expansion.

---
*Last Updated: August 2026*
