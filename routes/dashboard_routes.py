from flask import Blueprint, render_template, session
from utils.auth import login_required, get_current_user
from utils.analytics import get_habit_chart_data
from utils.db import get_db
from routes.task_routes import safe_link
from bson import ObjectId
from datetime import datetime, timedelta
from models.habit_model import is_completed_today, get_completion_rate
from utils.habit_days import checkins, scheduled, streaks, today

dashboard_bp = Blueprint("dashboard", __name__)

@dashboard_bp.route("/dashboard")
@login_required
def index():
    user = get_current_user()
    db = get_db()
    uid = ObjectId(session["user_id"])

    all_habits = list(db.habits.find({"user_id": uid, "active": True}))
    for habit in all_habits:
        habit["completed_dates"] = checkins(habit)
        habit["completed_today"] = is_completed_today(habit)
        habit["resource_url"] = safe_link(habit.get("resource_url"))
        habit["completion_rate"] = get_completion_rate(habit)

    # Filter to only today's scheduled habits for the dashboard widget
    todays_habits = [h for h in all_habits if scheduled(h, today())]
    habits_done_today = sum(1 for h in todays_habits if h["completed_today"])

    current_streak, _ = streaks(all_habits)

    tasks       = list(db.tasks.find({"user_id": uid}, {"attachments.data": 0}).sort("created_at", -1).limit(5))
    tasks_todo  = db.tasks.count_documents({"user_id": uid, "status": {"$in": ["todo","started","in_progress"]}})
    tasks_done  = db.tasks.count_documents({"user_id": uid, "status": "done"})

    # Task due dates are stored as date-only values at midnight.
    due_day = datetime.combine(today(), datetime.min.time())
    today_tasks = list(db.tasks.find({"user_id": uid, "due_date": {"$gte": due_day, "$lt": due_day + timedelta(days=1)}}, {"attachments.data": 0}).sort("created_at", -1))

    for task in today_tasks:
        task["website_url"] = safe_link(task.get("website_url"))

    habit_chart = get_habit_chart_data(session["user_id"])

    return render_template("dashboard.html",
        user=user,
        tracking_day=today(),
        habits=todays_habits,           # only today's scheduled habits
        total_habits=len(todays_habits),
        habits_done_today=habits_done_today,
        current_streak=current_streak,
        tasks=tasks,
        today_tasks=today_tasks,
        tasks_todo=tasks_todo,
        tasks_done=tasks_done,
        habit_chart=habit_chart,
    )
