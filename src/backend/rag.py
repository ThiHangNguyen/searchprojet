"""
RAG (Retrieval-Augmented Generation) local :
1) Retrieval   : recherche sémantique des articles les plus proches (Sentence-BERT + MongoDB)
2) Augmentation: les articles sont insérés dans le prompt comme sources numérotées
3) Generation  : un LLM local (Ollama) rédige la réponse en citant les sources [n]
"""

import json
import os

import requests

from .search import extract_keywords, semantic_search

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
Rules:
- Start with one short sentence answering the question.
- Then give 3 to 5 bullet points starting with "- ".
- EVERY bullet point MUST end with the number(s) of the source(s) it comes from, \
in square brackets, e.g. [1] or [2][4].
- Never cite a source number that is not in the list.
- If the sources do not contain the answer, say so clearly.
- Answer in the same language as the question."""


# ======================================================
# PROMPT
# ======================================================
def _format_source(i, art):
    abstract = (art.get("abstract") or "").strip()
    if len(abstract) > MAX_ABSTRACT_CHARS:
        abstract = abstract[:MAX_ABSTRACT_CHARS].rsplit(" ", 1)[0] + "…"
    year = art.get("year")
    year = f" ({int(year)})" if isinstance(year, (int, float)) and year == year else ""
    return f"[{i}] {art.get('title', '')}{year}\n{abstract or 'No abstract available.'}"


def build_messages(question, sources):
    context = "\n\n".join(_format_source(i + 1, s) for i, s in enumerate(sources))
    user = f"Sources:\n\n{context}\n\nQuestion: {question}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _clean_source(i, art):
    year = art.get("year")
    return {
        "id": i + 1,
        "title": art.get("title", ""),
        "abstract": art.get("abstract") or "",
        "year": int(year) if isinstance(year, (int, float)) and year == year else None,
        "links": art.get("links") or {},
        "score": art.get("score", 0.0),
        # concepts IA/XR présents dans l'article (pour le graphe de l'interface)
        "keywords": extract_keywords(f"{art.get('title', '')} {art.get('abstract') or ''}"),
    }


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


def ask_stream(question, top_k=5):
    """
    Générateur NDJSON (une ligne JSON par événement) :
      {"type": "sources", "sources": [...]}
      {"type": "token", "text": "..."}       (répété)
      {"type": "done"}  ou  {"type": "error", "message": "..."}
    """
    sources = [_clean_source(i, a) for i, a in enumerate(semantic_search(question, top_k=top_k))]
    yield json.dumps({"type": "sources", "sources": sources, "model": OLLAMA_MODEL}) + "\n"

    if not sources:
        yield json.dumps({"type": "error", "message": "Aucun article dans la base."}) + "\n"
        return

    payload = {
        "model": OLLAMA_MODEL,
        "messages": build_messages(question, sources),
        "stream": True,
        "keep_alive": KEEP_ALIVE,
        "options": {"temperature": 0.2, "num_predict": MAX_ANSWER_TOKENS},
    }

    try:
        with requests.post(f"{OLLAMA_URL}/api/chat", json=payload, stream=True, timeout=300) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                text = chunk.get("message", {}).get("content", "")
                if text:
                    yield json.dumps({"type": "token", "text": text}) + "\n"
                if chunk.get("done"):
                    break
    except requests.RequestException as e:
        msg = (
            f"Impossible de joindre Ollama ({OLLAMA_URL}). "
            f"Lancez « ollama serve » et « ollama pull {OLLAMA_MODEL} ». Détail : {e}"
        )
        yield json.dumps({"type": "error", "message": msg}) + "\n"
        return

    yield json.dumps({"type": "done"}) + "\n"
