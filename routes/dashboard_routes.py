from flask import Blueprint, render_template, session
from utils.auth import login_required, get_current_user
from utils.analytics import get_habit_chart_data
from utils.db import get_db
from routes.task_routes import safe_link
from bson import ObjectId
from datetime import datetime, timedelta
from models.habit_model import is_completed_today, get_completion_rate
from utils.helpers import calculate_streak as calc_streak

dashboard_bp = Blueprint("dashboard", __name__)

def _today_name():
    return datetime.utcnow().strftime("%A")

def _is_scheduled_today(habit):
    days = habit.get("days_of_week", [])
    if not days:
        return True
    return _today_name() in days

@dashboard_bp.route("/dashboard")
@login_required
def index():
    user = get_current_user()
    db = get_db()
    uid = ObjectId(session["user_id"])

    all_habits = list(db.habits.find({"user_id": uid, "active": True}))
    for habit in all_habits:
        habit["completed_today"] = is_completed_today(habit)
        habit["resource_url"] = safe_link(habit.get("resource_url"))
        habit["completion_rate"] = get_completion_rate(habit)

    # Filter to only today's scheduled habits for the dashboard widget
    todays_habits = [h for h in all_habits if _is_scheduled_today(h)]
    habits_done_today = sum(1 for h in todays_habits if h["completed_today"])

    all_completions = []
    for h in all_habits:
        all_completions.extend(h.get("completions", []))
    current_streak = calc_streak(all_completions)

    tasks       = list(db.tasks.find({"user_id": uid}, {"attachments.data": 0}).sort("created_at", -1).limit(5))
    tasks_todo  = db.tasks.count_documents({"user_id": uid, "status": {"$in": ["todo","started","in_progress"]}})
    tasks_done  = db.tasks.count_documents({"user_id": uid, "status": "done"})

    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_tasks = list(db.tasks.find({"user_id": uid, "due_date": {"$gte": today, "$lt": today + timedelta(days=1)}}, {"attachments.data": 0}).sort("created_at", -1))

    for task in today_tasks:
        task["website_url"] = safe_link(task.get("website_url"))

    habit_chart = get_habit_chart_data(session["user_id"])

    return render_template("dashboard.html",
        user=user,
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
