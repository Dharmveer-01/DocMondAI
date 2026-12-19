from fastapi import APIRouter
from app.api.v1.endpoints import system, auth, workspaces, documents, search, chat, evaluation

api_router = APIRouter()

# Authentication & User Management
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])

# Workspaces
api_router.include_router(workspaces.router, prefix="/workspaces", tags=["Workspaces"])

# Documents & Extraction
api_router.include_router(documents.router, prefix="/documents", tags=["Documents"])

# Semantic Search & Vector Store
api_router.include_router(search.router, prefix="/search", tags=["Search"])

# RAG Chat & Conversations
api_router.include_router(chat.router, prefix="/chat", tags=["Chat"])

# Evaluation & Metrics
api_router.include_router(evaluation.router, prefix="/evaluation", tags=["Evaluation"])

# System & Health
api_router.include_router(system.router, prefix="/system", tags=["System"])
api_router.include_router(system.router, tags=["Health"])
