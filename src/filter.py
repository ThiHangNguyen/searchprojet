import pandas as pd
import re
from collections import defaultdict, Counter
from pathlib import Path

# ======================================================
# CONFIG
# ======================================================
DATA_DIR = Path("data")

FILES = {
    "Scholar": DATA_DIR / "scholar_results.csv",
    "OpenAlex": DATA_DIR / "openalex_results.csv",
    "IEEE": DATA_DIR / "ieee_results.csv",
}

OUTPUT_JSON = DATA_DIR / "articles.json"

XR_KEYWORDS = [
    # génériques
    "extended reality", "xr",
    "virtual reality", "vr",
    "augmented reality", "ar",
    "mixed reality", "mr",

    # métaverse & environnements
    "metaverse", "virtual environment", "immersive environment",
    "virtual world", "digital twin",

    # dispositifs
    "head-mounted display", "hmd",
    "hololens", "oculus", "vive",

    # domaines XR classiques
    "immersive training", "virtual training",
    "augmented visualization", "spatial computing",
]

AI_KEYWORDS = [
    # termes directs
    "artificial intelligence", "ai",

    # apprentissage
    "machine learning", "ml",
    "deep learning", "dl",
    "learning-based", "data-driven",

    # vision & perception
    "computer vision", "visual recognition",
    "object detection", "image recognition",
    "pose estimation", "tracking",

    # modèles & techniques
    "neural network", "cnn", "rnn", "transformer",
    "semantic segmentation", "classification",

    # intelligence embarquée
    "intelligent system", "smart system",
    "adaptive system", "autonomous system",

    # interaction & HCI
    "human-computer interaction", "hci",
    "intelligent interaction",
]


# ======================================================
# UTILS
# ======================================================
def clean_text(text):
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = text.replace("…", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_relevant_title(title):
    t = clean_text(title)
    if len(t) < 15:
        return False
    if not any(k in t for k in XR_KEYWORDS):
        return False
    if not any(k in t for k in AI_KEYWORDS):
        return False
    return True


def make_key(row):
    doi = row.get("doi", "")
    if isinstance(doi, str) and doi.startswith("10."):
        return f"doi:{doi.lower()}"
    return f"title:{clean_text(row.get('title', ''))}"


def extract_links(row, source):
    links = {}

    if isinstance(row.get("doi"), str) and row["doi"]:
        links["doi"] = f"https://doi.org/{row['doi'].replace('https://doi.org/', '')}"

    if source == "OpenAlex" and isinstance(row.get("openalex_id"), str):
        links["openalex"] = row["openalex_id"]

    if source == "IEEE":
        if isinstance(row.get("html_link"), str) and row["html_link"]:
            links["publisher"] = row["html_link"]
        elif isinstance(row.get("pdf_link"), str):
            links["publisher"] = row["pdf_link"]

    if source == "Scholar" and isinstance(row.get("link"), str):
        links["publisher"] = row["link"]

    return links


# ======================================================
# MERGE LOGIC
# ======================================================
articles = {}
source_counter = Counter()
duplicate_counter = Counter()

for source, file in FILES.items():
    if not file.exists():
        continue

    df = pd.read_csv(file)

    for _, row in df.iterrows():
        title = row.get("title", "")
        if not is_relevant_title(title):
            continue

        key = make_key(row)

        source_counter[source] += 1

        if key not in articles:
            articles[key] = {
                "title": clean_text(title),
                "abstract": clean_text(row.get("abstract", "")),
                "authors": row.get("authors", ""),
                "year": row.get("year"),
                "sources": set(),
                "links": {}
            }

        else:
            duplicate_counter[key] += 1

        articles[key]["sources"].add(source)
        articles[key]["links"].update(extract_links(row, source))

# ======================================================
# FINALIZE
# ======================================================
final_articles = []

for a in articles.values():
    a["sources"] = sorted(list(a["sources"]))
    final_articles.append(a)

df_final = pd.DataFrame(final_articles)

df_final.to_json(
    OUTPUT_JSON,
    orient="records",
    indent=2,
    force_ascii=False
)

# ======================================================
# STATS
# ======================================================
print("\n📊 STATISTIQUES")
print(f"Total articles uniques : {len(final_articles)}")

print("\nArticles par source :")
for s, c in source_counter.items():
    print(f" - {s}: {c}")

source_sizes = Counter(len(a["sources"]) for a in final_articles)
print("\nPrésence multi-sources :")
print(f" - 1 source : {source_sizes[1]}")
print(f" - 2 sources : {source_sizes[2]}")
print(f" - 3 sources : {source_sizes[3]}")

print(f"\nDoublons détectés (fusionnés) : {sum(duplicate_counter.values())}")
for name, file in FILES.items():
    if not file.exists():
        print(f"❌ {name} : fichier manquant ({file})")
        continue

    df = pd.read_csv(file)
    print(f"✅ {name} : {len(df)} articles")
print(f"\n✅ JSON final : {OUTPUT_JSON}")
import json
with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
    data = json.load(f)

print("\n📊 NOMBRE D’ARTICLES DANS LE FICHIER FINAL\n")
print(f"✅ Articles uniques dans OUTPUT_JSON : {len(data)}\n")