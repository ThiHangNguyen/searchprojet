from pymongo import MongoClient
import pandas as pd
import matplotlib.pyplot as plt

# =========================
# CONFIG
# =========================
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "iarv_db"
COLLECTION = "articles"

OUTPUT_FIG = "data/publications_per_year.png"

# =========================
# LOAD DATA FROM MONGO
# =========================
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
collection = db[COLLECTION]

# Récupérer les années valides
cursor = collection.find(
    {"year": {"$ne": None}},
    {"_id": 0, "year": 1}
)

df = pd.DataFrame(list(cursor))

# Nettoyage / sécurité
df["year"] = pd.to_numeric(df["year"], errors="coerce")
df = df.dropna()
df["year"] = df["year"].astype(int)

# =========================
# AGGREGATION
# =========================
yearly = df["year"].value_counts().sort_index()
cumulative = yearly.cumsum()

# =========================
# PLOT
# =========================
plt.figure(figsize=(10, 5))

# Barres : publications par année
plt.bar(yearly.index, yearly.values, label="Yearly")

# Courbe : cumul
plt.plot(
    cumulative.index,
    cumulative.values,
    marker="o",
    label="Cumulative"
)

plt.xlabel("Year")
plt.ylabel("# of records")
plt.title("Included papers per year (publishing trend)")
plt.legend()

plt.tight_layout()
plt.savefig(OUTPUT_FIG, dpi=300)
plt.show()

print(f"✅ Figure sauvegardée : {OUTPUT_FIG}")
