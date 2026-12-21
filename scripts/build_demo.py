"""
Construit la démo statique GitHub Pages dans docs/ (servie par GitHub depuis main /docs).

Prérequis : MongoDB avec les articles et leurs embeddings (voir README).
Optionnel  : docs/assets/answers.json, généré par scripts/precompute_answers.py.

    python scripts/build_demo.py           # export des articles + pages
    python scripts/build_demo.py --pages   # pages seulement (après une modification de l'interface)
"""
import json
import math
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FRONT = ROOT / "src" / "frontend"
DOCS = ROOT / "docs"
ASSETS = DOCS / "assets"
MAX_ABSTRACT = 2000


def clean_year(y):
    if isinstance(y, (int, float)) and not (isinstance(y, float) and math.isnan(y)):
        return int(y)
    return None


def export_articles():
    from src.backend.db import articles_col           # import ici : charge MongoDB et le modèle
    from src.backend.search import extract_keywords

    rows = []
    for a in articles_col.find({"embedding.0": {"$exists": True}},
                               {"title": 1, "abstract": 1, "year": 1, "links": 1, "embedding": 1}):
        abstract = a.get("abstract") or ""
        if not isinstance(abstract, str):
            abstract = ""
        rows.append({
            "title": a.get("title", ""),
            "abstract": abstract[:MAX_ABSTRACT],
            "year": clean_year(a.get("year")),
            "links": a.get("links") or {},
            "keywords": extract_keywords(f"{a.get('title', '')} {abstract}"),
            "embedding": [round(float(x), 4) for x in a["embedding"]],
        })
    if not rows:
        sys.exit("Aucun article avec embedding dans MongoDB : lancez d'abord la construction de la base.")
    data = {"model": "all-MiniLM-L6-v2", "dim": len(rows[0]["embedding"]), "articles": rows}
    out = ASSETS / "articles.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(rows)} articles → {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} Mo)")


def build_pages():
    html = (FRONT / "index.html").read_text(encoding="utf-8")
    marker = "  <script>\n    // En local"
    assert marker in html, "marqueur du script principal introuvable dans index.html"
    html = html.replace(marker, '  <script src="demo.js"></script>\n' + marker, 1)
    (DOCS / "index.html").write_text(html, encoding="utf-8")

    shutil.copy(FRONT / "demo.js", DOCS / "demo.js")
    shutil.copy(FRONT / "xr.html", DOCS / "xr.html")
    graph = FRONT / "graph.json"
    if graph.exists():
        shutil.copy(graph, DOCS / "graph.json")
    else:
        print("Attention : src/frontend/graph.json absent (lancez build_graph) → vue 3D vide")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    print("Pages copiées → docs/index.html, docs/xr.html, docs/demo.js")


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    if "--pages" not in sys.argv:
        export_articles()
    build_pages()
    if not (ASSETS / "answers.json").exists():
        print("Attention : docs/assets/answers.json absent → lancez scripts/precompute_answers.py")
    print("Démo prête. Test local : cd docs && python -m http.server 8080")


if __name__ == "__main__":
    main()
