"""
RAG orchestré avec LangChain + LangGraph.

    question ─► retrieve ─► grade ──(sources faibles)──► expand ─► retrieve
                              │
                              └─(sources suffisantes)─► enrich ─► generate

- retrieve : retriever LangChain (BaseRetriever) sur MongoDB + Sentence-BERT
- grade    : vérifie la pertinence des sources (score de similarité, sans appel au LLM)
- expand   : élargit la requête avec les concepts voisins du graphe de connaissances
- enrich   : ajoute au contexte les relations du graphe de connaissances entre les concepts des sources
- generate : chaîne LangChain  prompt | ChatOllama | parser  en streaming

Le LLM n'est appelé qu'une fois (generate) : sur CPU, chaque appel coûte 30 à 90 s.
"""

import itertools
import json
import queue
import threading
from collections import Counter
from typing import Any, Dict, List, Optional, TypedDict

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableConfig
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph

from .db import articles_col
from .rag import (KEEP_ALIVE, MAX_ANSWER_TOKENS, OLLAMA_MODEL, OLLAMA_URL, SYSTEM_PROMPT,
                  clean_year, format_source)
from .search import _ranked_articles, extract_keywords

MIN_RELEVANCE = 0.45      # en dessous, la recherche est élargie (une fois)
MAX_EXPANSIONS = 1
KG_RELATIONS_IN_PROMPT = 10


# ======================================================
# RETRIEVER LANGCHAIN
# ======================================================
class MongoSemanticRetriever(BaseRetriever):
    """Recherche sémantique (Sentence-BERT) sur les articles stockés dans MongoDB."""

    k: int = 5

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> List[Document]:
        docs = []
        for art, score in _ranked_articles(query)[: self.k]:
            abstract = art.get("abstract") if isinstance(art.get("abstract"), str) else ""
            docs.append(Document(
                page_content=f"{art.get('title', '')}. {abstract}",
                metadata={
                    "uid": str(art.get("_id")),
                    "title": art.get("title", ""),
                    "abstract": abstract,
                    "year": clean_year(art.get("year")),
                    "links": art.get("links") or {},
                    "score": float(score),
                    "keywords": extract_keywords(f"{art.get('title', '')} {abstract}"),
                },
            ))
        return docs


# ======================================================
# GRAPHE DE CONNAISSANCES (co-occurrence des concepts sur tout le corpus)
# ======================================================
class KnowledgeGraph:
    def __init__(self):
        self.freq: Counter = Counter()
        self.edges: Counter = Counter()
        self._built = False
        self._lock = threading.Lock()

    def build(self):
        with self._lock:
            if self._built:
                return self
            for art in articles_col.find({}, {"title": 1, "abstract": 1}):
                abstract = art.get("abstract") if isinstance(art.get("abstract"), str) else ""
                kws = sorted(set(extract_keywords(f"{art.get('title', '')} {abstract}")))
                self.freq.update(kws)
                for a, b in itertools.combinations(kws, 2):
                    self.edges[(a, b)] += 1
            self._built = True
            return self

    def stats(self):
        self.build()
        return {"concepts": len(self.freq), "relations": len(self.edges),
                "occurrences": sum(self.edges.values())}

    def relations_among(self, concepts, limit=KG_RELATIONS_IN_PROMPT):
        """Relations les plus fortes entre les concepts donnés."""
        self.build()
        concepts = set(concepts)
        rels = [(a, b, w) for (a, b), w in self.edges.items() if a in concepts and b in concepts]
        rels.sort(key=lambda r: r[2], reverse=True)
        return [{"source": a, "target": b, "weight": w} for a, b, w in rels[:limit]]

    def neighbors(self, concepts, n=3):
        """Concepts qui apparaissent le plus souvent avec les concepts donnés."""
        self.build()
        concepts = set(concepts)
        score = Counter()
        for (a, b), w in self.edges.items():
            if a in concepts and b not in concepts:
                score[b] += w
            elif b in concepts and a not in concepts:
                score[a] += w
        return [c for c, _ in score.most_common(n)]


knowledge_graph = KnowledgeGraph()


# ======================================================
# ÉTAT ET NŒUDS DU GRAPHE LANGGRAPH
# ======================================================
class RAGState(TypedDict, total=False):
    question: str
    query: str
    top_k: int
    documents: List[Document]
    attempts: int
    best_score: float
    added_concepts: List[str]
    kg_relations: List[Dict[str, Any]]
    answer: str


def _emit(config: RunnableConfig, event: dict):
    emit = (config or {}).get("configurable", {}).get("emit")
    if emit:
        emit(event)


def retrieve(state: RAGState, config: RunnableConfig) -> RAGState:
    retriever = MongoSemanticRetriever(k=state.get("top_k", 5))
    new_docs = retriever.invoke(state["query"])
    # après un élargissement : on fusionne avec les documents déjà trouvés
    merged = {d.metadata["uid"]: d for d in state.get("documents", [])}
    for d in new_docs:
        old = merged.get(d.metadata["uid"])
        if old is None or d.metadata["score"] > old.metadata["score"]:
            merged[d.metadata["uid"]] = d
    docs = sorted(merged.values(), key=lambda d: d.metadata["score"], reverse=True)[: state.get("top_k", 5)]
    _emit(config, {"type": "step", "node": "retrieve",
                   "detail": f"{len(docs)} articles récupérés"})
    return {"documents": docs}


def grade(state: RAGState, config: RunnableConfig) -> RAGState:
    best = max((d.metadata["score"] for d in state["documents"]), default=0.0)
    ok = best >= MIN_RELEVANCE
    _emit(config, {"type": "step", "node": "grade",
                   "detail": f"meilleur score {best:.2f} : {'suffisant' if ok else 'insuffisant'}"})
    return {"best_score": best}


def route_after_grade(state: RAGState) -> str:
    if state["best_score"] < MIN_RELEVANCE and state.get("attempts", 0) < MAX_EXPANSIONS:
        return "expand"
    return "enrich"


def expand(state: RAGState, config: RunnableConfig) -> RAGState:
    seeds = set(extract_keywords(state["question"]))
    for d in state["documents"]:
        seeds.update(d.metadata["keywords"])
    added = knowledge_graph.neighbors(seeds, n=3)
    _emit(config, {"type": "step", "node": "expand",
                   "detail": "requête élargie avec : " + (", ".join(added) or "aucun concept")})
    return {"query": f"{state['question']} {' '.join(added)}".strip(),
            "attempts": state.get("attempts", 0) + 1, "added_concepts": added}


def enrich(state: RAGState, config: RunnableConfig) -> RAGState:
    concepts = {k for d in state["documents"] for k in d.metadata["keywords"]}
    relations = knowledge_graph.relations_among(concepts)
    _emit(config, {"type": "step", "node": "enrich",
                   "detail": f"{len(relations)} relations du graphe de connaissances ajoutées au contexte"})
    # les sources (et les relations) sont envoyées à l'interface avant la génération
    sources = [{
        "id": i + 1,
        "title": d.metadata["title"],
        "abstract": d.metadata["abstract"],
        "year": d.metadata["year"],
        "links": d.metadata["links"],
        "score": d.metadata["score"],
        "keywords": d.metadata["keywords"],
    } for i, d in enumerate(state["documents"])]
    _emit(config, {"type": "sources", "sources": sources, "kg_relations": relations, "model": OLLAMA_MODEL})
    return {"kg_relations": relations}


PROMPT = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "Sources:\n\n{context}\n\n"
              "Knowledge graph (concepts that co-occur in the corpus, with number of articles):\n"
              "{kg_context}\n\nQuestion: {question}"),
])


def make_llm():
    return ChatOllama(model=OLLAMA_MODEL, base_url=OLLAMA_URL, temperature=0.2,
                      num_predict=MAX_ANSWER_TOKENS, keep_alive=KEEP_ALIVE)


def generate(state: RAGState, config: RunnableConfig) -> RAGState:
    _emit(config, {"type": "step", "node": "generate", "detail": f"{OLLAMA_MODEL} rédige la réponse"})
    chain = PROMPT | make_llm() | StrOutputParser()
    context = "\n\n".join(format_source(i + 1, d.metadata) for i, d in enumerate(state["documents"]))
    kg_context = "\n".join(f"- {r['source']} <-> {r['target']}: {r['weight']} articles"
                           for r in state.get("kg_relations", [])) or "- (none)"
    answer = ""
    for chunk in chain.stream({"context": context, "kg_context": kg_context,
                               "question": state["question"]}):
        answer += chunk
        _emit(config, {"type": "token", "text": chunk})
    return {"answer": answer}


def build_graph():
    g = StateGraph(RAGState)
    g.add_node("retrieve", retrieve)
    g.add_node("grade", grade)
    g.add_node("expand", expand)
    g.add_node("enrich", enrich)
    g.add_node("generate", generate)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "grade")
    g.add_conditional_edges("grade", route_after_grade, {"expand": "expand", "enrich": "enrich"})
    g.add_edge("expand", "retrieve")
    g.add_edge("enrich", "generate")
    g.add_edge("generate", END)
    return g.compile()


rag_graph = build_graph()


# ======================================================
# STREAMING VERS L'API (NDJSON, une ligne JSON par événement)
# ======================================================
def ask_stream(question: str, top_k: int = 5):
    """
    Exécute le graphe dans un thread et relaie ses événements :
      {"type": "step", "node": ..., "detail": ...}   (étapes de l'agent)
      {"type": "sources", "sources": [...], "kg_relations": [...]}
      {"type": "token", "text": "..."}               (répété)
      {"type": "done"}  ou  {"type": "error", "message": "..."}
    """
    events: "queue.Queue[Optional[dict]]" = queue.Queue()

    def run():
        try:
            rag_graph.invoke(
                {"question": question, "query": question, "top_k": top_k, "attempts": 0, "documents": []},
                config={"configurable": {"emit": events.put}},
            )
            events.put({"type": "done"})
        except Exception as e:  # Ollama injoignable, base vide…
            msg = str(e)
            if "connect" in msg.lower() or "refused" in msg.lower():
                msg = (f"Impossible de joindre Ollama ({OLLAMA_URL}). Lancez « ollama serve » "
                       f"et « ollama pull {OLLAMA_MODEL} ». Détail : {e}")
            events.put({"type": "error", "message": msg})
        finally:
            events.put(None)

    threading.Thread(target=run, daemon=True).start()
    while True:
        ev = events.get()
        if ev is None:
            break
        yield json.dumps(ev, ensure_ascii=False) + "\n"
