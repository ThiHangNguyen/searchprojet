import itertools
import numpy as np
import networkx as nx
import matplotlib.pyplot as plt
from collections import Counter
import re

from pymongo import MongoClient
from matplotlib.patches import FancyArrowPatch
import matplotlib.colors as mcolors
import community as community_louvain

# ======================================================
# CONFIG MONGODB
# ======================================================
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "iarv_db"
COLLECTION_NAME = "articles"

# ======================================================
# KEYWORDS (issus des requêtes plateformes)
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

MIN_FREQ = 5
MIN_EDGE_WEIGHT = 2
TEXT_LEVELS = 7

# ======================================================
# UTILS
# ======================================================
def extract_keywords(text):
    if not isinstance(text, str):
        return []
    text = text.lower()
    found = set()
    for concept, variants in SEARCH_KEYWORDS.items():
        for v in variants:
            if re.search(r"\b" + re.escape(v) + r"\b", text):
                found.add(concept)
                break
    return list(found)


def quantize(values, n=7):
    return np.quantile(values, np.linspace(0, 1, n + 1))


def mix_colors(c1, c2):
    c1 = np.array(mcolors.to_rgb(c1))
    c2 = np.array(mcolors.to_rgb(c2))
    return (c1 + c2) / 2


# ======================================================
# LOAD DATA FROM MONGODB
# ======================================================
client = MongoClient(MONGO_URI)
collection = client[DB_NAME][COLLECTION_NAME]

cursor = collection.find(
    {"abstract": {"$ne": None}},
    {"_id": 0, "title": 1, "abstract": 1}
)

articles = list(cursor)
print(f"Articles chargés depuis MongoDB : {len(articles)}")

if not articles:
    raise RuntimeError(" Aucun article trouvé")

# ======================================================
# BUILD CO-OCCURRENCE
# ======================================================
freq = Counter()
cooc = Counter()

for art in articles:
    text = f"{art.get('title','')} {art.get('abstract','')}"
    kws = extract_keywords(text)

    for k in kws:
        freq[k] += 1

    for k1, k2 in itertools.combinations(sorted(kws), 2):
        cooc[(k1, k2)] += 1

# ======================================================
# GRAPH
# ======================================================
G = nx.Graph()

# Nodes
for k, f in freq.items():
    if f >= MIN_FREQ:
        G.add_node(k, frequency=f)

# Edges (normalized like VOSviewer – simplified)
for (k1, k2), c in cooc.items():
    if k1 in G.nodes and k2 in G.nodes and c >= MIN_EDGE_WEIGHT:
        norm_weight = c / (freq[k1] * freq[k2])
        G.add_edge(k1, k2, weight=norm_weight, raw=c)

# ======================================================
# CLUSTERING (Louvain)
# ======================================================
partition = community_louvain.best_partition(G)
clusters = {}
for node, cid in partition.items():
    clusters.setdefault(cid, []).append(node)
for cid, nodes in sorted(clusters.items(), key=lambda x: len(x[1]), reverse=True):
    print(f"\n Cluster {cid} — {len(nodes)} mots-clés")

    # Trier les mots du cluster par fréquence
    nodes_sorted = sorted(
        nodes,
        key=lambda n: G.nodes[n]["frequency"],
        reverse=True
    )

    for n in nodes_sorted:
        freq = G.nodes[n]["frequency"]
        print(f"   • {n:<25} | fréquence = {freq}")
        
palette = list(mcolors.TABLEAU_COLORS.values())
node_colors = {
    n: palette[partition[n] % len(palette)]
    for n in G.nodes
}

# ======================================================
# VISUAL SCALE
# ======================================================
node_freqs = [G.nodes[n]["frequency"] for n in G.nodes]
bins = quantize(node_freqs, TEXT_LEVELS)

def node_size(f):
    for i in range(len(bins) - 1):
        if bins[i] <= f <= bins[i + 1]:
            return 200 + i * 90
    return 200

def font_size(f):
    for i in range(len(bins) - 1):
        if bins[i] <= f <= bins[i + 1]:
            return 8 + i * 1.2
    return 8

# ======================================================
# LAYOUT
# ======================================================
pos = nx.spring_layout(G, k=1.8, iterations=400, seed=42)

# Push hubs outward (VOS-like)
max_freq = max(G.nodes[n]["frequency"] for n in G.nodes)
for n in G.nodes:
    pos[n] *= (1 + 0.5 * G.nodes[n]["frequency"] / max_freq)

# ======================================================
# DRAW
# ======================================================
fig, ax = plt.subplots(figsize=(16, 16))

# Edges (curved, weighted)
for u, v, d in G.edges(data=True):
    rad = np.clip(d["raw"] * 0.08, 0.15, 0.6)
    sign = -1 if hash(u) % 2 == 0 else 1

    edge = FancyArrowPatch(
        pos[u], pos[v],
        connectionstyle=f"arc3,rad={sign * rad}",
        linewidth=0.5 + d["raw"] * 0.15,
        color=mix_colors(node_colors[u], node_colors[v]),
        alpha=0.35,
        arrowstyle="-",
        zorder=1
    )
    ax.add_patch(edge)

# Nodes
for n in G.nodes:
    ax.scatter(
        pos[n][0], pos[n][1],
        s=node_size(G.nodes[n]["frequency"]),
        c=[node_colors[n]],
        alpha=0.95,
        zorder=2
    )

# Labels
for n in G.nodes:
    ax.text(
        pos[n][0], pos[n][1],
        n,
        fontsize=font_size(G.nodes[n]["frequency"]),
        ha="center", va="center",
        zorder=3
    )

ax.set_title("Keyword co-occurrence network (AI–XR)", fontsize=16)
ax.axis("off")
plt.tight_layout()
plt.show()
