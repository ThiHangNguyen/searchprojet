#!/bin/sh
# Construit la base d'articles (à lancer une fois, puis pour mettre à jour)
#   docker compose -f docker-compose.prod.yml run --rm api sh scripts/build_db.sh
set -e
mkdir -p data
python src/fetch_openalex.py --max "${MAX_ARTICLES:-1000}"
python src/filter.py
python src/importBD.py
python -m src.backend.embeddings
python -m src.backend.build_graph
echo "Base prête."
