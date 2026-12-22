"""Translate MongoDB's UTC timestamps to 2 AM tracking days for the current device."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import g, has_request_context, request

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
ONE_DAY = timedelta(days=1)
RESET = time(2)


def device_zone():
    if not has_request_context():
        return timezone.utc
    if "habit_zone" not in g:
        try:
            g.habit_zone = ZoneInfo(request.cookies.get("habitos_zone", "UTC"))
        except (ValueError, ZoneInfoNotFoundError, OSError):
            g.habit_zone = timezone.utc
    return g.habit_zone


def tracking_date(stamp, zone=None):
    """01:59 belongs to yesterday, 02:00 belongs to the new local day."""
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    local = stamp.astimezone(zone or device_zone())
    return local.date() - ONE_DAY if local.time() < RESET else local.date()


def today():
    if not has_request_context():
        return tracking_date(datetime.now(timezone.utc))
    if "habit_today" not in g:
        g.habit_today = tracking_date(datetime.now(timezone.utc))
    return g.habit_today


def utc_bounds(day):
    """Half-open interval of naive UTC timestamps, including 23/25-hour days."""
    zone = device_zone()

    def boundary(d):
        return datetime.combine(d, RESET, zone).astimezone(timezone.utc).replace(tzinfo=None)
    return boundary(day), boundary(day + ONE_DAY)


def checkins(habit):
    if "completed_dates" in habit:
        return habit["completed_dates"]
    return {tracking_date(c) for c in habit.get("completions", []) if isinstance(c, datetime)}


def scheduled(habit, day):
    days = habit.get("days_of_week")
    return not days or DAYS[day.weekday()] in days


def streaks(habits, through=None):
    """Current and longest runs. A scheduled day earns at most one credit."""
    through = through or today()
    earned = set()
    schedules = []
    for habit in habits:
        dates = checkins(habit)
        created = habit.get("created_at")
        start = tracking_date(created) if isinstance(created, datetime) else date.min
        schedules.append((start, habit))
        earned.update(d for d in dates if d <= through and scheduled(habit, d))

    def missed_between(first, end):
        # A weekly schedule must repeat within seven days. Avoid scanning entire
        # years between sparse check-ins or across a long break.
        for start, habit in schedules:
            first_due = max(first, start)
            for offset in range(min(7, (end - first_due).days)):
                if scheduled(habit, first_due + timedelta(days=offset)):
                    return True
        return False

    previous = None
    run = best = 0
    for day in sorted(earned):
        if previous and missed_between(previous + ONE_DAY, day):
            run = 0
        run += 1
        best = max(best, run)
        previous = day
    # The user still has the rest of today to check in.
    if previous and missed_between(previous + ONE_DAY, through):
        run = 0
    return run, best
