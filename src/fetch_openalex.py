import os
import requests
import pandas as pd
import time
import re
import argparse
import json

BASE_URL = "https://api.openalex.org/works"
PER_PAGE = 200

QUERY = (
    "extended reality virtual reality augmented reality mixed reality "
    "artificial intelligence machine learning deep learning"
)

HEADERS = {
    "User-Agent": "IARV-Student-Project (hang.nguyen@polytech.fr)"
}

# ----------------------------------------
# Reconstruct abstract
# ----------------------------------------
def reconstruct_abstract(inverted_index):
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""

    words = {}
    for word, positions in inverted_index.items():
        for pos in positions:
            words[pos] = word

    return " ".join(words[i] for i in sorted(words))


def clean_text(text):
    if not text:
        return ""
    text = text.replace("…", " ").replace("...", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# ----------------------------------------
# Fetch OpenAlex API
# ----------------------------------------
def fetch_openalex(query, max_results):
    results = []
    page = 1
    api_key = os.getenv("OPENALEX_API_KEY")  # optionnelle, https://openalex.org/settings/api

    while len(results) < max_results:
        # Pagination par numéro de page : sans clé API, OpenAlex refuse
        # la pagination par cursor (401), mais accepte "page" (max 10 000 résultats).
        params = {
            "search": query,
            "per-page": PER_PAGE,
            "page": page
        }
        if api_key:
            params["api_key"] = api_key

        r = requests.get(BASE_URL, params=params, headers=HEADERS, timeout=30)
        r.raise_for_status()
        data = r.json()

        works = data.get("results", [])
        if not works:
            break

        for work in works:
            results.append(work)
            if len(results) >= max_results:
                break

        page += 1

        print(f"📄 Récupéré : {len(results)} articles...")
        time.sleep(1)

    return results


# ----------------------------------------
# Convert to dataframe
# ----------------------------------------
def convert_to_df(works):
    rows = []

    for w in works:
        authors = [
            a["author"]["display_name"]
            for a in w.get("authorships", [])
            if a.get("author")
        ]

        inverted = w.get("abstract_inverted_index")
        abstract = reconstruct_abstract(inverted)
        abstract = clean_text(abstract)

        rows.append({
            "title": clean_text(w.get("title", "")),
            "abstract": abstract,
            "authors": ", ".join(authors),
            "year": w.get("publication_year"),
            "citations": w.get("cited_by_count", 0),
            "doi": w.get("doi"),
            "openalex_id": w.get("id"),
            "source": "OpenAlex"
        })

    return pd.DataFrame(rows)


# ----------------------------------------
# MAIN
# ----------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max", type=int, default=500, help="Nombre maximum d'articles")
    parser.add_argument("--out", type=str, default="data/openalex_results.csv")
    args = parser.parse_args()

    print(f"🔍 Fetching OpenAlex… target={args.max}")

    works = fetch_openalex(QUERY, args.max)
    df = convert_to_df(works)

    df.to_csv(args.out, index=False, encoding="utf-8")
    print(f"✔️ CSV enregistré : {args.out}")

    json_out = args.out.replace(".csv", ".json")
    df.to_json(json_out, orient="records", indent=2, force_ascii=False)
    print(f"✔️ JSON enregistré : {json_out}")

    print("🎉 Done.")
