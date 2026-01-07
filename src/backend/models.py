from pydantic import BaseModel, Field
from typing import List, Optional, Dict


# ======================================================
# INPUT MODELS (API REQUESTS)
# ======================================================

class SearchQuery(BaseModel):
    """
    Requête envoyée par le frontend
    """
    query: str = Field(..., example="virtual reality medical training")
    top_k: int = Field(10, ge=1, le=50)


# ======================================================
# OUTPUT MODELS (API RESPONSES)
# ======================================================

class ArticleResult(BaseModel):
    """
    Article retourné par la recherche sémantique
    """
    uid: str
    title: str
    abstract: Optional[str] = None
    authors: Optional[str] = None
    year: Optional[int] = None
    sources: List[str] = []
    links: Dict[str, str] = {}
    score: float


class SearchResponse(BaseModel):
    """
    Réponse complète de l'API
    """
    query: str
    results: List[ArticleResult]
    total_results: int


# ======================================================
# INTERNAL MODELS (MongoDB)
# ======================================================

class ArticleDB(BaseModel):
    """
    Structure d'un document MongoDB (interne)
    """
    uid: str
    title: str
    abstract: Optional[str] = None
    authors: Optional[str] = None
    year: Optional[int] = None
    sources: List[str] = []
    links: Dict[str, str] = {}
    embedding: List[float]
