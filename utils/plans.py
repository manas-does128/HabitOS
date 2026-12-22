from bson import ObjectId
from flask import current_app, session
from pymongo.errors import DuplicateKeyError

from utils.db import get_db


def is_paid():
    mode = current_app.config.get("BUNDLE_MODE", "off")
    environment = "sandbox" if mode == "sandbox" else "live"
    return bool(get_db().bundle_orders.find_one({
        "_id": environment + ":" + session["user_id"], "status": "paid"
    }, {"_id": 1}))


OPEN_TASKS = {"status": {"$ne": "done"}}


def _slots(collection, active_filter):
    """Yield candidate slots. The unique index arbitrates concurrent adds and reopens."""
    if is_paid():
        yield {}
        return
    uid = session["user_id"]
    query = {"user_id": ObjectId(uid), **active_filter}
    if active_filter == OPEN_TASKS:
        # Completed tasks from before the active-task limit can still own slots.
        collection.update_many({"user_id": query["user_id"], "status": "done", "free_slot": {"$exists": True}},
                               {"$unset": {"free_slot": ""}})
    collection.create_index("free_slot", unique=True, sparse=True)
    records = list(collection.find(query, {"free_slot": 1}).limit(2))
    occupied = {record.get("free_slot") for record in records}
    available = [slot for slot in (uid, uid + ":2") if slot not in occupied]
    for slot in available[:2 - len(records)]:
        yield {"free_slot": slot}


def insert_with_limit(collection, document, active_filter=None):
    for slot in _slots(collection, active_filter or {}):
        try:
            return collection.insert_one(dict(document, **slot))
        except DuplicateKeyError:
            if not slot:
                raise
    return None


def reopen_task(collection, query, update):
    for slot in _slots(collection, OPEN_TASKS):
        try:
            return collection.update_one(query, {**update, "$set": {**update["$set"], **slot}})
        except DuplicateKeyError:
            if not slot:
                raise
    return None
