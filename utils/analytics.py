from collections import Counter
from datetime import datetime, timedelta
from bson import ObjectId

from utils.db import get_db
from utils.habit_days import checkins, scheduled, today, tracking_date, utc_bounds


def analytics_habits(user_id):
    """Share one snapshot across the review, charts and totals on a single page."""
    habits = list(get_db().habits.find({"user_id": ObjectId(user_id)}, {
        "completions": 1, "days_of_week": 1, "active": 1, "created_at": 1,
        "archived_at": 1, "name": 1}))
    for habit in habits:
        habit["completed_dates"] = checkins(habit)
    return habits


def get_weekly_stats(user_id, habits=None):
    db = get_db()
    uid = ObjectId(user_id)
    end = today()
    start = end - timedelta(days=6)
    if habits is None:
        habits = analytics_habits(uid)
    return {
        "total_habits": sum(h.get("active", True) for h in habits),
        "completed_this_week": sum(start <= d <= end for h in habits for d in checkins(h)),
        "tasks_done": db.tasks.count_documents({"user_id": uid, "status": "done"}),
    }


def get_habit_chart_data(user_id, days=7, habits=None):
    if habits is None:
        habits = get_db().habits.find({"user_id": ObjectId(user_id)}, {"completions": 1})
    counts = Counter(d for habit in habits for d in checkins(habit))
    dates = [today() - timedelta(days=i) for i in range(days - 1, -1, -1)]
    return {
        "labels": [d.strftime("%a" if days == 7 else "%b %d") for d in dates],
        "data": [counts[d] for d in dates],
    }


def completed_tasks_between(uid, start, end):
    """Use the legacy edit date only where no separate completion stamp exists."""
    window = {"$gte": start, "$lt": end}
    return get_db().tasks.count_documents({
        "user_id": uid, "status": "done",
        "$or": [{"completed_at": window},
                {"completed_at": None, "updated_at": window}],
    })


def weekly_review(user_id, habits=None):
    """Two adjacent seven-day windows ending before the current tracking day."""
    uid = ObjectId(user_id)
    end = today()
    first = end - timedelta(days=14)
    days = [{"day": first + timedelta(days=i), "done": 0, "missed": 0} for i in range(14)]
    focus = None
    if habits is None:
        habits = analytics_habits(uid)
    for habit in habits:
        completed = checkins(habit)
        created, archived = habit.get("created_at"), habit.get("archived_at")
        start = tracking_date(created) if isinstance(created, datetime) else first
        stop = tracking_date(archived) if isinstance(archived, datetime) else end
        if not habit.get("active", True) and not archived:
            stop = first
        missed = 0
        for i, row in enumerate(days):
            day = row["day"]
            if day in completed:
                row["done"] += 1
            elif start <= day < stop and scheduled(habit, day):
                row["missed"] += 1
                if i >= 7:
                    missed += 1
        if missed and habit.get("active", True) and (not focus or missed > focus["missed"]):
            focus = {"name": habit.get("name", "Habit"), "missed": missed}

    def summarize(rows):
        done = sum(row["done"] for row in rows)
        missed = sum(row["missed"] for row in rows)
        tasks = completed_tasks_between(uid, utc_bounds(rows[0]["day"])[0], utc_bounds(rows[-1]["day"])[1])
        return {"done": done, "missed": missed, "tasks": tasks,
                "rate": round(100 * done / (done + missed)) if done + missed else None}

    return {"days": days[7:], "recent": summarize(days[7:]), "prior": summarize(days[:7]), "focus": focus}
