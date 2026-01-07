import json
import requests
import pandas as pd
import ast
import argparse


# =========================================================
# Charger les cookies IEEE
# =========================================================
COOKIE_FILE = "src/cookies_ieee.json"

def load_cookies():
    with open(COOKIE_FILE, "r") as f:
        cookie_list = json.load(f)

    cookies = {}
    for c in cookie_list:
        cookies[c["name"]] = c["value"]
    return cookies


# =========================================================
# Helpers pour nettoyer les colonnes complexes
# =========================================================
def safe_eval(val):
    try:
        return ast.literal_eval(val)
    except:
        return None


def clean_authors(authors_raw):
    if isinstance(authors_raw, list):
        return "; ".join([a.get("preferredName", "") for a in authors_raw])
    return ""


def clean_access(access_raw):
    if isinstance(access_raw, dict):
        return access_raw.get("type", "")
    return ""


def clean_graphical(ga_raw):
    if isinstance(ga_raw, dict):
        return ga_raw.get("summary", "")
    return ""


def clean_record(r):
    return {
        "title": r.get("articleTitle", ""),
        "authors": clean_authors(r.get("authors")),
        "year": r.get("publicationYear", ""),
        "doi": r.get("doi", ""),
        "abstract": r.get("abstract", ""),
        "pdf_link": r.get("pdfLink", ""),
        "html_link": r.get("htmlLink", ""),
        "citation_count": r.get("citationCount", 0),
        "start_page": r.get("startPage", ""),
        "end_page": r.get("endPage", ""),
        "journal": r.get("publicationTitle", ""),
        "access": clean_access(r.get("accessType")),
        "graphical_summary": clean_graphical(r.get("graphicalAbstract")),
    }


# =========================================================
# IEEE Search API
# =========================================================
def ieee_search(query, page, rows=100):
    url = "https://ieeexplore.ieee.org/rest/search"

    cookies = load_cookies()

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (X11; Ubuntu; Linux x86_64)",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://ieeexplore.ieee.org/search/searchresult.jsp"
    }

    body = {
        "queryText": query,
        "refinements": ["ContentType:Journals"],
        "returnType": "SEARCH",
        "matchPubs": True,
        "returnFacets": ["ALL"],
        "rowsPerPage": rows,
        "pageNumber": page
    }

    print(f"🔍 Requesting IEEE API — page {page}…")

    resp = requests.post(url, headers=headers, cookies=cookies, json=body)

    if resp.status_code != 200:
        raise Exception(f"❌ HTTP {resp.status_code} — Cookies expirés ?\n{resp.text}")

    return resp.json()


# =========================================================
# FETCH + CLEANING
# =========================================================
def fetch_ieee(query, n_pages=2, save_csv="data/ieee_results.csv"):
    cleaned = []
    print(f"🎯 Fetching {n_pages} pages ({n_pages * 100} articles max)…")

    for page in range(1, n_pages + 1):
        data = ieee_search(query, page)
        records = data.get("records", [])

        print(f"   → {len(records)} articles trouvés")

        for r in records:
            cleaned.append(clean_record(r))

    df = pd.DataFrame(cleaned)
    df.to_csv(save_csv, index=False)

    print(f"\n✔️ FICHIER NETTOYÉ SAUVEGARDÉ → {save_csv}")
    print(f"📌 TOTAL ARTICLES : {len(df)}")
    print(df.head())

    return df


# =========================================================
# MAIN
# =========================================================
if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=2, help="Nombre de pages IEEE à récupérer")
    parser.add_argument("--out", type=str, default="data/ieee_results.csv", help="Chemin du CSV de sortie")
    args = parser.parse_args()

    QUERY = """
    ("virtual reality" OR "augmented reality" OR "mixed reality" OR "extended reality" OR XR)
    AND
    ("artificial intelligence" OR "machine learning" OR "deep learning" OR "neural networks")
    AND
    (application OR objective OR purpose OR use-case)
    """

    fetch_ieee(QUERY, n_pages=args.pages, save_csv=args.out)
