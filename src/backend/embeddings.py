"""
Generate and store Sentence-BERT embeddings for articles in MongoDB.

SAFE VERSION:
- Does NOT rely on _id (which may be string / imported)
- Matches documents using uid if available, otherwise title
- Batch processing
- L2 normalization for cosine similarity
"""

from sentence_transformers import SentenceTransformer
import numpy as np
import re
from .db import articles_col

# ======================================================
# CONFIG
# ======================================================

MODEL_NAME = "all-MiniLM-L6-v2"
BATCH_SIZE = 32

# ======================================================
# MODEL
# ======================================================

model = SentenceTransformer(MODEL_NAME)

# ======================================================
# UTILS
# ======================================================

def normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-9, None)

def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def build_text(article: dict) -> str:
    title = article.get("title", "")
    abstract = article.get("abstract", "")
    if not isinstance(abstract, str):
        abstract = ""
    return f"{title}. {abstract}".strip()

def build_match_query(article: dict) -> dict:
    """
    Build a SAFE MongoDB match query.
    Priority:
    1) uid
    2) title (normalized)
    """
    if "uid" in article and article["uid"]:
        return {"uid": article["uid"]}
    return {"title": article.get("title", "")}

# ======================================================
# MAIN LOGIC
# ======================================================

def build_embeddings():
    articles = list(
        articles_col.find(
            {"title": {"$exists": True}},
            {"title": 1, "abstract": 1, "uid": 1}
        )
    )

    if not articles:
        print("❌ Aucun article trouvé")
        return

    print(f"📄 Articles à encoder : {len(articles)}")

    texts = [build_text(a) for a in articles]
    total = len(texts)

    updated = 0
    skipped = 0

    for start in range(0, total, BATCH_SIZE):
        end = min(start + BATCH_SIZE, total)

        batch_articles = articles[start:end]
        batch_texts = texts[start:end]

        vectors = model.encode(
            batch_texts,
            show_progress_bar=False
        )

        vectors = normalize(vectors)

        for art, vec in zip(batch_articles, vectors):
            query = build_match_query(art)

            res = articles_col.update_one(
                query,
                {"$set": {"embedding": vec.tolist()}},
                upsert=False
            )

            if res.matched_count == 1:
                updated += 1
            else:
                skipped += 1

        print(f" Batch {start // BATCH_SIZE + 1} / {(total - 1) // BATCH_SIZE + 1}")

    print("\n Embeddings terminés")
    print(f" Embeddings écrits : {updated}")
    print(f" Articles ignorés (non matchés) : {skipped}")

# ======================================================
# ENTRYPOINT
# ======================================================

if __name__ == "__main__":
    build_embeddings()
