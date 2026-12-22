"""Owner-only reporting. Planner access does not depend on analytics succeeding."""
from datetime import date, datetime, timezone
import re

from bson import ObjectId
from flask import Blueprint, abort, current_app, render_template, request, session
from pymongo.errors import PyMongoError

from utils.auth import get_current_user, login_required
from utils.db import get_db
from utils.retention import MODULES, build_report, record_day, report_day

admin_bp = Blueprint("admin", __name__)


def owner(user):
    expected = current_app.config.get("ADMIN_ANALYTICS_EMAIL", "")
    return bool(expected and user and current_app.config.get("AUTH_PROVIDER") == "firebase"
                and session.get("auth_provider") == "firebase"
                and str(user.get("_id")) == session.get("user_id")
                and user.get("firebase_uid") and user.get("email_verified") is True
                and (user.get("email") or "").strip().lower() == expected)


@admin_bp.app_context_processor
def navigation():
    return {"can_view_admin": owner}


@admin_bp.get("/admin/analytics")
@login_required
def index():
    user = get_current_user()
    if not owner(user):
        abort(403)
    # Ambiguous identities must not gain access, even in an existing session.
    address = re.compile("^" + re.escape(current_app.config["ADMIN_ANALYTICS_EMAIL"]) + "$", re.I)
    if get_db().users.find_one({"_id": {"$ne": user["_id"]}, "email": address}, {"_id": 1}):
        abort(403)
    try:
        selected = date.fromisoformat(request.args["day"]) if "day" in request.args else None
    except ValueError:
        abort(400)
    report = build_report(get_db(), user["_id"], datetime.now(timezone.utc),
                          selected=selected, page=request.args.get("page", 1, type=int))
    if report["selected"] != selected and selected is not None:
        abort(400, description="Choose a date within the recorded activity period.")
    return render_template("admin_analytics.html", user=user, report=report)


@admin_bp.after_request
def private(response):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def note_activity(module, action=None):
    if (session.get("auth_provider") != "firebase" or not ObjectId.is_valid(session.get("user_id"))
            or not current_app.config.get("ADMIN_ANALYTICS_EMAIL")):
        return
    now = datetime.now(timezone.utc)
    day = report_day(now).isoformat()
    # This signed cookie only suppresses redundant writes. MongoDB deduplicates
    # across browsers, concurrent requests and devices.
    seen = session.get("activity", {})
    if seen.get("day") != day:
        seen = {"day": day}
    if seen.get(module) and (not action or seen.get(action)):
        return
    try:
        record_day(get_db(), ObjectId(session["user_id"]), now, module, action)
    except PyMongoError:
        current_app.logger.warning("Daily usage could not be recorded.")
        return
    seen[module] = True
    if action:
        seen[action] = True
    session["activity"] = seen


@admin_bp.after_app_request
def track_planner(response):
    # Ignore anonymous pages, scheduler traffic, notifications, widgets, API
    # polling, speculative loads and the admin dashboard itself.
    if request.method == "GET" and response.status_code == 200 and request.blueprint in MODULES:
        if (request.endpoint == request.blueprint + ".index"
                and request.headers.get("Sec-Fetch-Dest", "document") == "document"
                and "prefetch" not in (request.headers.get("Sec-Purpose", "") +
                                       request.headers.get("Purpose", "")).lower()):
            note_activity(request.blueprint)
    elif request.method == "POST" and response.status_code == 200:
        if request.endpoint == "habits.complete":
            note_activity("habits", "checkin" if response.get_json().get("status") == "completed" else None)
        elif request.endpoint in {"tasks.add", "tasks.update", "tasks.delete", "tasks.save_resources"}:
            data = request.get_json(silent=True) if request.is_json else request.form
            finished = request.endpoint == "tasks.update" and data.get("status") == "done"
            note_activity("tasks", "finished" if finished else None)
    return response


@admin_bp.post("/activity/resume")
def resume():
    # A phone may reopen a running PWA without requesting a new HTML document.
    module = request.headers.get("X-HabitOS-View")
    if module not in MODULES or request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
        abort(400)
    if "user_id" in session:
        note_activity(module)
    return "", 204
