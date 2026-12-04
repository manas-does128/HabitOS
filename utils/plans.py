from bson import ObjectId
from flask import current_app, session
from pymongo.errors import DuplicateKeyError

from utils.db import get_db


def is_paid():
    mode = current_app.config["BUNDLE_MODE"]
    environment = "sandbox" if mode == "sandbox" else "live"
    return bool(get_db().bundle_orders.find_one({
        "_id": environment + ":" + session["user_id"], "status": "paid"
    }, {"_id": 1}))


def insert_with_limit(collection, document, active_filter=None):
    """A unique free slot prevents concurrent requests exceeding the limit."""
    if is_paid():
        return collection.insert_one(document)
    query = {"user_id": ObjectId(session["user_id"]), **(active_filter or {})}
    collection.create_index("free_slot", unique=True, sparse=True)
    if collection.count_documents(query, limit=1):
        return None
    document["free_slot"] = session["user_id"]
    try:
        return collection.insert_one(document)
    except DuplicateKeyError:
        return None
