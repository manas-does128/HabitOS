from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from utils.auth import login_required, get_current_user
from utils.db import get_db
from utils.plans import insert_with_limit
from models.habit_model import create_habit, is_completed_today, get_completion_rate
from bson import ObjectId
from datetime import datetime, timedelta, timezone
from utils.habit_days import DAYS, checkins, tracking_date, scheduled, streaks, today, utc_bounds
from routes.task_routes import safe_link

habit_bp = Blueprint("habits", __name__)

@habit_bp.route("/habits")
@login_required
def index():
    user = get_current_user()
    db = get_db()
    uid = ObjectId(session["user_id"])
    habits = list(db.habits.find({"user_id": uid, "active": True}).sort("created_at", -1))
    week = [today() - timedelta(days=i) for i in range(6, -1, -1)]
    for habit in habits:
        habit["completed_dates"] = checkins(habit)
        habit["rest_days"] = {d for d in week if not scheduled(habit, d)}
        habit["resource_url"] = safe_link(habit.get("resource_url", ""))
        habit["completed_today"] = is_completed_today(habit)
        habit["completion_rate"] = get_completion_rate(habit)
        habit["streak"], habit["best_streak"] = streaks([habit])
    return render_template("habits.html", user=user, habits=habits, DAYS=DAYS, week=week)

@habit_bp.route("/habits/add", methods=["POST"])
@login_required
def add():
    db = get_db()
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "General")
    description = request.form.get("description", "")
    link = request.form.get("resource_url", "").strip()
    color = request.form.get("color", "#888888")
    reminder_time = request.form.get("reminder_time", "").strip()
    selected = request.form.getlist("days_of_week")
    days_of_week = [d for d in DAYS if d in selected] or list(DAYS)
    if not name:
        flash("Habit name is required.", "danger")
        return redirect(url_for("habits.index"))
    if link and not safe_link(link):
        flash("Use a valid http or https class/meeting link.", "danger")
        return redirect(url_for("habits.index"))
    habit = create_habit(session["user_id"], name, category, description, color=color)
    habit["days_of_week"] = days_of_week
    habit["resource_url"] = safe_link(link)
    habit["reminder_time"] = reminder_time if len(reminder_time) == 5 else ""
    if insert_with_limit(db.habits, habit, {"active": True}) is None:
        flash("Your free plan includes two active habits. Upgrade to add more.", "info")
        return redirect(url_for("bundle.offer"))
    flash(f"Habit '{name}' created!", "success")
    return redirect(url_for("habits.index"))

@habit_bp.route("/habits/complete/<habit_id>", methods=["POST"])
@login_required
def complete(habit_id):
    db = get_db()
    uid = ObjectId(session["user_id"])
    owned = {"_id": ObjectId(habit_id), "user_id": uid, "active": True}
    now = datetime.now(timezone.utc)
    start, end = utc_bounds(tracking_date(now))
    bounds = {"$gte": start, "$lt": end}
    exists = {"$elemMatch": bounds}
    # Older installed versions send a toggle. New clients send the desired state
    # so retries and two devices checking in together cannot add duplicates.
    target = request.form.get("completed")
    if target is None:
        target = "0" if db.habits.find_one({**owned, "completions": exists}, {"_id": 1}) else "1"
    if target not in ("0", "1"):
        return jsonify(error="Invalid check-in state"), 400
    if target == "1":
        result = db.habits.update_one(
            {**owned, "completions": {"$not": exists}},
            {"$push": {"completions": now}})
    else:
        result = db.habits.update_one(owned, {"$pull": {"completions": bounds}})
    if not result.matched_count and not db.habits.find_one(owned, {"_id": 1}):
        return jsonify(error="Not found"), 404
    return jsonify(status="completed" if target == "1" else "uncompleted")


@habit_bp.route("/habits/edit/<habit_id>", methods=["POST"])
@login_required
def edit(habit_id):
    db = get_db()
    uid = ObjectId(session["user_id"])
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "General")
    description = request.form.get("description", "")
    link = request.form.get("resource_url", "").strip()
    color = request.form.get("color", "#888888")
    reminder_time = request.form.get("reminder_time", "").strip()
    selected = request.form.getlist("days_of_week")
    days_of_week = [d for d in DAYS if d in selected] or list(DAYS)
    if link and not safe_link(link):
        flash("Use a valid http or https class/meeting link.", "danger")
        return redirect(url_for("habits.index"))
    db.habits.update_one(
        {"_id": ObjectId(habit_id), "user_id": uid},
        {"$set": {"name": name, "category": category, "description": description,
                  "color": color, "days_of_week": days_of_week, "resource_url": safe_link(link),
                  "reminder_time": reminder_time if len(reminder_time) == 5 else ""}}
    )
    flash("Habit updated!", "success")
    return redirect(url_for("habits.index"))

@habit_bp.route("/habits/delete/<habit_id>", methods=["POST"])
@login_required
def delete(habit_id):
    db = get_db()
    uid = ObjectId(session["user_id"])
    db.habits.update_one(
        {"_id": ObjectId(habit_id), "user_id": uid},
        {"$set": {"active": False, "archived_at": datetime.utcnow()}, "$unset": {"free_slot": ""}}
    )
    flash("Habit deleted.", "info")
    return redirect(url_for("habits.index"))

@habit_bp.route("/habits/calendar/<habit_id>")
@login_required
def calendar(habit_id):
    db = get_db()
    uid = ObjectId(session["user_id"])
    habit = db.habits.find_one({"_id": ObjectId(habit_id), "user_id": uid})
    if not habit:
        return jsonify({"error": "Not found"}), 404
    completions = [d.isoformat() for d in sorted(checkins(habit))]
    return jsonify({"completions": completions, "name": habit["name"]})
