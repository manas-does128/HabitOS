from flask import Blueprint, render_template, session
from utils.auth import login_required, get_current_user
from utils.analytics import get_habit_chart_data
from utils.db import get_db
from routes.task_routes import safe_link
from bson import ObjectId
from datetime import datetime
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

    # The list spans every due date. Daily progress still counts only tasks due today.
    day = today()
    open_tasks = []
    due_today = done_today = tasks_done = 0
    fields = {key: 1 for key in ("title", "status", "priority", "due_date", "website_url")}
    for task in db.tasks.find({"user_id": uid}, fields).sort("created_at", -1):
        due = task.get("due_date")
        task["due_day"] = due.date() if isinstance(due, datetime) else None
        done = task.get("status") == "done"
        if task["due_day"] == day:
            due_today += 1
            done_today += int(done)
        if done:
            tasks_done += 1
            continue
        task["website_url"] = safe_link(task.get("website_url"))
        open_tasks.append(task)
    open_tasks.sort(key=lambda task: task["due_day"] or datetime.max.date())

    habit_chart = get_habit_chart_data(session["user_id"])

    return render_template("dashboard.html",
        user=user,
        tracking_day=day,
        habits=todays_habits,           # only today's scheduled habits
        total_habits=len(todays_habits),
        habits_done_today=habits_done_today,
        current_streak=current_streak,
        open_tasks=open_tasks,
        due_today=due_today,
        tasks_done_today=done_today,
        tasks_todo=len(open_tasks),
        tasks_done=tasks_done,
        habit_chart=habit_chart,
    )
