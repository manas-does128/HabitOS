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
    # Older active records without a slot also count toward the allowance.
    slots = (session["user_id"], session["user_id"] + ":2")
    records = list(collection.find(query, {"free_slot": 1}).limit(2))
    if len(records) >= 2:
        return None
    occupied = {record.get("free_slot") for record in records}
    available = [slot for slot in slots if slot not in occupied]
    for slot in available[:2 - len(records)]:
        try:
            return collection.insert_one(dict(document, free_slot=slot))
        except DuplicateKeyError:
            continue
    return None
