from datetime import datetime, timedelta
from bson import ObjectId
import json

class JSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

def get_week_dates():
    today = datetime.utcnow().date()
    start = today - timedelta(days=today.weekday())
    return [start + timedelta(days=i) for i in range(7)]

def get_month_dates():
    today = datetime.utcnow()
    start = today.replace(day=1)
    days = (today - start).days + 1
    return [start + timedelta(days=i) for i in range(days)]

def format_date(dt):
    if isinstance(dt, str):
        return dt
    return dt.strftime("%Y-%m-%d") if dt else ""
