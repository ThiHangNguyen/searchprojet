import os

from pymongo import MongoClient

# En local : mongodb://localhost:27017/ — dans Docker : MONGO_URI=mongodb://mongodb:27017/
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = "iarv_db"

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
articles_col = db["articles"]
