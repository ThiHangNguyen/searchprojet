from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "iarv_db"

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
articles_col = db["articles"]
