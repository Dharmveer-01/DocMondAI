# DocMind AI — Your Private AI Knowledge Assistant

> **Offline-First Retrieval-Augmented Generation (RAG) Platform**  
> Tuned for 16 GB RAM, CPU-only Windows laptops using `qwen2.5:3b` via Ollama, `intfloat/multilingual-e5-small`, Qdrant Embedded, BM25 hybrid retrieval, and optional consent-gated Google Gemini cloud acceleration.

---

## Key Features

- **100% Offline-First Architecture**: Document extraction, chunking, embeddings, Qdrant vector search, BM25 lexical retrieval, and LLM generation all run locally on your machine by default.
- **Natural Roman-Script Hinglish + Multilingual Support**: Defaults to natural, student-friendly Hinglish (Roman script) with automatic script compliance guards, plus full support for **English**, **Hindi (Devanagari)**, and **Auto Detect**.
- **Adaptive Response Styles & Performance Modes**: Supports Short Answer, Detailed Explanation, Exam Preparation, Revision Notes, Step-by-Step Solutions, Interview Preparation, Summary, MCQs, Q&A, and Coding Explanation across **Fast**, **Balanced**, and **Detailed** CPU profiles.
- **Hybrid Retrieval & Anti-Repetition**: Reciprocal Rank Fusion (`k=60`) combining dense vectors and multilingual BM25, near-duplicate chunk removal, calibrated relevance gating, streaming repetition-loop protection, and document-wide sampling for full-PDF summaries.
- **Multiformat & Large Document Processing**: `.pdf` (PyMuPDF with page-batch streaming extraction, repeated header/footer stripping, table extraction, and scanned/encrypted PDF detection), `.docx`, and `.txt`, plus streaming SHA-256 duplicate detection.
- **Sequential Background Indexing Queue & Chat Priority**: Enforces `MAX_CONCURRENT_INDEXING_JOBS=1` with SQLite restart recovery, cancellation/retry, partial-vector cleanup, and CPU/RAM backpressure so interactive chat always takes priority over active indexing.
- **Centralized Balanced Upload Limits**: Default `50 MB` file size, `500` PDF pages, `5` files per batch (`100 MB` / `1000` pages available as an opt-in extended profile via `EXTENDED_LIMITS_ENABLED=true`).
- **Page-Aware Verifiable Citations**: Clickable source pills with expandable previews and a page inspector highlighting the exact source passage.
- **Rich Chat UI**: Real-time SSE token streaming, Markdown tables, syntax-highlighted code blocks with copy buttons, KaTeX math formula rendering, Stop generation, Regenerate, Clear chat, Document scope filtering, and Dark/Light theme.
- **Workspace Isolation & RBAC**: Strict workspace boundaries with Owner, Admin, and Member roles.
- **Privacy-Preserving Cloud Option**: Optional Google Gemini integration (`gemini-2.5-flash`) strictly requiring explicit user consent before sending retrieved excerpts.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, `react-markdown`, `remark-gfm`, `remark-math`, `rehype-katex`, KaTeX, Axios |
| **Backend API** | Python 3.11, FastAPI, Pydantic v2, Uvicorn, Python-Jose (JWT), Bcrypt |
| **Document Processing** | PyMuPDF (`fitz`), `python-docx`, repeated header/footer cleaner, structure-aware chunker (400 tokens / 60 overlap) |
| **Embeddings** | `intfloat/multilingual-e5-small` (CPU inference mode, 384 dimensions, query embedding cache) |
| **Vector Database** | Qdrant Embedded (`backend/storage/qdrant`) or Qdrant Server |
| **Relational Database** | SQLite (WAL mode, `backend/storage/docmind.db`) or PostgreSQL |
| **Offline LLM** | Ollama running `qwen2.5:3b` (`Q4_K_M`, `num_thread=4`, `num_ctx=3072`, `keep_alive=15m`) |
| **Online LLM (Optional)** | Google Gemini API (`gemini-2.5-flash`) via `google-genai` SDK |

---

## Hardware Optimization (16 GB RAM, CPU-Only Windows)

- **LLM Threading**: `OLLAMA_NUM_THREADS=4` keeps inference smooth without memory-bandwidth contention on hybrid/hyperthreaded laptop CPUs.
- **Model Residency**: `OLLAMA_KEEP_ALIVE=15m` prevents unloading and reloading `qwen2.5:3b` between questions.
- **Context & Output Budgets**: `num_ctx=3072`, `400`-token chunks with `60`-token overlap, `top_k=4` chunks, and dynamic `num_predict` (`220–768` tokens depending on style and performance mode).
- **Anti-Repetition**: `repeat_penalty=1.2`, `repeat_last_n=128`, prompt history deduplication/trimming, and streaming n-gram loop detection.
- **Memory-Bounded Large PDF Indexing**: Uploads stream to temporary disk (`1 MB` chunks), PDFs extract in `40`-page batches (`PDF_PAGE_BATCH_SIZE=40`), embeddings generate in `8`-chunk batches (`EMBEDDING_BATCH_SIZE=8`), and vectors upsert in `64`-point batches (`VECTOR_UPSERT_BATCH_SIZE=64`).
- **Nginx Multipart Buffer**: `frontend/nginx.conf` sets `client_max_body_size 110M` and `proxy_request_buffering off` to support both balanced (`50 MB`) and optional extended (`100 MB`) uploads with multipart overhead.

### Default Balanced Upload Limits vs Optional Extended Profile
- **Balanced Default (`EXTENDED_LIMITS_ENABLED=false`)**: `MAX_FILE_SIZE_MB=50`, `MAX_PDF_PAGES=500`, `MAX_FILES_PER_SELECTION=5`, `MAX_CONCURRENT_INDEXING_JOBS=1`, `MAX_EXTRACTED_TEXT_CHARS=5000000`, `MAX_CHUNKS_PER_DOCUMENT=5000`, `MAX_TOTAL_STORAGE_MB=2048`.
- **Optional Extended Profile (`EXTENDED_LIMITS_ENABLED=true`)**: `EXTENDED_MAX_FILE_SIZE_MB=100`, `EXTENDED_MAX_PDF_PAGES=1000`. Keep disabled on memory-constrained setups unless verified.
- **Rollback**: Set `EXTENDED_LIMITS_ENABLED=false`, restore `MAX_FILE_SIZE_MB=25` and `EMBEDDING_BATCH_SIZE=16` in `.env` if needed; all DB column additions (`processed_pages`) are non-destructive and backward-compatible.

---

## Project Structure

```text
docmind ai/
├── backend/                  # FastAPI API, RAG pipeline, embeddings, Qdrant & SQLite/Postgres models
│   ├── app/
│   │   ├── api/v1/endpoints/ # auth, workspaces, documents, search, chat, evaluation, system
│   │   ├── core/             # Centralized settings (config.py), security, metrics
│   │   ├── database/         # SQLAlchemy engine & non-destructive migrations
│   │   ├── document_processing/ # PDF/DOCX/TXT extractors, margin cleaner, structure-aware chunker
│   │   ├── embeddings/       # Singleton multilingual-e5-small inference manager
│   │   ├── llm/              # Ollama (local) & optional consent-gated Gemini (cloud) clients
│   │   ├── rag/              # Hybrid dense+BM25 retriever, RRF, prompt builder, repetition/language guards
│   │   ├── services/         # Workspace, document, sequential indexing queue, RAG & evaluation services
│   │   └── vectorstore/      # Qdrant Embedded / Server client wrapper
│   ├── tests/                # Pytest suite (isolated :memory: SQLite & Qdrant)
│   └── main.py
├── frontend/                 # React 18 + TypeScript + Vite + Tailwind CSS + Nginx config
├── docs/                     # ARCHITECTURE.md, API_SPECIFICATION.md, HARDWARE_OPTIMIZATION.md
├── scripts/                  # Windows batch helpers (setup, start backend/frontend, pull Ollama models)
├── .env.example              # Environment template (copy to .env and set SECRET_KEY)
└── docker-compose.yml        # Full-stack Docker setup (Postgres, Qdrant, Ollama, Backend, Frontend)
```

---

## Local Startup Guide (Windows PowerShell)

### 0. Environment Setup
```powershell
Copy-Item .env.example .env
# Update SECRET_KEY in .env before running in shared or production environments
```

### 1. Start Ollama & Pull Model
```powershell
# Start Ollama background service (if not already running via Ollama Desktop)
ollama serve

# In another terminal, pull the default local model
ollama pull qwen2.5:3b
ollama list
```

### 2. Start Backend (Conda `docmind` Environment, Python 3.11)
```powershell
conda activate docmind
cd backend
pip install -r requirements.txt
python main.py
```
- Backend API: `http://127.0.0.1:8000`
- Swagger Docs: `http://127.0.0.1:8000/docs`

### 3. Start Frontend
```powershell
cd frontend
npm install
npm run dev
```
- Web Application: `http://localhost:5173`

> Helper scripts for Windows are also available in [scripts/](file:///c:/Users/Lenovo/OneDrive/Desktop/docmind%20ai/scripts) (`setup_local_env.bat`, `pull_models.bat`, `start_backend.bat`, `start_frontend.bat`).

---

## Docker Deployment (Optional)

```powershell
docker compose up -d --build
```
- Web UI (Nginx reverse proxy): `http://localhost:80`
- Backend API: `http://localhost:8000`
- Qdrant: `http://localhost:6333` | Ollama: `http://localhost:11434`

---

## API Overview (`/api/v1`)

| Prefix | Purpose |
| :--- | :--- |
| `/auth` | Registration, JWT login, current user profile |
| `/workspaces` | Workspace CRUD, member invitations, and RBAC roles |
| `/documents` | Streaming upload, `/config` limits, real-time `/status`, cancel, retry/reprocess, preview, delete |
| `/search` | Hybrid (Qdrant + BM25), dense, and sparse vector search |
| `/chat` | Conversations, grounded RAG queries, SSE streaming, cancellation, history |
| `/evaluation` | Answer groundedness, relevance, citation verification |
| `/system` | Health checks, RAM/hardware envelope, Ollama & Gemini connectivity status |

Additional documentation is available in [docs/ARCHITECTURE.md](file:///c:/Users/Lenovo/OneDrive/Desktop/docmind%20ai/docs/ARCHITECTURE.md), [docs/API_SPECIFICATION.md](file:///c:/Users/Lenovo/OneDrive/Desktop/docmind%20ai/docs/API_SPECIFICATION.md), and [docs/HARDWARE_OPTIMIZATION.md](file:///c:/Users/Lenovo/OneDrive/Desktop/docmind%20ai/docs/HARDWARE_OPTIMIZATION.md).

---

## Database Notes & Non-Destructive Migrations

Relative `./storage` paths in `.env` are resolved consistently against `backend/storage/` (`backend/storage/docmind.db`, `backend/storage/documents`, `backend/storage/qdrant`, `backend/storage/models`).  
On startup, `init_db()` automatically runs non-destructive `ALTER TABLE` checks to add any new metadata columns (`documents.file_hash`, `documents.processing_stage`, `documents.processed_pages`, `conversations.language`, `conversations.performance_mode`) while preserving all existing user accounts, workspaces, documents, chunks, and chat history.  
In addition, `indexing_queue.recover_interrupted_jobs()` cleans up partial vectors from interrupted jobs on startup and automatically re-queues incomplete documents without exposing partial indexes to chat.

---

## Running Tests

```powershell
conda activate docmind
cd backend
python -m pytest -v
```

Frontend production build check:
```powershell
cd frontend
npm run build
```
