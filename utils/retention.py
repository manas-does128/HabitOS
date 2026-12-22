"""Daily unique accounts. One reporting time zone keeps travel and device changes
from moving a signup to a different day in the owner's report.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import current_app
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from utils.habit_days import tracking_date

ZONE = ZoneInfo("Asia/Kolkata")
MODULES = {"dashboard": "Today", "habits": "Habits", "tasks": "Tasks",
           "analytics": "Analytics", "profile": "Profile"}
ACTIVITIES = {**MODULES, "checkin": "Checked in a habit", "finished": "Finished a task"}
ONE_DAY = timedelta(days=1)


def report_day(stamp):
    return tracking_date(stamp, ZONE)


def tracking_start(db, now):
    # Persist the rollout boundary once, including across redeploys and restarts.
    if "activity_start" not in current_app.extensions:
        db.account_days.create_index("expires_at", expireAfterSeconds=0)
        row = db.analytics_meta.find_one_and_update(
            {"_id": "account_days"}, {"$setOnInsert": {"started_at": now}},
            upsert=True, return_document=ReturnDocument.AFTER)
        current_app.extensions["activity_start"] = report_day(row["started_at"])
    return current_app.extensions["activity_start"]


def record_day(db, uid, now, module, action=None):
    tracking_start(db, now)
    day = report_day(now).isoformat()
    key = {"_id": day + ":" + str(uid)}
    flags = {module: True}
    if action:
        flags[action] = True
    update = {"$set": flags, "$setOnInsert": {
        "day": day, "uid": uid, "expires_at": now + timedelta(days=75)}}
    try:
        db.account_days.update_one(key, update, upsert=True)
    except DuplicateKeyError:
        db.account_days.update_one(key, update)


def build_report(db, owner_id, now, selected=None, page=1):
    today = report_day(now)
    started = tracking_start(db, now)
    week_start = today - timedelta(days=6)
    first_return = max(started, today - timedelta(days=30))
    selected = selected if selected and first_return <= selected <= today else today
    # Never load credentials, planner content or payment references.
    names = {}
    members = {}
    verified = 0
    signups = Counter()
    for user in db.users.find({"_id": {"$ne": owner_id}}, {"created_at": 1, "email_verified": 1, "username": 1}):
        stamp = user.get("created_at")
        joined = report_day(stamp) if isinstance(stamp, datetime) else None
        members[user["_id"]] = joined
        if joined and joined <= selected:
            names[user["_id"]] = user.get("username") or "Member"
        verified += int(user.get("email_verified") is True)
        if joined and joined >= first_return - timedelta(days=30):
            signups[joined] += 1

    paid = promos = 0
    live_keys = {"live:" + str(uid) for uid in members}
    for order in db.bundle_orders.find({"status": "paid", "_id": {"$regex": "^live:"}}, {"provider": 1}):
        if order["_id"] in live_keys:
            if order.get("provider") == "promo":
                promos += 1
            else:
                paid += 1

    active = Counter()
    seen = set()
    weekly = set()
    used = defaultdict(set)
    returns = Counter()
    # ISO prefix range uses the built-in _id index. An account appears at most
    # once per day, even when several modules and devices are used.
    window = {"$gte": first_return.isoformat() + ":", "$lt": (today + ONE_DAY).isoformat() + ":"}
    for row in db.account_days.find({"_id": window}):
        uid = row["uid"]
        if uid not in members:
            continue
        day = date.fromisoformat(row["day"])
        if day == selected:
            seen.add(uid)
            names.setdefault(uid, "Member")
        if day >= week_start:
            active[day] += 1
            weekly.add(uid)
            for key in ACTIVITIES:
                if row.get(key):
                    used[key].add(uid)
        joined = members[uid]
        if joined and joined >= started:
            returns[(joined, (day - joined).days)] += 1

    retention = []
    for offset in (1, 7, 30):
        eligible = returned = 0
        for joined, count in signups.items():
            target = joined + timedelta(days=offset)
            if joined >= started and first_return <= target < today:
                eligible += count
                returned += returns[joined, offset]
        retention.append(dict(offset=offset, eligible=eligible, returned=returned,
                              rate=round(returned * 100 / eligible, 1) if eligible else None))

    cohorts = []
    for joined in sorted(signups, reverse=True):
        target = joined + timedelta(days=7)
        if joined >= started and first_return <= target <= today + timedelta(days=7):
            cohorts.append(dict(joined=joined, size=signups[joined], target=target,
                                returned=returns[joined, 7] if target <= today else None))

    trend = []
    for n in range(7):
        day = week_start + timedelta(days=n)
        trend.append(dict(day=day, active=active[day] if day >= started else None, new=signups[day]))
    peak = max(1, *(max(row["active"] or 0, row["new"]) for row in trend))
    # A single yes/no for each account. Never display a login or session log.
    labels = Counter(name.casefold() for name in names.values())
    rows = []
    for uid, name in names.items():
        if labels[name.casefold()] > 1:
            name = f"{name} · {str(uid)[-6:]}"
        rows.append((name, uid in seen))
    rows.sort(key=lambda row: (not row[1], row[0].casefold()))
    pages = max(1, (len(rows) + 19) // 20)
    page = max(1, min(pages, page))
    return dict(today=today, started=started, updated=now.astimezone(ZONE), total=len(members),
                selected=selected, earliest=first_return, accounts=rows[(page-1)*20:page*20],
                page=page, pages=pages, used_count=len(seen), member_count=len(rows),
                verified=verified, paid=paid, promos=promos, new=signups[today],
                daily=active[today], weekly=len(weekly), trend=trend, peak=peak,
                features=[(label, len(used[key])) for key, label in ACTIVITIES.items()],
                retention=retention, cohorts=cohorts)
