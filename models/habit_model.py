from datetime import datetime, timedelta
from utils.habit_days import checkins, today
from bson import ObjectId

def create_habit(user_id, name, category, description="", frequency="daily", color="#7c3aed"):
    return {
        "user_id": ObjectId(user_id),
        "name": name,
        "category": category,
        "description": description,
        "frequency": frequency,
        "color": color,
        "completions": [],
        "streak": 0,
        "created_at": datetime.utcnow(),
        "active": True
    }

def is_completed_today(habit):
    return today() in checkins(habit)


def get_completion_rate(habit, days=30):
    end = today()
    start = end - timedelta(days=days - 1)
    return round(sum(start <= d <= end for d in checkins(habit)) / days * 100, 1)
