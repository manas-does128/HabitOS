import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import mongomock
from bson import ObjectId
from flask import Flask, g

from routes.analytics_routes import analytics_bp
from routes.dashboard_routes import dashboard_bp
from routes.habit_routes import habit_bp
from routes.profile_routes import profile_bp
from routes.task_routes import task_bp
from utils.db import mongo
from utils.habit_days import streaks, tracking_date, utc_bounds

MONDAY = datetime(2026, 1, 5, 12)


def habit(days, *offsets):
    return dict(name="Class", category="Learning", color="#245b47",
                days_of_week=days, active=True, created_at=MONDAY - timedelta(days=7),
                completions=[MONDAY + timedelta(days=i) for i in offsets])


class StreakTest(unittest.TestCase):
    def test_monday_tuesday_preserved_through_sunday_and_pending_monday(self):
        days = ["Monday", "Tuesday"]
        for offset in range(2, 8):
            self.assertEqual(streaks([habit(days, 0, 1)], date(2026, 1, 5 + offset)), (2, 2))
        self.assertEqual(streaks([habit(days, 0, 1, 7)], date(2026, 1, 12)), (3, 3))

    def test_missing_a_scheduled_day_resets_current_but_keeps_best(self):
        days = ["Monday", "Tuesday"]
        self.assertEqual(streaks([habit(days, 0, 1)], date(2026, 1, 13)), (0, 2))
        self.assertEqual(streaks([habit(days, 0, 1, 8)], date(2026, 1, 13)), (1, 2))

    def test_one_week_between_scheduled_checkins(self):
        self.assertEqual(streaks([habit(["Monday"], 0, 7, 14)], date(2026, 1, 19)), (3, 3))
        self.assertEqual(streaks([habit(["Monday"], 0, 14)], date(2026, 1, 19)), (1, 1))

    def test_daily_before_today_duplicates_and_future_entries(self):
        self.assertEqual(streaks([habit([], 0, 1, 1, 2, 3, 5)], date(2026, 1, 9)), (4, 4))
        self.assertEqual(streaks([], MONDAY.date()), (0, 0))

    def test_rest_days_do_not_inflate_streaks(self):
        self.assertEqual(streaks([habit(["Monday"], 0, 1, 2)], date(2026, 1, 7)), (1, 1))

    def test_overall_day_counts_once_and_new_schedule_is_not_retroactive(self):
        first = habit(["Monday", "Tuesday", "Saturday"], 0, 1, 5)
        other = habit(["Monday", "Saturday"], 0, 5)
        added = habit(["Friday"])
        added["created_at"] = MONDAY + timedelta(days=5)
        self.assertEqual(streaks([first, other, added], date(2026, 1, 12)), (3, 3))
        self.assertEqual(streaks([first, other, habit(["Friday"])], date(2026, 1, 12)), (1, 2))


class StreakPagesTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__, template_folder=str(Path(__file__).parents[1] / "templates"))
        self.app.config.update(TESTING=True, SECRET_KEY="test")
        for bp in (dashboard_bp, habit_bp, profile_bp, task_bp, analytics_bp):
            self.app.register_blueprint(bp)
        for endpoint in ("auth.logout", "bundle.offer"):
            self.app.add_url_rule("/test/" + endpoint, endpoint=endpoint, view_func=lambda: "")
        self.db = mongomock.MongoClient().test
        replacement = patch.object(mongo, "db", self.db)
        replacement.start()
        self.addCleanup(replacement.stop)
        self.uid = ObjectId()
        self.db.users.insert_one(dict(_id=self.uid, username="Sam"))
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session.update(user_id=str(self.uid), username="Sam")
        self.day = date(2026, 1, 11)
        @self.app.before_request
        def set_day():
            g.habit_today = self.day

    def test_on_sunday_tasks_do_not_break_either_streak(self):
        self.db.habits.insert_one(dict(habit(["Monday", "Tuesday"], 0, 1), user_id=self.uid))
        self.db.tasks.insert_one(dict(user_id=self.uid, title="Read", priority="medium",
                                      due_date=datetime(2026, 1, 11), status="todo"))
        html = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn('id="sv-streak">2</span>', html)
        self.assertIn("No habits scheduled for today. Your 2-day streak is safe.", html)
        self.assertIn('class="task-title">Read', html)
        self.assertIn('2-day streak', self.client.get("/habits").get_data(as_text=True))
        self.assertIn('class="stat-value">2</span>', self.client.get("/profile").get_data(as_text=True))
        self.assertEqual(self.client.get("/analytics/day?date=2026-01-11").json["habits_not_done"], 0)

    def test_local_reset_check_undo_retry_and_history(self):
        self.day = date(2026, 1, 6)
        self.client.set_cookie("habitos_zone", "Asia/Kolkata")
        before_reset = datetime(2026, 1, 5, 20, 29, 59)
        item = habit(["Monday", "Tuesday"])
        item.update(user_id=self.uid, completions=[before_reset])
        oid = self.db.habits.insert_one(item).inserted_id
        path = "/habits/complete/" + str(oid)
        with patch("routes.habit_routes.datetime") as clock:
            clock.now.return_value = datetime(2026, 1, 5, 20, 30)
            for _ in range(2):
                self.assertEqual(self.client.post(path, data={"completed":"1"}).json["status"], "completed")
            self.assertEqual(len(self.db.habits.find_one()["completions"]), 2)
            self.assertIn('id="sv-streak">2</span>', self.client.get("/dashboard").get_data(as_text=True))
            data = self.client.get("/analytics/day?date=2026-01-06&series=1").json
            self.assertEqual([d["done"] for d in data["series"][-2:]], [1, 1])
            self.assertEqual(self.client.post(path).json["status"], "uncompleted")
            self.assertEqual(self.db.habits.find_one()["completions"], [before_reset])
            self.assertIn('1-day streak', self.client.get("/habits").get_data(as_text=True))

    def test_streak_holds_until_exactly_two_am_after_missed_day(self):
        with self.app.test_request_context(headers={"Cookie":"habitos_zone=Asia/Kolkata"}):
            # Monday was checked, Tuesday was missed. Midnight and 01:59 are still Tuesday.
            monday = habit(["Monday", "Tuesday"], 0)
            for minute in (0, 59):
                instant = datetime(2026, 1, 6, 19, 30) + timedelta(minutes=minute)
                self.assertEqual(tracking_date(instant), date(2026, 1, 6))
                self.assertEqual(streaks([monday], tracking_date(instant)), (1, 1))
            cutoff = datetime(2026, 1, 6, 20, 30)
            self.assertEqual(tracking_date(cutoff), date(2026, 1, 7))
            self.assertEqual(streaks([monday], tracking_date(cutoff)), (0, 1))
            monday["completions"].append(cutoff - timedelta(seconds=1))
            self.assertEqual(streaks([monday], tracking_date(cutoff)), (2, 2))

    def test_dst_bounds(self):
        with self.app.test_request_context(headers={"Cookie":"habitos_zone=America/New_York"}):
            for day, hours in ((date(2026, 3, 8), 23), (date(2026, 10, 31), 25)):
                start, end = utc_bounds(day)
                self.assertEqual(end - start, timedelta(hours=hours))
