from flask import Blueprint, render_template, session, url_for
from utils.auth import login_required, get_current_user
from utils.analytics import get_habit_chart_data
from utils.db import get_db
from routes.task_routes import safe_link
from bson import ObjectId
from datetime import datetime, timedelta
from models.habit_model import is_completed_today, get_completion_rate
from utils.habit_days import checkins, scheduled, streaks, today

dashboard_bp = Blueprint("dashboard", __name__)

def next_step(day, habits, tasks):
    """Surface one useful action, then show the next scheduled day when caught up."""
    choices = []
    tomorrow = day + timedelta(days=1)
    for habit in habits:
        when = day if scheduled(habit, day) and not habit["completed_today"] else tomorrow
        if scheduled(habit, when):
            choices.append((when, habit.get("reminder_time") or "", habit["name"],
                            habit["resource_url"] or url_for("habits.index")))
    for task in tasks:
        if task["due_day"] and task["due_day"] <= tomorrow:
            choices.append((task["due_day"], task.get("reminder_time") or "", task["title"],
                            task["website_url"] or url_for("tasks.index", _anchor="task-" + str(task["_id"]))))
    if choices:
        when, clock, name, link = min(choices, key=lambda row: (row[0], row[1] or "99:99"))
        label = "Overdue" if when < day else "Tomorrow" if when > day else "Next up"
        return label, clock, name, link
    if tasks:
        first = tasks[0]
        return "Open task", "", first["title"], url_for("tasks.index", _anchor="task-" + str(first["_id"]))
    if not habits:
        return "Start here", "", "Schedule your first habit", url_for("habits.index")
    return "All caught up", "", "Plan your next task", url_for("tasks.index")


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
    fields = {key: 1 for key in ("title", "status", "priority", "due_date", "website_url", "reminder_time")}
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
        next_step=next_step(day, all_habits, open_tasks),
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
