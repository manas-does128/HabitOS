"""OneSignal web push. A separate clock calls dispatch even when browsers close."""
import os
import secrets
import uuid
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from bson import ObjectId
from flask import Blueprint, request, session, abort
from utils.db import get_db
from utils.auth import login_required

push = Blueprint("push", __name__)


def configured():
    return all(os.getenv(key) for key in (
        "ONESIGNAL_APP_ID", "ONESIGNAL_REST_API_KEY", "REMINDER_CRON_SECRET"))


@push.app_context_processor
def settings():
    return {"push_app_id": os.getenv("ONESIGNAL_APP_ID") if configured() else None}


@push.post("/push/device")
@login_required
def device():
    if not configured() or request.headers.get("X-HabitOS") != "push":
        abort(403)
    data = request.get_json()
    try:
        sid = str(uuid.UUID(data["id"]))
        ZoneInfo(data["zone"])
    except (TypeError, AttributeError, KeyError, ValueError, ZoneInfoNotFoundError):
        abort(400)
    db = get_db()
    if session.get("push_id") and session["push_id"] != sid:
        disconnect()
    existing = db.push_devices.find_one({"_id": sid, "owner": ObjectId(session["user_id"])})
    db.push_devices.update_one({"_id": sid}, {"$set": {
        "owner": ObjectId(session["user_id"]), "zone": data["zone"],
        "since": existing["since"] if existing else datetime.now(timezone.utc).replace(second=0, microsecond=0)
    }, "$setOnInsert": {"created": datetime.now(timezone.utc)}}, upsert=True)
    session["push_id"] = sid
    return {"ok": True}


def disconnect():
    widget = session.pop("widget_id", None)
    if widget and session.get("user_id"):
        get_db().widget_devices.delete_one({"_id": widget, "owner": ObjectId(session["user_id"])})
    sid = session.pop("push_id", None)
    if sid and session.get("user_id"):
        get_db().push_devices.delete_one({"_id": sid, "owner": ObjectId(session["user_id"])})


def due(habit, zone, now, since):
    for minutes in range(6):
        tick = (now - timedelta(minutes=minutes)).replace(second=0, microsecond=0)
        if tick < since.replace(tzinfo=timezone.utc):
            break
        local = tick.astimezone(zone)
        days = habit.get("days_of_week")
        if local.strftime("%H:%M") == habit["reminder_time"] and (
                not days or local.strftime("%A") in days):
            return local.strftime("%Y-%m-%dT%H:%M")


def reminders(db, device, now):
    zone = ZoneInfo(device["zone"])
    query = {"user_id": device["owner"], "reminder_time": {"$type": "string", "$ne": ""}}
    for habit in db.habits.find({**query, "active": True},
                                {"name": 1, "days_of_week": 1, "reminder_time": 1}):
        slot = due(habit, zone, now, device["since"])
        if slot:
            yield habit["_id"], slot, (habit.get("name") or "Habit").strip(), "/habits"

    # A task alert is a single calendar appointment in the subscribing device's
    # time zone. Include the previous date for retries just after midnight.
    start = (now - timedelta(minutes=5)).astimezone(zone).date()
    end = now.astimezone(zone).date()
    dates = {"$gte": datetime.combine(start, datetime.min.time()),
             "$lt": datetime.combine(end + timedelta(days=1), datetime.min.time())}
    for task in db.tasks.find({**query, "status": {"$ne": "done"}, "due_date": dates},
                              {"title": 1, "due_date": 1, "reminder_time": 1, "updated_at": 1}):
        since = device["since"].replace(tzinfo=timezone.utc)
        if isinstance(task.get("updated_at"), datetime):
            modified = task["updated_at"].replace(tzinfo=timezone.utc, second=0, microsecond=0)
            since = max(since, modified)
        slot = due(task, zone, now, since)
        if slot and slot[:10] == task["due_date"].date().isoformat():
            yield "task-" + str(task["_id"]), slot, task["title"], "/tasks#task-" + str(task["_id"])


@push.post("/push/dispatch")
def dispatch():
    secret = os.getenv("REMINDER_CRON_SECRET", "")
    if not configured() or not secrets.compare_digest(
            request.headers.get("Authorization", ""), "Bearer " + secret):
        abort(403)
    db = get_db()
    now = datetime.now(timezone.utc)
    failed = sent = 0
    for device in db.push_devices.find():
        for item_id, slot, name, path in reminders(db, device, now):
            key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{device['_id']}/{item_id}/{slot}"))
            if db.push_receipts.find_one({"_id": key}):
                continue
            try:
                response = requests.post("https://api.onesignal.com/notifications?c=push",
                    headers={"Authorization": "Key " + os.environ["ONESIGNAL_REST_API_KEY"]},
                    json={"app_id": os.environ["ONESIGNAL_APP_ID"],
                          "include_subscription_ids": [device["_id"]],
                          "idempotency_key": key, "ttl": 600,
                          "headings": {"en": f"HabitOS · {name}"},
                          "contents": {"en": f"{name} is due now. Tap to open HabitOS."},
                          "url": "https://habitos-1.onrender.com" + path}, timeout=6)
                response.raise_for_status()
                if not response.json().get("id"):
                    failed += 1
                    continue
            except (requests.RequestException, ValueError):
                failed += 1
                continue
            db.push_receipts.update_one({"_id": key}, {"$set": {"at": now}}, upsert=True)
            sent += 1
    db.push_receipts.delete_many({"at": {"$lt": now - timedelta(days=2)}})
    return {"sent": sent, "failed": failed}, 503 if failed else 200


@push.post("/push/widget")
@login_required
def widget_device():
    if not configured() or request.headers.get("X-HabitOS") != "widget":
        abort(403)
    try:
        sid = str(uuid.UUID(request.get_json()["id"]))
    except (KeyError, TypeError, ValueError, AttributeError):
        abort(400)
    owner = ObjectId(session["user_id"])
    devices = get_db().widget_devices
    previous = session.get("widget_id")
    if previous and previous != sid:
        devices.delete_one({"_id": previous, "owner": owner})
    devices.update_one({"_id": sid}, {"$set": {
        "owner": owner, "seen": datetime.now(timezone.utc)}}, upsert=True)
    session["widget_id"] = sid
    return {"ok": True}


def _notify_widgets(db, owner):
    import logging
    try:
        ids = [row["_id"] for row in db.widget_devices.find({
            "owner": owner, "seen": {"$gte": datetime.now(timezone.utc) - timedelta(days=30)}
        }, {"_id": 1}).limit(20)]
        if ids:
            result = requests.post("https://api.onesignal.com/notifications?c=push",
                headers={"Authorization": "Key " + os.environ["ONESIGNAL_REST_API_KEY"]},
                json={"app_id": os.environ["ONESIGNAL_APP_ID"], "isAndroid": True,
                      "include_subscription_ids": ids, "ttl": 300, "priority": 5,
                      "collapse_id": "habitos-widget", "data": {"type": "widget_refresh"},
                      "contents": {"en": "Refreshing HabitOS widgets"}}, timeout=5)
            result.raise_for_status()
            if not result.json().get("id"):
                logging.warning("Widget push had no recipients")
    except Exception:
        logging.warning("Widget push unavailable")


@push.after_app_request
def widget_changes(response):
    if (request.method == "POST" and request.blueprint in ("habits", "tasks")
            and 200 <= response.status_code < 400 and session.get("user_id") and configured()):
        from threading import Thread
        try:
            Thread(target=_notify_widgets, args=(get_db(), ObjectId(session["user_id"])),
                   daemon=True).start()
        except Exception:
            pass
    return response
