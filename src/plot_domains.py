from pymongo import MongoClient
import pandas as pd
import matplotlib.pyplot as plt
import re
from collections import Counter

# =========================
# CONFIG
# =========================
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "iarv_db"
COLLECTION = "articles"

OUTPUT_FIG = "data/applications_ai_xr.png"

# Seuil minimal pour afficher un domaine séparément
MIN_COUNT = 5

# =========================
# DOMAIN KEYWORDS (ENRICHED)
# =========================
DOMAINS = {
    # -------- HEALTH / MEDICAL --------
    "Medical Training": [
        "medical training", "surgical training", "healthcare", "medicine",
        "medical education", "surgery", "clinical training",
        "medical simulation", "surgical simulation"
    ],
    "Rehabilitation": [
        "rehabilitation", "physical therapy", "physiotherapy",
        "motor recovery", "stroke rehabilitation"
    ],
    "Virtual patient": [
        "virtual patient", "patient simulation", "clinical scenario"
    ],
    "Cancer diagnosis": [
        "cancer", "oncology", "tumor", "tumour", "radiology"
    ],

    # -------- TRANSPORT --------
    "Autonomous car": [
        "autonomous car", "self-driving", "autonomous vehicle",
        "driver assistance", "adas", "driving simulation"
    ],
    "Driver training": [
        "driver training", "driving simulator", "driving training"
    ],
    "Armed forces training": [
        "military", "armed forces", "defense", "combat training",
        "battlefield simulation"
    ],

    # -------- INDUSTRY --------
    "Industrial training": [
        "industrial training", "manufacturing training",
        "maintenance training", "assembly training"
    ],
    "Manufacturing": [
        "manufacturing", "production line", "factory",
        "industrial process", "smart factory"
    ],
    "Robotics": [
        "robot", "robotic", "robotics", "robot-assisted"
    ],

    # -------- XR / VISUAL --------
    "Advanced visualization": [
        "visualization", "visual analytics",
        "3d visualization", "immersive visualization"
    ],
    "Human-computer interaction": [
        "human-computer interaction", "hci",
        "user interaction", "interaction technique"
    ],
    "Digital twin": [
        "digital twin", "virtual twin", "cyber-physical system"
    ],
    "Metaverse & Virtual worlds": [
        "metaverse", "virtual world", "virtual environment",
        "immersive environment"
    ],

    # -------- ENTERTAINMENT --------
    "Gaming": [
        "game", "gaming", "video game",
        "serious game", "game-based"
    ],

    # -------- SMART ENV --------
    "Smart homes": [
        "smart home", "smart house", "iot home"
    ],
    "Smart cities": [
        "smart city", "urban computing", "urban environment"
    ],

    # -------- AI-SPECIFIC --------
    "Affective computing": [
        "affective computing", "emotion recognition",
        "emotion detection", "emotional state"
    ],
    # -------- EDUCATION --------
    "Education & Training": [
        "education", "learning", "training", "teaching",
        "skill acquisition", "professional training"
    ]
}

# =========================
# UTILS
# =========================
def clean_text(text):
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    return text


def classify_article(title, abstract):
    text = clean_text(title + " " + abstract)

    # ordre important : spécifique -> général
    for domain, keywords in DOMAINS.items():
        for kw in keywords:
            if kw in text:
                return domain

    return "Other"

# =========================
# LOAD DATA FROM MONGO
# =========================
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
collection = db[COLLECTION]

cursor = collection.find(
    {},
    {"_id": 0, "title": 1, "abstract": 1}
)

records = list(cursor)

# =========================
# CLASSIFICATION
# =========================
domain_counter = Counter()

for r in records:
    domain = classify_article(
        r.get("title", ""),
        r.get("abstract", "")
    )
    domain_counter[domain] += 1

df = pd.DataFrame(
    domain_counter.items(),
    columns=["Domain", "Count"]
).sort_values("Count", ascending=False)

# =========================
# GROUP SMALL CATEGORIES
# =========================
major = df[df["Count"] >= MIN_COUNT]
minor = df[df["Count"] < MIN_COUNT]

if not minor.empty:
    major = pd.concat([
        major,
        pd.DataFrame([{
            "Domain": "Other",
            "Count": minor["Count"].sum()
        }])
    ])

major = major.sort_values("Count", ascending=False)
# =========================
# PLOT (DONUT + DISTINCT COLORS)
# =========================
plt.figure(figsize=(10, 7))

# Palette de couleurs bien distinctes
cmap = plt.get_cmap("tab20")
colors = cmap.colors[:len(major)]

wedges, _ = plt.pie(
    major["Count"],
    colors=colors,
    startangle=90,
    wedgeprops={"edgecolor": "white", "linewidth": 1}
)

# Donut effect
centre_circle = plt.Circle((0, 0), 0.65, fc="white")
plt.gca().add_artist(centre_circle)

plt.title("Applications of the AI–XR combination")

labels = [
    f"{d} ({c})"
    for d, c in zip(major["Domain"], major["Count"])
]

plt.legend(
    wedges,
    labels,
    title="Application domains",
    loc="center left",
    bbox_to_anchor=(1, 0.5),
    frameon=False
)

plt.tight_layout()
plt.savefig(OUTPUT_FIG, dpi=300)
plt.show()
