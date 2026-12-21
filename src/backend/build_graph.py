import json
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from umap import UMAP
from src.backend.db import articles_col
from src.backend.search import extract_keywords

# =========================
# CONFIG
# =========================
SIM_THRESHOLD = 0.75        # seuil de similarité
MAX_EDGES_PER_NODE = 5     # pour éviter un graphe trop dense
OUTPUT_FILE = "src/frontend/graph.json"

# =========================
# LOAD DATA
# =========================
articles = list(
    articles_col.find(
        {"embedding": {"$exists": True}},
        {"title": 1, "year": 1, "abstract": 1, "links": 1, "embedding": 1}
    )
)

print(f"📄 Articles chargés : {len(articles)}")

embeddings = np.array([a["embedding"] for a in articles])

# =========================
# 3D PROJECTION
# =========================
umap = UMAP(n_components=3, random_state=42)
coords = umap.fit_transform(embeddings)

# =========================
# NODES
# =========================
nodes = []
for i, art in enumerate(articles):
    abstract = art.get("abstract") if isinstance(art.get("abstract"), str) else ""
    year = art.get("year")
    nodes.append({
        "id": str(art["_id"]),
        "title": art["title"],
        "year": int(year) if isinstance(year, (int, float)) and year == year else None,
        "links": art.get("links") or {},
        "keywords": extract_keywords(f"{art['title']} {abstract}"),
        "x": float(coords[i][0]),
        "y": float(coords[i][1]),
        "z": float(coords[i][2])
    })

# =========================
# EDGES (similarity)
# =========================
sim = cosine_similarity(embeddings)
edges = []

for i in range(len(articles)):
    sims = list(enumerate(sim[i]))
    sims = sorted(sims, key=lambda x: x[1], reverse=True)

    count = 0
    for j, score in sims[1:]:
        if score < SIM_THRESHOLD:
            break
        edges.append({
            "source": nodes[i]["id"],
            "target": nodes[j]["id"],
            "weight": float(score)
        })
        count += 1
        if count >= MAX_EDGES_PER_NODE:
            break

# =========================
# EXPORT
# =========================
graph = {
    "nodes": nodes,
    "edges": edges
}

with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    json.dump(graph, f, indent=2)

print(f"✅ Graphe exporté : {OUTPUT_FILE}")
print(f"🔵 Nodes : {len(nodes)} | 🔗 Edges : {len(edges)}")
