# AI–XR Explorer

**Posez une question sur l'IA et la réalité virtuelle : l'outil lit des centaines d'articles
scientifiques à votre place et vous répond, en citant ses sources.**

### ▶ [Essayer la démo en ligne](https://thihangnguyen.github.io/searchprojet/), sans rien installer

<!-- Démo : ajouter docs/demo.gif puis retirer ce commentaire
![Démo](docs/demo.gif)
-->

## En bref

Des milliers d'articles parlent de l'intelligence artificielle appliquée à la réalité virtuelle
ou augmentée. Impossible de tout lire. AI–XR Explorer :

1. **rassemble** automatiquement les articles publiés sur le sujet ;
2. **retrouve** ceux qui correspondent à votre question, même avec d'autres mots que les vôtres ;
3. **rédige** une réponse courte, où chaque idée renvoie à l'article d'où elle vient.

Tout fonctionne **sur votre ordinateur** : aucune donnée n'est envoyée sur internet.

## Ce qu'on peut faire

| | |
|---|---|
| **Poser une question** | Une réponse rédigée, avec ses sources. Le graphe montre quels articles ont réellement servi. |
| **Chercher des articles** | Les articles les plus proches de votre sujet, classés par pertinence. |
| **Explorer les thèmes** | La carte des notions qui reviennent ensemble (ex. *formation chirurgicale* ↔ *simulation* ↔ *VR*). |
| **Vue 3D** | Tous les articles dans l'espace, à parcourir avec un casque de réalité virtuelle. |

![Question avec réponse sourcée](docs/question-rag.png)

<details>
<summary>Plus de captures</summary>

![Recherche d'articles](docs/articles.png)
![Thèmes liés](docs/keywords.png)

</details>

## Historique du projet

- **Janvier 2026** : projet initial terminé par [ThiHangNguyen](https://github.com/ThiHangNguyen) :
  collecte des articles (Google Scholar, OpenAlex, IEEE), filtrage, base MongoDB,
  recherche sémantique et vue 3D.
- **Décembre 2026** : améliorations réalisées avec l'aide de Claude (Anthropic) :
  réponses générées par IA avec sources (agent RAG LangChain + LangGraph, LLM local),
  graphe de connaissances utilisé dans le contexte du modèle, nouvelle interface et mise en ligne.

---

# Pour les développeurs

> Mise en ligne sur un serveur (Oracle Cloud gratuit) : voir **[DEPLOY.md](DEPLOY.md)**.

> **Démo GitHub Pages** (`docs/`) : version statique, sans serveur. La recherche sémantique
> tourne dans le navigateur (transformers.js) et les réponses du LLM sont pré-générées pour
> les questions d'exemple. Pour la régénérer (API locale lancée) :
> `python scripts/precompute_answers.py` puis `python scripts/build_demo.py`.

## Architecture

```
OpenAlex / Scholar / IEEE ──► CSV ──► filter.py ──► articles.json ──► MongoDB
                                                                        │
                                          embeddings.py (all-MiniLM-L6-v2)
                                                                        ▼
  index.html ◄──► FastAPI ── /search, /keyword-relations ── similarité cosinus
                     │
                     └──── /ask : agent RAG LangGraph (ci-dessous)
```

### Agent RAG (LangChain + LangGraph)

```
question ─► retrieve ─► grade ──(sources faibles)──► expand ─► retrieve   (une fois au plus)
                          │
                          └──(sources suffisantes)──► enrich ─► generate ─► réponse en streaming
```

| Nœud | Rôle |
|---|---|
| `retrieve` | Retriever LangChain (`BaseRetriever`) : recherche sémantique Sentence-BERT sur MongoDB |
| `grade` | Vérifie la pertinence des sources (score de similarité ≥ 0,45), sans appel au LLM |
| `expand` | Si les sources sont faibles : élargit la requête avec les concepts voisins du graphe de connaissances |
| `enrich` | Ajoute au contexte les relations du graphe de connaissances entre les concepts des sources |
| `generate` | Chaîne LangChain `ChatPromptTemplate │ ChatOllama │ StrOutputParser`, réponse qui cite les sources [n] |

Le **graphe de connaissances** relie les 19 concepts IA / XR détectés dans le corpus :
153 relations de co-occurrence (2 769 co-occurrences au total sur 360 articles).
Le LLM n'est appelé qu'une seule fois par question : sur CPU, chaque appel coûte 30 à 90 s.

| Fichier | Rôle |
|---|---|
| `src/fetch_openalex.py`, `fetch_scholar.py`, `fetch_ieeexplore.py` | Collecte des articles |
| `src/filter.py` | Filtrage IA + XR, fusion et dédoublonnage → `data/articles.json` |
| `src/importBD.py` | Import dans MongoDB |
| `src/backend/embeddings.py` | Embeddings Sentence-BERT stockés dans MongoDB |
| `src/backend/search.py` | Recherche sémantique et graphes de mots-clés |
| `src/backend/rag_graph.py` | Agent RAG : retriever LangChain, graphe de connaissances, graphe LangGraph, streaming |
| `src/backend/rag.py` | Configuration du LLM (Ollama), prompt système, état du modèle |
| `src/backend/main.py` | API FastAPI |
| `src/backend/build_graph.py` | Projection UMAP 3D → `src/frontend/graph.json` |
| `src/frontend/index.html`, `xr.html` | Interface web et vue 3D |

## Prérequis

- Python 3.9 ou plus
- [MongoDB](https://www.mongodb.com/try/download/community) sur `localhost:27017`
- [Ollama](https://ollama.com/download) puis `ollama pull qwen2.5:3b`

## Installation

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1          # Linux/Mac : source venv/bin/activate
pip install -r requirements.txt
mkdir data
```

## Construire la base (une seule fois)

```powershell
python src/fetch_openalex.py --max 1000     # sans clé (OPENALEX_API_KEY optionnelle)
python src/filter.py                        # → data/articles.json
python src/importBD.py                      # → MongoDB
python -m src.backend.embeddings            # embeddings
python -m src.backend.build_graph           # graphe 3D pour xr.html
```

Optionnel : `SERPAPI_KEY` pour `fetch_scholar.py`, `src/cookies_ieee.json` pour `fetch_ieeexplore.py`.

## Lancer

Trois terminaux :

```powershell
# 1. MongoDB (si pas installé en service)
mongod --dbpath <dossier-de-données>

# 2. API  (Ollama doit tourner : il démarre normalement tout seul après installation)
python -m uvicorn src.backend.main:app --port 8000

# 3. Interface
cd src/frontend
python -m http.server 5500
```

Ouvrir **http://127.0.0.1:5500/index.html** (et `xr.html` pour la vue 3D).
Documentation de l'API : http://127.0.0.1:8000/docs

## Configuration

| Variable | Défaut | Rôle |
|---|---|---|
| `MONGO_URI` | `mongodb://localhost:27017/` | MongoDB (`mongodb://mongodb:27017/` dans Docker) |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Serveur Ollama |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Modèle de génération (ex. `mistral`, `llama3.2:3b`) |
| `OPENALEX_API_KEY` | — | Clé OpenAlex (pagination plus large) |
| `SERPAPI_KEY` | — | Clé SerpAPI pour Google Scholar |

Sur un PC sans GPU, une réponse RAG prend environ 30 à 90 s avec `qwen2.5:3b`.
Pour des réponses plus rapides, installez un modèle plus léger dans votre environnement :

```powershell
ollama pull qwen2.5:1.5b
$env:OLLAMA_MODEL="qwen2.5:1.5b"      # Linux/Mac : export OLLAMA_MODEL=qwen2.5:1.5b
python -m uvicorn src.backend.main:app --port 8000
```

Avec une carte graphique, un modèle plus grand (ex. `qwen2.5:7b`, `mistral`) donne de meilleures réponses.
