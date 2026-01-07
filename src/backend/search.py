import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from .db import articles_col

model = SentenceTransformer("all-MiniLM-L6-v2")


def semantic_search(query, top_k=10):
    # Encode query
    q_vec = model.encode([query])[0]
    q_vec = q_vec / np.linalg.norm(q_vec)

    # Fetch articles with embeddings
    articles = list(articles_col.find(
        {"embedding.0": {"$exists": True}},
        {"title": 1, "abstract": 1, "year": 1, "links": 1, "embedding": 1}
    ))


    if not articles:
        return []

    vectors = np.array([a["embedding"] for a in articles])

    scores = cosine_similarity([q_vec], vectors)[0]

    ranked = sorted(
        zip(articles, scores),
        key=lambda x: x[1],
        reverse=True
    )

    results = []
    for art, score in ranked[:top_k]:
        art["score"] = float(score)
        art.pop("embedding", None)
        art.pop("_id", None)  # Mongo cleanup
        results.append(art)

    return results


