"""
Génère à l'avance les réponses RAG des questions d'exemple de la démo GitHub Pages.
Nécessite l'API locale lancée (uvicorn src.backend.main:app --port 8000) et Ollama.

    python scripts/precompute_answers.py
"""
import json
import sys
import time
from pathlib import Path

import requests

API = "http://127.0.0.1:8000"
OUT = Path("docs/assets/answers.json")

QUESTIONS = [
    "How is AI used in VR medical training?",
    "Quels sont les usages du deep learning en réalité augmentée ?",
    "What are the challenges of AI in the metaverse?",
    "How can computer vision improve augmented reality applications?",
    "Comment l'IA personnalise-t-elle l'apprentissage en réalité virtuelle ?",
    "How are digital twins combined with machine learning and XR?",
    "What role does AI play in robotics with mixed reality?",
    "Quels sont les risques éthiques de l'IA dans les environnements immersifs ?",
]


def ask(question, top_k=5):
    events, answer, model = [], "", ""   # events : étapes LangGraph + sources, rejoués par la démo
    with requests.post(f"{API}/ask", json={"question": question, "top_k": top_k},
                       stream=True, timeout=600) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            ev = json.loads(line)
            if ev["type"] in ("step", "sources"):
                events.append(ev)
                model = ev.get("model", model)
            elif ev["type"] == "token":
                answer += ev["text"]
            elif ev["type"] == "error":
                raise RuntimeError(ev["message"])
    return {"question": question, "model": model, "answer": answer.strip(), "events": events}


def main():
    results = []
    for i, q in enumerate(QUESTIONS, 1):
        t0 = time.time()
        res = ask(q)
        res["seconds"] = round(time.time() - t0, 1)
        results.append(res)
        print(f"[{i}/{len(QUESTIONS)}] {res['seconds']} s — {q}", flush=True)
        time.sleep(13)  # respecte la limite de 5 questions / minute de l'API
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK : {OUT} ({len(results)} réponses)")


if __name__ == "__main__":
    sys.exit(main())
