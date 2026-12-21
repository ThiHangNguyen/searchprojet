"""
Configuration et utilitaires du RAG (LLM local via Ollama).
Le pipeline lui-même (LangChain + LangGraph) est dans rag_graph.py.
"""

import os

import requests

# ======================================================
# CONFIG
# ======================================================
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
MAX_ABSTRACT_CHARS = 600   # prompt court = génération plus rapide sur CPU
MAX_ANSWER_TOKENS = 400
KEEP_ALIVE = "30m"         # garde le modèle en mémoire entre deux questions

SYSTEM_PROMPT = """You are a research assistant specialised in Artificial Intelligence \
and Extended Reality (VR / AR / MR).
Answer the user's question using ONLY the numbered sources provided.
The knowledge-graph relations show which concepts often appear together in the whole corpus:
use them to connect ideas, but never cite them as sources.
Rules:
- Start with one short sentence answering the question.
- Then give 3 to 5 bullet points starting with "- ".
- EVERY bullet point MUST end with the number(s) of the source(s) it comes from, \
in square brackets, e.g. [1] or [2][4].
- Never cite a source number that is not in the list.
- If the sources do not contain the answer, say so clearly.
- Answer in the same language as the question."""


# ======================================================
# FORMATAGE DES SOURCES
# ======================================================
def clean_year(year):
    return int(year) if isinstance(year, (int, float)) and year == year else None


def format_source(i, meta):
    """Source numérotée telle qu'elle est insérée dans le prompt."""
    abstract = (meta.get("abstract") or "").strip()
    if len(abstract) > MAX_ABSTRACT_CHARS:
        abstract = abstract[:MAX_ABSTRACT_CHARS].rsplit(" ", 1)[0] + "…"
    year = meta.get("year")
    year = f" ({year})" if year else ""
    return f"[{i}] {meta.get('title', '')}{year}\n{abstract or 'No abstract available.'}"


# ======================================================
# OLLAMA
# ======================================================
def ollama_status():
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        r.raise_for_status()
        models = [m["name"] for m in r.json().get("models", [])]
        return {"online": True, "model": OLLAMA_MODEL, "model_ready": OLLAMA_MODEL in models}
    except requests.RequestException:
        return {"online": False, "model": OLLAMA_MODEL, "model_ready": False}


def warmup():
    """Charge le modèle en mémoire pour que la première question soit rapide."""
    try:
        requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": "", "keep_alive": KEEP_ALIVE},
            timeout=120,
        )
        print(f"LLM {OLLAMA_MODEL} chargé en mémoire")
    except requests.RequestException:
        print(f"Ollama injoignable ({OLLAMA_URL}) : le mode Question (RAG) ne fonctionnera pas")
