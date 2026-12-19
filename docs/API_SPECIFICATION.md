# DocMind AI — REST API Specification

All API endpoints are prefixed with `/api/v1`.

---

## 1. Authentication & Users
- `POST /api/v1/auth/register` — Register a new user (`email`, `password`, `full_name`).
- `POST /api/v1/auth/login` — Authenticate and receive JWT access token (`OAuth2PasswordRequestForm`).
- `GET /api/v1/auth/me` — Return current authenticated user profile.

---

## 2. Workspaces & Access Control
- `POST /api/v1/workspaces` — Create a new workspace.
- `GET /api/v1/workspaces` — List workspaces accessible to current user.
- `GET /api/v1/workspaces/{workspace_id}` — Get workspace metadata and member list.
- `PUT /api/v1/workspaces/{workspace_id}` — Rename or update workspace description.
- `DELETE /api/v1/workspaces/{workspace_id}` — Delete workspace and cascade-delete documents/vectors.
- `POST /api/v1/workspaces/{workspace_id}/members` — Add member with role (`owner`, `admin`, `member`).
- `DELETE /api/v1/workspaces/{workspace_id}/members/{user_id}` — Remove member from workspace.

---

## 3. Documents & Ingestion
- `POST /api/v1/documents/upload` — Upload multipart file (`.pdf`, `.docx`, `.txt`) with `workspace_id`.
- `GET /api/v1/documents` — List documents (filter by `workspace_id`, search by title).
- `GET /api/v1/documents/{document_id}` — Get document metadata, status, chunk count, page count.
- `DELETE /api/v1/documents/{document_id}` — Delete file, database records, and Qdrant vectors.
- `POST /api/v1/documents/{document_id}/reprocess` — Re-extract and re-embed document.

---

## 4. Chat & Retrieval
- `POST /api/v1/chat` — Send query, retrieve context, stream answer via Server-Sent Events (SSE).
  - Request Body:
    ```json
    {
      "workspace_id": "uuid",
      "conversation_id": "uuid (optional)",
      "query": "What are the payment terms in contract A?",
      "document_ids": ["uuid-1", "uuid-2"], // optional specific filters
      "ai_mode": "offline", // "offline" | "online" | "auto"
      "allow_cloud_fallback": false
    }
    ```
- `GET /api/v1/chat/history` — List user's conversations for a given workspace.
- `GET /api/v1/chat/{conversation_id}` — Retrieve full message history with citations.
- `DELETE /api/v1/chat/{conversation_id}` — Delete conversation and message records.

---

## 5. System & Health
- `GET /api/v1/health` — Basic service liveness probe.
- `GET /api/v1/system/status` — Deep diagnostics (Ollama status, Gemini config, Qdrant mode, memory metrics).
