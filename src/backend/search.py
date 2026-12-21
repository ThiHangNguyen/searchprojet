import itertools
import re
from collections import Counter

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from .db import articles_col

model = SentenceTransformer("all-MiniLM-L6-v2")

# ======================================================
# KEYWORDS (repris de src/plot_keyword.py)
# ======================================================
SEARCH_KEYWORDS = {
    # XR
    "virtual reality": ["virtual reality", "vr"],
    "augmented reality": ["augmented reality", "ar"],
    "mixed reality": ["mixed reality", "mr"],
    "extended reality": ["extended reality", "xr"],
    "immersive": ["immersive", "immersion"],
    "metaverse": ["metaverse", "virtual world"],

    # AI
    "artificial intelligence": ["artificial intelligence", "ai"],
    "machine learning": ["machine learning", "ml"],
    "deep learning": ["deep learning", "dl"],
    "reinforcement learning": ["reinforcement learning"],

    # Vision
    "computer vision": ["computer vision"],
    "object detection": ["object detection"],
    "tracking": ["tracking", "pose estimation"],

    # Applications
    "training": ["training", "learning"],
    "medical training": ["medical training", "surgical training"],
    "virtual patient": ["virtual patient"],
    "robotics": ["robot", "robotics"],
    "gaming": ["gaming", "game"],
    "simulation": ["simulation", "simulator"],
    "visualization": ["visualization", "visualisation"],
}

_KEYWORD_PATTERNS = {
    concept: [re.compile(r"\b" + re.escape(v) + r"\b") for v in variants]
    for concept, variants in SEARCH_KEYWORDS.items()
}


def extract_keywords(text):
    if not isinstance(text, str):
        return []
    text = text.lower()
    return [
        concept
        for concept, patterns in _KEYWORD_PATTERNS.items()
        if any(p.search(text) for p in patterns)
    ]


def _cooccurrence_graph(articles, allowed=None, min_edge_weight=1):
    freq = Counter()
    cooc = Counter()

    for art in articles:
        text = f"{art.get('title', '')} {art.get('abstract', '') or ''}"
        kws = extract_keywords(text)
        if allowed is not None:
            kws = [k for k in kws if k in allowed]
        freq.update(kws)
        for k1, k2 in itertools.combinations(sorted(set(kws)), 2):
            cooc[(k1, k2)] += 1

    keywords = [{"id": k, "count": c} for k, c in freq.most_common()]
    relations = [
        {"source": k1, "target": k2, "weight": c}
        for (k1, k2), c in cooc.items()
        if c >= min_edge_weight
    ]
    return {"keywords": keywords, "relations": relations}


# ======================================================
# SEMANTIC SEARCH
# ======================================================
def _ranked_articles(query):
    q_vec = model.encode([query])[0]
    q_vec = q_vec / np.linalg.norm(q_vec)

    articles = list(articles_col.find(
        {"embedding.0": {"$exists": True}},
        {"title": 1, "abstract": 1, "year": 1, "links": 1, "embedding": 1}
    ))

    if not articles:
        return []

    vectors = np.array([a["embedding"] for a in articles])
    scores = cosine_similarity([q_vec], vectors)[0]

    return sorted(zip(articles, scores), key=lambda x: x[1], reverse=True)


def semantic_search(query, top_k=10):
    results = []
    for art, score in _ranked_articles(query)[:top_k]:
        art["score"] = float(score)
        art.pop("embedding", None)
        art.pop("_id", None)  # Mongo cleanup
        results.append(art)
    return results


# ======================================================
# KEYWORD GRAPHS
# ======================================================
def keyword_relations(query, top_k=50):
    """
    Graphe de co-occurrence des mots-clés dans les top_k articles
    les plus proches sémantiquement de la requête.
    """
    articles = [art for art, _ in _ranked_articles(query)[:top_k]]
    graph = _cooccurrence_graph(articles)
    graph["query"] = query
    graph["articles_used"] = len(articles)
    return graph


def graph_search(concepts):
    """
    Graphe de co-occurrence restreint aux concepts donnés,
    calculé sur tous les articles de la base.
    """
    allowed = {c.lower() for c in concepts}
    articles = articles_col.find({}, {"title": 1, "abstract": 1})
    graph = _cooccurrence_graph(articles, allowed=allowed)
    graph["concepts"] = concepts
    return graph
