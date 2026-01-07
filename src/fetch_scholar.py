import os
import time
import re
from datetime import datetime, timedelta
import pandas as pd
from serpapi import GoogleSearch

# ======================================================
# CONFIG
# ======================================================

SERPAPI_KEY = os.getenv("SERPAPI_KEY")
if not SERPAPI_KEY:
    raise RuntimeError("❌ SERPAPI_KEY manquante")

DATA_DIR = "./data"
OUTPUT_FILE = os.path.join(DATA_DIR, "scholar_results.csv")
LAST_RUN_FILE = os.path.join(DATA_DIR, "last_run.txt")

DAYS_INTERVAL = 15
MAX_RESULTS = 500

QUERY = (
    '("extended reality" OR XR OR "virtual reality" OR "augmented reality" OR "mixed reality") '
    '("artificial intelligence" OR "machine learning" OR "deep learning") '
    '(objectives OR applications OR use-case OR purpose OR benefits OR tasks)'
)

# ======================================================
# UTILS
# ======================================================

def should_run():
    if not os.path.exists(LAST_RUN_FILE):
        return True

    with open(LAST_RUN_FILE, "r") as f:
        last_run = datetime.fromisoformat(f.read().strip())

    return datetime.now() - last_run >= timedelta(days=DAYS_INTERVAL)


def update_last_run():
    with open(LAST_RUN_FILE, "w") as f:
        f.write(datetime.now().isoformat())


def extract_year_from_scholar(result):
    """
    Extraction robuste de l'année depuis un résultat Google Scholar (SerpAPI).
    """
    # 1) Champ explicite
    year = result.get("publication_info", {}).get("year")
    if year:
        try:
            y = int(year)
            if 1900 <= y <= 2100:
                return y
        except:
            pass

    # 2) Chercher dans summary / snippet
    candidates = [
        result.get("publication_info", {}).get("summary", ""),
        result.get("snippet", ""),
    ]

    for text in candidates:
        if isinstance(text, str):
            m = re.search(r"(19|20)\d{2}", text)
            if m:
                return int(m.group())

    return None


def fetch_scholar_results(query, num_results):
    print(f"🔍 Fetch Google Scholar via SerpAPI ({num_results} résultats max)")
    results = []
    start = 0

    while len(results) < num_results:
        params = {
            "engine": "google_scholar",
            "q": query,
            "hl": "en",
            "num": 20,
            "start": start,
            "api_key": SERPAPI_KEY
        }

        search = GoogleSearch(params)
        data = search.get_dict()

        organic = data.get("organic_results", [])
        if not organic:
            print("⚠️ Plus de résultats disponibles")
            break

        results.extend(organic)
        start += 20

        print(f"📄 {len(results)} résultats récupérés…")
        time.sleep(2)  # respect API

    return results[:num_results]


def convert_to_df(results):
    clean = []

    for r in results:
        # -------- AUTHORS --------
        raw_authors = r.get("publication_info", {}).get("authors", [])
        authors = ""

        if isinstance(raw_authors, list):
            if all(isinstance(a, str) for a in raw_authors):
                authors = ", ".join(raw_authors)
            elif all(isinstance(a, dict) for a in raw_authors):
                authors = ", ".join(a.get("name", "") for a in raw_authors)

        year = extract_year_from_scholar(r)

        clean.append({
            "title": r.get("title", ""),
            "authors": authors,
            "year": year,
            "abstract": r.get("snippet", ""),
            "link": r.get("link", ""),
            "citations": r.get("inline_links", {}).get("cited_by", {}).get("total", 0),
            "source": "Scholar",
            "fetched_at": datetime.now().isoformat()
        })

    return pd.DataFrame(clean)

# ======================================================
# MAIN
# ======================================================

if __name__ == "__main__":

    print("🚀 Lancement fetch_scholar")

    if not should_run():
        print("⏳ Moins de 15 jours depuis la dernière collecte → skip")
        exit(0)

    os.makedirs(DATA_DIR, exist_ok=True)

    raw_results = fetch_scholar_results(QUERY, MAX_RESULTS)
    df_new = convert_to_df(raw_results)

    if df_new.empty:
        print("⚠️ Aucun résultat récupéré")
        exit(0)

    # Fusion avec existant
    if os.path.exists(OUTPUT_FILE):
        df_old = pd.read_csv(OUTPUT_FILE)
        df = pd.concat([df_old, df_new], ignore_index=True)
        df = df.drop_duplicates(subset=["title"])
    else:
        df = df_new

    df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8")
    update_last_run()

    print(f"✅ Collecte terminée : {len(df_new)} nouveaux articles")
    print(f"📦 Total en base : {len(df)}")
