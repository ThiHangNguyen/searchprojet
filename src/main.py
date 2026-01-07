import pandas as pd
import json

CSV_FILE = "data/openalex_results.csv"   # adapte si ton fichier a un autre nom

def preview_as_json(csv_file):
    df = pd.read_csv(csv_file)

    # Convertit les 5 premières lignes en liste de dicts
    records = df.head(5).to_dict(orient="records")

    # Affiche chaque record en JSON formaté
    for i, rec in enumerate(records):
        print("\n===================== ARTICLE", i+1, "=====================")
        print(json.dumps(rec, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    preview_as_json(CSV_FILE)
