from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from utils.auth import login_required, get_current_user
from utils.db import get_db
from models.user_model import check_password
from bson import ObjectId
import bcrypt
from datetime import datetime
from utils.habit_days import streaks
from utils import firebase_auth
from routes import firebase_routes

profile_bp = Blueprint("profile", __name__)

@profile_bp.route("/profile")
@login_required
def index():
    user = get_current_user()
    db = get_db()
    uid = ObjectId(session["user_id"])

    habits = list(db.habits.find({"user_id": uid, "active": True}))
    total_habits = len(habits)

    current_streak, _ = streaks(habits)

    tasks_done = db.tasks.count_documents({"user_id": uid, "status": "done"})

    return render_template("profile.html",
        user=user,
        total_habits=total_habits,
        current_streak=current_streak,
        tasks_done=tasks_done,
    )

@profile_bp.route("/profile/update", methods=["POST"])
@login_required
def update():
    db = get_db()
    uid = ObjectId(session["user_id"])
    bio = request.form.get("bio", "").strip()
    db.users.update_one({"_id": uid}, {"$set": {"bio": bio}})
    flash("Profile updated!", "success")
    return redirect(url_for("profile.index"))

@profile_bp.route("/profile/change-password", methods=["POST"])
@login_required
def change_password():
    db = get_db()
    uid = ObjectId(session["user_id"])
    user = get_current_user()
    current = request.form.get("current_password", "")
    new_pw = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")

    if not firebase_auth.enabled() and not check_password(user.get("password"), current):
        flash("Current password is incorrect.", "danger")
        return redirect(url_for("profile.index"))
    if not 6 <= len(new_pw) <= 4096:
        flash("New password must be at least 6 characters.", "danger")
        return redirect(url_for("profile.index"))
    if new_pw != confirm:
        flash("Passwords do not match.", "danger")
        return redirect(url_for("profile.index"))

    if firebase_auth.enabled():
        try:
            firebase_routes.change_password(user, current, new_pw)
        except firebase_auth.AuthError:
            flash("Could not change password. Check your current password and try again.", "danger")
            return redirect(url_for("profile.index"))
        session.clear()
        flash("Password changed. Sign in with your new password.", "success")
        return redirect(url_for("auth.login"))
    hashed = bcrypt.hashpw(new_pw.encode("utf-8"), bcrypt.gensalt())
    db.users.update_one({"_id": uid}, {"$set": {"password": hashed}})
    flash("Password changed successfully!", "success")
    return redirect(url_for("profile.index"))


@profile_bp.get("/profile/export")
@login_required
def export_data():
    """Only export user-owned planner fields, excluding credentials and file bytes."""
    from datetime import timezone
    from flask import jsonify
    from utils.habit_days import device_zone

    db = get_db()
    query = {"user_id": ObjectId(session["user_id"])}
    habit_fields = ("name", "description", "category", "resource_url", "days_of_week",
                    "reminder_time", "created_at", "completions", "active", "archived_at")
    task_fields = ("title", "description", "priority", "status", "website_url", "due_date",
                   "reminder_time", "created_at", "updated_at", "completed_at", "previous_completions")

    def serialize(value):
        if isinstance(value, datetime):
            return value.replace(tzinfo=timezone.utc).isoformat()
        if isinstance(value, list):
            return [serialize(v) for v in value]
        return value

    def rows(collection, fields):
        projection = {field: 1 for field in fields}
        if fields == task_fields:
            projection.update({"attachments.name": 1, "attachments.size": 1})
        for item in collection.find(query, projection):
            row = {k: serialize(item[k]) for k in fields if k in item}
            if isinstance(item.get("due_date"), datetime):
                row["due_date"] = item["due_date"].date().isoformat()
            if item.get("attachments"):
                row["attachments"] = [{"name": f.get("name"), "size": f.get("size")} for f in item["attachments"]]
            yield row

    response = jsonify(time_zone=str(device_zone()), day_starts="02:00",
                       habits=list(rows(db.habits, habit_fields)), tasks=list(rows(db.tasks, task_fields)))
    response.headers["Content-Disposition"] = 'attachment; filename="HabitOS-data.json"'
    response.headers["Cache-Control"] = "private, no-store"
    return response
