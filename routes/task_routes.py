from datetime import datetime, timezone
import re
from io import BytesIO
from urllib.parse import urlsplit

from bson import ObjectId
from flask import Blueprint, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

from models.task_model import create_task
from utils.auth import get_current_user, login_required
from utils.db import get_db
from utils.plans import OPEN_TASKS, insert_with_limit, reopen_task
from utils.habit_days import device_zone

task_bp = Blueprint("tasks", __name__)
STATUSES = ("todo", "started", "in_progress", "done")
FILE_LIMIT = 5 * 1024 * 1024
TOTAL_LIMIT = 8 * 1024 * 1024
METADATA_ONLY = {"attachments.data": 0}


def safe_link(value):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value or len(value) > 2048 or any(c.isspace() or ord(c) < 32 or c == chr(92) for c in value):
        return ""
    # Accept domains pasted without a scheme and store a canonical HTTPS URL.
    if "://" not in value and not value.startswith("//"):
        value = "https://" + value
    try:
        parsed = urlsplit(value)
        if (parsed.scheme in {"http", "https"} and parsed.hostname
                and not parsed.username and not parsed.password):
            parsed.port  # Reject malformed host:port values.
            return value
    except ValueError:
        pass
    return ""


def import_saved_links(db, user):
    if user.get("imported_task_resources"):
        return
    uid = user["_id"]
    for source, field in (("dsa_sheets", "name"), ("dsa_problems", "title")):
        for old in db[source].find({"user_id": uid}):
            task = create_task(uid, old.get(field) or "Saved resource", old.get("notes", ""))
            task["website_url"] = safe_link(old.get("url"))
            if old.get("url") and not task["website_url"]:
                task["description"] += "\n" + str(old["url"])
            task["created_at"] = old.get("created_at", task["created_at"])
            if source == "dsa_problems":
                task.update(status="done", updated_at=old.get("solved_at", task["created_at"]))
            # Legacy IDs are ObjectIds. Reusing each ID makes retries safe.
            db.tasks.update_one({"_id": old["_id"], "user_id": uid}, {"$setOnInsert": task}, upsert=True)
    db.users.update_one({"_id": uid}, {"$set": {"imported_task_resources": True}})


def owned(task_id):
    if not ObjectId.is_valid(task_id):
        abort(404)
    return {"_id": ObjectId(task_id), "user_id": ObjectId(session["user_id"])}


def resources(form, uploads):
    link = form.get("website_url", "").strip()
    if link and not safe_link(link):
        raise ValueError("Enter a complete http or https website address.")
    files = []
    total = 0
    for upload in uploads:
        if not upload.filename:
            continue
        data = upload.stream.read(FILE_LIMIT + 1)
        total += len(data)
        if len(files) >= 5 or len(data) > FILE_LIMIT or total > TOTAL_LIMIT:
            raise ValueError("Use up to 5 files, 5 MB per file and 8 MB total per task.")
        files.append({"id": str(ObjectId()), "name": secure_filename(upload.filename) or "attachment",
                      "size": len(data), "data": data})
    return safe_link(link), files


@task_bp.get("/tasks")
@login_required
def index():
    db = get_db()
    user = get_current_user()
    import_saved_links(db, user)
    columns = {status: [] for status in STATUSES}
    for task in db.tasks.find({"user_id": user["_id"]}, METADATA_ONLY).sort("created_at", -1):
        task["website_url"] = safe_link(task.get("website_url"))
        if task.get("status") == "done":
            stamp = task.get("completed_at") or task.get("updated_at")
            if isinstance(stamp, datetime):
                task["finished"] = stamp.replace(tzinfo=timezone.utc).astimezone(device_zone())
        columns.get(task.get("status"), columns["todo"]).append(task)
    return render_template("kanban.html", user=user, **columns)


@task_bp.get("/kanban")
@task_bp.get("/dsa")
@login_required
def kanban_redirect():
    return redirect(url_for("tasks.index"))


def task_fields(data, current=None):
    current = current or {}
    fields = {key: data[key] for key in ("title", "description", "priority", "status", "due_date", "reminder_time")
              if key in data}
    if not fields or any(not isinstance(v, str) for v in fields.values()):
        raise ValueError("Invalid task details.")
    if "title" in fields:
        fields["title"] = fields["title"].strip()
        if not fields["title"]:
            raise ValueError("Enter a task title.")
    if fields.get("priority", "medium") not in ("low", "medium", "high", "critical"):
        raise ValueError("Choose a valid priority.")
    if fields.get("status", "todo") not in STATUSES:
        raise ValueError("Choose a valid task status.")
    if "due_date" in fields:
        try:
            fields["due_date"] = datetime.strptime(fields["due_date"], "%Y-%m-%d") if fields["due_date"] else None
        except ValueError:
            raise ValueError("Choose a valid due date.") from None
        if not fields["due_date"] and "reminder_time" not in fields:
            fields["reminder_time"] = ""
    if fields.get("reminder_time"):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", fields["reminder_time"]):
            raise ValueError("Choose a valid reminder time.")
        if not fields.get("due_date", current.get("due_date")):
            raise ValueError("Choose a due date for your reminder.")
    return fields


def limit_error():
    return jsonify(error="You have two open tasks. Finish one or upgrade to add more.",
                   upgrade_url=url_for("bundle.offer")), 402


@task_bp.post("/tasks/add")
@login_required
def add():
    try:
        fields = task_fields(request.form)
        if "title" not in fields or fields.get("status", "todo") != "todo":
            raise ValueError("Enter a title for a new to-do.")
        link, files = resources(request.form, request.files.getlist("attachments"))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    task = create_task(session["user_id"], fields["title"])
    task.update(fields, website_url=link, attachments=files)
    import_saved_links(get_db(), get_current_user())
    result = insert_with_limit(get_db().tasks, task, OPEN_TASKS)
    if result is None:
        return limit_error()
    return jsonify(status="ok", id=str(result.inserted_id))


@task_bp.post("/tasks/<task_id>/resources")
@login_required
def save_resources(task_id):
    query = owned(task_id)
    tasks = get_db().tasks
    current = tasks.find_one(query, {"attachments.id": 1, "attachments.size": 1, "resource_version": 1})
    if not current:
        abort(404)
    try:
        link, files = resources(request.form, request.files.getlist("attachments"))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    existing = current.get("attachments", [])
    if len(existing) + len(files) > 5 or sum(f["size"] for f in existing + files) > TOTAL_LIMIT:
        return jsonify(error="This task holds up to 5 files and 8 MB in total."), 400
    # The form carries the revision it displayed. Concurrent updates must reload.
    try:
        query["resource_version"] = int(request.form.get("version", 0)) or None
    except ValueError:
        return jsonify(error="Invalid task revision."), 400
    update = {"$set": {"website_url": link}, "$inc": {"resource_version": 1}}
    if files:
        update["$push"] = {"attachments": {"$each": files}}
    if not tasks.update_one(query, update).matched_count:
        return jsonify(error="The task changed. Reload and try again."), 409
    return jsonify(status="ok")


@task_bp.get("/tasks/<task_id>/files/<file_id>")
@login_required
def download(task_id, file_id):
    query = dict(owned(task_id), **{"attachments.id": file_id})
    task = get_db().tasks.find_one(query, {"attachments": {"$elemMatch": {"id": file_id}}})
    if not task:
        abort(404)
    file = task["attachments"][0]
    response = send_file(BytesIO(file["data"]), download_name=file["name"], as_attachment=True,
                         mimetype="application/octet-stream")
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@task_bp.post("/tasks/<task_id>/files/<file_id>/remove")
@login_required
def remove_file(task_id, file_id):
    query = dict(owned(task_id), **{"attachments.id": file_id})
    if not get_db().tasks.update_one(query, {"$pull": {"attachments": {"id": file_id}},
                                             "$inc": {"resource_version": 1}}).matched_count:
        abort(404)
    return jsonify(status="ok")


@task_bp.post("/tasks/update/<task_id>")
@login_required
def update(task_id):
    data = request.get_json(silent=True) if request.is_json else request.form
    if not hasattr(data, "keys"):
        return jsonify(error="Invalid task details."), 400
    tasks = get_db().tasks
    query = owned(task_id)
    current = tasks.find_one(query, {"status": 1, "updated_at": 1, "completed_at": 1, "due_date": 1})
    if not current:
        abort(404)
    try:
        fields = task_fields(data, current)
    except ValueError as error:
        return jsonify(error=str(error)), 400

    # Only a transition to Done sets a completion time. Preserve the best
    # timestamp available for older completed tasks before their first edit.
    now = datetime.now(timezone.utc)
    fields["updated_at"] = now
    before = current.get("status")
    after = fields.get("status", before)
    query.update(status=before, updated_at=current.get("updated_at"))
    update = {"$set": fields}
    if after == "done":
        update["$unset"] = {"free_slot": ""}
        if before != "done":
            fields["completed_at"] = now
        elif not current.get("completed_at") and current.get("updated_at"):
            fields["completed_at"] = current["updated_at"]
    if before == "done" and after != "done":
        update["$unset"] = {"completed_at": ""}
        previous = current.get("completed_at") or current.get("updated_at")
        if previous:
            update["$push"] = {"previous_completions": previous}
        result = reopen_task(tasks, query, update)
        if result is None:
            return limit_error()
    else:
        result = tasks.update_one(query, update)
    if not result.matched_count:
        return jsonify(error="This task changed. Refresh and try again."), 409
    return jsonify(status="ok")


@task_bp.post("/tasks/delete/<task_id>")
@login_required
def delete(task_id):
    if not get_db().tasks.delete_one(owned(task_id)).deleted_count:
        abort(404)
    return jsonify(status="ok")


@task_bp.get("/tasks/all")
@login_required
def get_all():
    tasks = get_db().tasks.find({"user_id": ObjectId(session["user_id"])}, METADATA_ONLY).sort("created_at", -1)
    result = []
    for task in tasks:
        row = {key: task.get(key, "") for key in ("title", "description", "priority", "status", "website_url", "reminder_time")}
        for key in ("due_date", "created_at"):
            value = task.get(key)
            row[key] = value.strftime("%Y-%m-%d") if isinstance(value, datetime) else value or ""
        row.update(id=str(task["_id"]), attachments=task.get("attachments", []))
        result.append(row)
    return jsonify(result)
