# DocMind AI — System Architecture & Design Specification

## 1. High-Level Architecture Overview

DocMind AI is an enterprise-grade, offline-first Retrieval-Augmented Generation (RAG) platform designed to operate seamlessly on standard commodity laptops (16 GB RAM, CPU-only inference, Windows 10/11) while offering optional cloud LLM acceleration (Google Gemini) under strict user consent.

```
+-----------------------------------------------------------------------------------+
|                            PRESENTATION LAYER                                    |
|   React 18 + TypeScript + Vite + Tailwind CSS + Lucide Icons + React Router       |
|                                                                                   |
|  - Modern Dark/Light SaaS UI   - Real-time SSE Chat Stream   - Citation Viewer   |
|  - Workspace & Doc Management  - Interactive PDF Navigator   - System Status Pnl  |
+-----------------------------------------+-----------------------------------------+
                                          | JSON REST / SSE Streaming
                                          v
+-----------------------------------------------------------------------------------+
|                              BACKEND API GATEWAY                                  |
|                       FastAPI (Python 3.11) + Pydantic v2                         |
|                                                                                   |
|  - JWT Bearer Authentication            - RBAC Authorization (Owner/Admin/Member) |
|  - File Type & Size Validation Pipeline  - Background Task Dispatcher             |
+-------------------+---------------------+--------------------+--------------------+
                    |                     |                    |
                    v                     v                    v
+-----------------------+ +-----------------------+ +-----------------------+
|  DOCUMENT PROCESSOR   | |  RELATIONAL METADATA  | |  VECTOR RETRIEVAL     |
|                       | |  SQLAlchemy + Alembic | |  ENGINE               |
| - PyMuPDF (fitz) PDF  | |                       | |                       |
| - python-docx DOCX    | | - Users & Workspaces  | | - Qdrant (Embedded or |
| - Page-aware chunker  | | - Membership roles    | |   Server Mode)        |
| - Text clean & normalize| - Documents & chunks   | | - Dense vector search |
| - Metadata preservation| - Chat histories        | | - BM25 keyword search |
+-----------+-----------+ +-----------+-----------+ +-----------+-----------+
            |                         |                         |
            v                         |                         v
+-----------------------+             |             +-----------------------+
|   EMBEDDINGS ENGINE   |             |             |  HYBRID RAG PIPELINE  |
| intfloat/multilingual- |             |             |                       |
| e5-small (Local CPU)  |             |             | - Reciprocal Rank     |
| 384 dimensions        |             |             |   Fusion (RRF)        |
| English & Hindi       |             |             | - Optional Reranker   |
| 130MB RAM footprint   |             |             | - Prompt Formatter    |
+-----------+-----------+             |             +-----------+-----------+
            |                         |                         |
            +-------------------------+-------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------------+
|                            LLM ORCHESTRATION LAYER                                |
|                        (Unified BaseLLMProvider Interface)                        |
|                                                                                   |
|   +------------------------------------+   +------------------------------------+  |
|   |         OllamaProvider             |   |          GeminiProvider            |  |
|   |  - Local offline execution         |   |  - Optional cloud execution        |  |
|   |  - Model: qwen2.5:3b (quantized)   |   |  - Model: gemini-1.5-flash         |  |
|   |  - CPU multi-threading (4-6 cores) |   |  - Strict user-consent barrier     |  |
|   |  - Context window: 4096 tokens     |   |  - Privacy leak guardrails         |  |
|   +------------------------------------+   +------------------------------------+  |
|                                                                                   |
|                                   AutoProvider                                    |
|   (Dynamic failover with offline priority and zero unauthorized cloud leakage)    |
+-----------------------------------------------------------------------------------+
```

---

## 2. Core Architectural Pillars

### Pillar A: 100% Offline-First by Default
- The core RAG pipeline (document extraction, chunking, embedding generation, vector indexing, dense search, and text generation) operates with zero external network connectivity.
- Embeddings use `intfloat/multilingual-e5-small` downloaded once to `./storage/models/`.
- Vector search runs on Qdrant local embedded disk storage (`./storage/qdrant/`), eliminating Docker overhead.
- Generation runs locally on CPU via Ollama hosting quantized `qwen2.5:3b`.

### Pillar B: Isolated Tri-Mode AI Engine
1. **Offline Mode (Default)**: Ollama (`qwen2.5:3b`) + local multilingual-e5 embeddings. Completely isolated from the internet.
2. **Online Mode**: Local extraction + local retrieval + Google Gemini API (`gemini-1.5-flash`). Only the minimal retrieved chunk context is transmitted to Gemini after the user explicitly enables the cloud toggle.
3. **Auto Mode**: Prefers local Ollama. If local Ollama is offline or unavailable, prompts the user before routing through Gemini.

### Pillar C: Verified Citations & Page Attribution
- Chunker tags every token sequence with:
  - `document_id`
  - `document_name`
  - `page_number`
  - `chunk_index`
  - `char_start` and `char_end`
- Generation prompt enforces factual grounding. If information is absent, the model states: *"The requested information is not found in the uploaded documents."*
- Structured citation blocks are emitted in chat streams for frontend highlight and navigation.
