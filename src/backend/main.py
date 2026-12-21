import os
import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

# import interne
from .db import articles_col
from .rag import ollama_status, warmup
from .rag_graph import ask_stream, knowledge_graph
from .search import semantic_search, graph_search, keyword_relations

# ======================================================
# APP
# ======================================================

app = FastAPI(
    title="AI–XR Semantic Search",
    description="Semantic search engine over AI–XR scientific articles",
    version="1.0"
)

# ======================================================
# CORS (OBLIGATOIRE POUR FRONTEND WEB)
# ======================================================

# En local : "*" ; en production le frontend est servi par le même domaine
# (Caddy, /api), donc on peut restreindre : ALLOWED_ORIGINS=https://mon-domaine.fr
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ======================================================
# LIMITE DE QUESTIONS (protège le LLM quand l'API est publique)
# ======================================================
ASK_RATE_LIMIT = int(os.getenv("ASK_RATE_LIMIT", "5"))   # questions / minute / visiteur
_ask_hits = defaultdict(deque)
_ask_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")   # derrière Caddy
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_rate_limit(ip: str):
    now = time.time()
    with _ask_lock:
        hits = _ask_hits[ip]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= ASK_RATE_LIMIT:
            raise HTTPException(429, "Trop de questions : réessayez dans une minute.")
        hits.append(now)

@app.on_event("startup")
def preload_llm():
    # en arrière-plan pour ne pas bloquer le démarrage de l'API
    threading.Thread(target=warmup, daemon=True).start()


# ======================================================
# MODELS
# ======================================================

class SearchQuery(BaseModel):
    query: str = Field(..., min_length=1, max_length=300)
    top_k: int = Field(10, ge=1, le=50)


class GraphQuery(BaseModel):
    concepts: List[str] = Field(..., max_length=30)


class KeywordQuery(BaseModel):
    query: str = Field(..., min_length=1, max_length=300)
    top_k: int = Field(50, ge=1, le=200)


class AskQuery(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    top_k: int = Field(5, ge=1, le=10)


class SearchResult(BaseModel):
    title: str
    abstract: Optional[str] = None
    year: Optional[int] = None
    links: Optional[Dict[str, Any]] = None
    score: float


# ======================================================
# ROUTES
# ======================================================

@app.get("/")
def root():
    """
    Health check
    """
    return {
        "message": "AI–XR Semantic Search API is running",
        "endpoints": ["/ask", "/search", "/keyword-relations", "/graph-search", "/health", "/docs"]
    }


@app.get("/health")
def health():
    """
    State of the components (used by the frontend status badges)
    """
    return {
        "api": True,
        "articles": articles_col.count_documents({"embedding.0": {"$exists": True}}),
        "llm": ollama_status(),
        "knowledge_graph": knowledge_graph.stats(),
        "pipeline": "LangChain + LangGraph",
    }


@app.post("/ask")
def ask(q: AskQuery, request: Request):
    """
    RAG agent (LangGraph): retrieve -> grade -> [expand -> retrieve] -> enrich (knowledge graph)
    -> generate (LangChain + local LLM), streamed as NDJSON (one event per line)
    """
    _check_rate_limit(_client_ip(request))
    return StreamingResponse(
        ask_stream(q.question, top_k=q.top_k),
        media_type="application/x-ndjson",
    )


@app.post("/search", response_model=Dict[str, Any])
def search(q: SearchQuery):
    """
    Semantic search over AI–XR articles
    """
    results = semantic_search(
        query=q.query,
        top_k=q.top_k
    )

    return {
        "query": q.query,
        "top_k": q.top_k,
        "results_count": len(results),
        "results": results
    }


@app.post("/keyword-relations")
def keywords(q: KeywordQuery):
    """
    Keyword co-occurrence graph over the articles closest to the query
    """
    return keyword_relations(q.query, top_k=q.top_k)


@app.post("/graph-search")
def graph(q: GraphQuery):
    return graph_search(q.concepts)