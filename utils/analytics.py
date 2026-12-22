from collections import Counter
from datetime import timedelta
from bson import ObjectId

from utils.db import get_db
from utils.habit_days import checkins, today


def get_weekly_stats(user_id):
    db = get_db()
    uid = ObjectId(user_id)
    end = today()
    start = end - timedelta(days=6)
    habits = list(db.habits.find({"user_id": uid}, {"completions": 1, "active": 1}))
    return {
        "total_habits": sum(h.get("active", True) for h in habits),
        "completed_this_week": sum(start <= d <= end for h in habits for d in checkins(h)),
        "tasks_done": db.tasks.count_documents({"user_id": uid, "status": "done"}),
    }


def get_habit_chart_data(user_id, days=7):
    habits = get_db().habits.find({"user_id": ObjectId(user_id)}, {"completions": 1})
    counts = Counter(d for habit in habits for d in checkins(habit))
    dates = [today() - timedelta(days=i) for i in range(days - 1, -1, -1)]
    return {
        "labels": [d.strftime("%a" if days == 7 else "%b %d") for d in dates],
        "data": [counts[d] for d in dates],
    }
