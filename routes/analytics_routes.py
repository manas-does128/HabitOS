from flask import Blueprint, render_template, session, jsonify, request
from utils.auth import login_required, get_current_user
from utils.analytics import get_habit_chart_data, get_weekly_stats
from utils.db import get_db
from utils.habit_days import checkins, scheduled, today, tracking_date, utc_bounds
from bson import ObjectId
from datetime import datetime, timedelta

analytics_bp = Blueprint("analytics", __name__)

@analytics_bp.route("/analytics")
@login_required
def index():
    user = get_current_user()
    stats = get_weekly_stats(session["user_id"])
    habit_chart = get_habit_chart_data(session["user_id"])

    monthly = get_habit_chart_data(session["user_id"], days=30)

    return render_template("analytics.html",
        user=user, stats=stats, tracking_day=today().isoformat(),
        habit_chart=habit_chart,
        monthly_labels=monthly["labels"], monthly_data=monthly["data"],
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
        day = datetime.strptime(date_str, "%Y-%m-%d").date()
        start, end = utc_bounds(day)
        first = day - timedelta(days=29)
    except (ValueError, OverflowError):
        return jsonify({"error": "invalid date"}), 400

    db = get_db()
    uid = ObjectId(session["user_id"])

    habits = list(db.habits.find({"user_id": uid}))
    for habit in habits:
        habit["completed_dates"] = checkins(habit)
    counts = habit_counts(habits, day)

    # Tasks completed on this day
    tasks_done = db.tasks.count_documents({
        "user_id": uid, "status": "done",
        "updated_at": {"$gte": start, "$lt": end}
    })

    return jsonify({
        "date": date_str,
        "habits_completed": counts["done"],
        "habits_not_done": counts["not_done"],
        "series": [{"date": (first + timedelta(days=i)).strftime("%Y-%m-%d"),
                    **habit_counts(habits, first + timedelta(days=i))}
                   for i in range(30)] if request.args.get("series") == "1" else [],
        "tasks_done": tasks_done,
    })


def habit_counts(habits, day):
    done = not_done = 0
    for habit in habits:
        if day in habit["completed_dates"]:
            done += 1
            continue
        created = habit.get("created_at")
        archived = habit.get("archived_at")
        if isinstance(created, datetime) and tracking_date(created) > day:
            continue
        if isinstance(archived, datetime) and tracking_date(archived) <= day:
            continue
        if not habit.get("active", True) and not isinstance(archived, datetime):
            continue
        if scheduled(habit, day):
            not_done += 1
    return {"done": done, "not_done": not_done}
