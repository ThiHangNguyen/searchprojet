import json
import os
from pymongo import MongoClient, ASCENDING
import re

# =========================
# CONFIG
# =========================
# En local : mongodb://localhost:27017/ — dans Docker : MONGO_URI=mongodb://mongodb:27017/
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = "iarv_db"
COLLECTION_NAME = "articles"
JSON_FILE = "data/articles.json"

# =========================
# UTILS
# =========================
def normalize_title(title):
    if not isinstance(title, str):
        return ""
    title = title.lower()
    title = re.sub(r"\s+", " ", title)
    return title.strip()


def make_uid(article):
    # 1️⃣ DOI prioritaire
    doi = article.get("links", {}).get("doi")
    if doi:
        return f"doi:{doi.lower()}"

    # 2️⃣ fallback titre
    return f"title:{normalize_title(article.get('title', ''))}"

# =========================
# MAIN
# =========================
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
collection = db[COLLECTION_NAME]

# Création index unique (si pas déjà existant)
collection.create_index(
    [("uid", ASCENDING)],
    unique=True
)

# Charger JSON
with open(JSON_FILE, "r", encoding="utf-8") as f:
    articles = json.load(f)

inserted = 0
updated = 0

for article in articles:
    uid = make_uid(article)
    article["uid"] = uid

    result = collection.update_one(
        {"uid": uid},           # condition
        {"$set": article},      # mise à jour
        upsert=True             # insert si absent
    )

    if result.matched_count == 0:
        inserted += 1
    else:
        updated += 1

print("✅ Import MongoDB terminé")
print(f"➕ Insérés : {inserted}")
print(f"🔁 Mis à jour : {updated}")
print(f"📦 Total attendu : {collection.count_documents({})}")
