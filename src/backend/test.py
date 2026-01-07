#!/usr/bin/env python3
# =========================================================
# Backend Knowledge Graph – LLM local (Ollama + Mistral)
# =========================================================

import subprocess
import json
import networkx as nx
import matplotlib.pyplot as plt
from typing import List, Dict

# =========================================================
# CONFIG
# =========================================================

LLM_MODEL = "mistral:instruct"

ENTITIES = [
    "chat",
    "chien",
    "jardin",
    "avion"
]

SENTENCES = [
    "Le chat et le chien jouent ensemble dans le jardin.",
    "L'avion survole le jardin.",
    "Le chien regarde l'avion.",
    "Le chat dort."
]

# =========================================================
# LLM CALL (OLLAMA)
# =========================================================

def call_llm(prompt: str) -> str:
    """
    Call local LLM via Ollama
    """
    result = subprocess.run(
        ["ollama", "run", LLM_MODEL],
        input=prompt,
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    return result.stdout.strip()


# =========================================================
# RELATION EXTRACTION
# =========================================================

def extract_relations(sentence: str, entities: List[str]) -> List[Dict]:
    """
    Extract (a, r, b) triples from a sentence using LLM
    """

    prompt = f"""
You are an information extraction system.

Extract semantic relations as triples (a, r, b).

Rules:
- a and b MUST be in the provided list
- r must be short and explicit (verb or noun phrase)
- Do NOT invent entities
- If no relation exists, return an empty list
- Output JSON only

Entities:
{entities}

Sentence:
"{sentence}"
"""

    output = call_llm(prompt)

    try:
        triples = json.loads(output)
        if isinstance(triples, list):
            return triples
        return []
    except json.JSONDecodeError:
        return []


# =========================================================
# VALIDATION
# =========================================================

def validate_triples(triples: List[Dict], entities: List[str]) -> List[Dict]:
    """
    Basic validation to avoid hallucinations
    """
    valid = []

    for t in triples:
        if (
            isinstance(t, dict)
            and "a" in t and "r" in t and "b" in t
            and t["a"] in entities
            and t["b"] in entities
            and len(t["r"]) >= 3
        ):
            valid.append(t)

    return valid


# =========================================================
# GRAPH BUILDING
# =========================================================

def build_graph(triples: List[Dict]) -> nx.DiGraph:
    G = nx.DiGraph()

    for t in triples:
        G.add_edge(t["a"], t["b"], label=t["r"])

    return G


def draw_graph(G: nx.DiGraph):
    pos = nx.spring_layout(G, seed=42)

    plt.figure(figsize=(8, 6))
    nx.draw(
        G,
        pos,
        with_labels=True,
        node_size=3000,
        node_color="#E6E6FA",
        font_size=10
    )

    edge_labels = nx.get_edge_attributes(G, "label")
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels)

    plt.title("Knowledge Graph (LLM Local)")
    plt.show()


# =========================================================
# MAIN PIPELINE
# =========================================================

def main():
    all_triples = []

    print("🔍 Extracting relations...\n")

    for sentence in SENTENCES:
        print(f"Sentence: {sentence}")
        triples = extract_relations(sentence, ENTITIES)
        triples = validate_triples(triples, ENTITIES)

        for t in triples:
            print(f"  ✔ ({t['a']}, {t['r']}, {t['b']})")

        all_triples.extend(triples)

    if not all_triples:
        print("\n⚠️ No relations found.")
        return

    print("\n📊 Building graph...")
    G = build_graph(all_triples)
    draw_graph(G)


# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":
    main()
