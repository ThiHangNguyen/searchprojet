from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any

# import interne
from .search import semantic_search, graph_search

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],        # OK pour dev
    allow_credentials=True,
    allow_methods=["*"],        # POST, OPTIONS, etc.
    allow_headers=["*"],
)

# ======================================================
# MODELS
# ======================================================

class SearchQuery(BaseModel):
    query: str
    top_k: int = 10


class GraphQuery(BaseModel):
    concepts: List[str]
class SearchResult(BaseModel):
    title: str
    abstract: str | None = None
    year: int | None = None
    links: Dict[str, Any] | None = None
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
        "endpoints": ["/search", "/docs"]
    }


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


@app.post("/graph-search")
def graph(q: GraphQuery):
    return graph_search(q.concepts)