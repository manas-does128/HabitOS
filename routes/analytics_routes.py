from flask import Blueprint, render_template, session, jsonify, request
from utils.auth import login_required, get_current_user
from utils.analytics import get_habit_chart_data, get_weekly_stats
from utils.db import get_db
from bson import ObjectId
from datetime import datetime, timedelta

analytics_bp = Blueprint("analytics", __name__)

@analytics_bp.route("/analytics")
@login_required
def index():
    user = get_current_user()
    db = get_db()
    uid = ObjectId(session["user_id"])
    stats = get_weekly_stats(session["user_id"])
    habit_chart = get_habit_chart_data(session["user_id"])

    today = datetime.utcnow()
    monthly_labels, monthly_data = [], []
    for i in range(29, -1, -1):
        day = today - timedelta(days=i)
        monthly_labels.append(day.strftime("%b %d"))
        start = day.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        count = 0
        for habit in db.habits.find({"user_id": uid}):
            for c in habit.get("completions", []):
                if isinstance(c, datetime) and start <= c < end:
                    count += 1
        monthly_data.append(count)

    return render_template("analytics.html",
        user=user, stats=stats,
        habit_chart=habit_chart,
        monthly_labels=monthly_labels, monthly_data=monthly_data,
    )

@analytics_bp.route("/analytics/data")
@login_required
def data():
    return jsonify({
        "habit_chart": get_habit_chart_data(session["user_id"]),
        "stats": get_weekly_stats(session["user_id"])
    })

@analytics_bp.route("/analytics/day")
@login_required
def day_analytics():
    date_str = request.args.get("date", "")
    if not date_str:
        return jsonify({"error": "date required"}), 400
    try:
        day = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "invalid date"}), 400

    db = get_db()
    uid = ObjectId(session["user_id"])
    start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    habits = list(db.habits.find({"user_id": uid}))
    counts = habit_counts(habits, start)

    # Tasks completed on this day
    tasks_done = db.tasks.count_documents({
        "user_id": uid, "status": "done",
        "updated_at": {"$gte": start, "$lt": end}
    })

    return jsonify({
        "date": date_str,
        "habits_completed": counts["done"],
        "habits_not_done": counts["not_done"],
        "series": [{"date": (start - timedelta(days=i)).strftime("%Y-%m-%d"),
                    **habit_counts(habits, start - timedelta(days=i))}
                   for i in range(29, -1, -1)] if request.args.get("series") == "1" else [],
        "tasks_done": tasks_done,
    })


def habit_counts(habits, day):
    end = day + timedelta(days=1)
    done = 0
    not_done = 0
    for habit in habits:
        completed = any(isinstance(c, datetime) and day <= c < end
                        for c in habit.get("completions", []))
        if completed:
            done += 1
            continue
        created = habit.get("created_at")
        archived = habit.get("archived_at")
        if isinstance(created, datetime) and created >= end:
            continue
        if isinstance(archived, datetime) and archived < end:
            continue
        if not habit.get("active", True) and not isinstance(archived, datetime):
            continue
        schedule = habit.get("days_of_week", [])
        if not schedule or day.strftime("%A") in schedule:
            not_done += 1
    return {"done": done, "not_done": not_done}
