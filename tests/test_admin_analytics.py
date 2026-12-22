import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import mongomock
from bson import ObjectId
from pymongo.errors import OperationFailure

from app import create_app
from utils.db import mongo
from utils.retention import build_report, record_day, report_day, tracking_start


class AdminAnalyticsTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, dict(AUTH_PROVIDER="firebase", ADMIN_ANALYTICS_EMAIL="owner@example.test",
            FIREBASE_PROJECT_ID="sample", FIREBASE_API_KEY="test", SECRET_KEY="testing-only",
            BUNDLE_MODE="off", ONESIGNAL_APP_ID="", UPI_REVIEWER_EMAILS="other@example.test"))
        env.start()
        self.addCleanup(env.stop)
        with patch("app.init_db"):
            self.app = create_app()
        self.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
        self.db = mongomock.MongoClient().test
        db_patch = patch.object(mongo, "db", self.db)
        db_patch.start()
        self.addCleanup(db_patch.stop)
        self.now = datetime.now(timezone.utc).replace(hour=12, minute=0)
        self.owner = self.add("Owner@example.test", 60)
        self.user = self.add("other@example.test", 8)
        self.client = self.app.test_client()

    def add(self, email, age):
        return self.db.users.insert_one(dict(username="Alex", email=email, email_verified=True,
            firebase_uid=str(ObjectId()), created_at=self.now - timedelta(days=age))).inserted_id

    def sign_in(self, uid, provider="firebase"):
        with self.client.session_transaction() as s:
            s.clear()
            s.update(user_id=str(uid), username="Alex", auth_provider=provider)

    def test_route_and_navigation_are_owner_only(self):
        path = "/admin/analytics"
        self.assertEqual(self.client.get(path).status_code, 302)
        self.sign_in(self.user)
        with self.client.session_transaction() as s:
            s.update(email="owner@example.test", is_admin=True)
        self.assertEqual(self.client.get(path + "?admin=1").status_code, 403)
        self.assertNotIn(path.encode(), self.client.get("/profile").data)
        self.sign_in(self.owner, "legacy")
        self.assertEqual(self.client.get(path).status_code, 302)
        self.sign_in(self.owner)
        self.assertIn(path.encode(), self.client.get("/profile").data)
        self.assertIn(path.encode(), self.client.get("/dashboard").data)
        page = self.client.get(path)
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Day 7 by signup date", page.data)
        self.assertIn(b"Collecting data", page.data)
        self.assertNotIn(b"other@example.test", page.data)
        self.assertNotIn(str(self.user).encode(), page.data)
        self.assertIn("no-store", page.headers["Cache-Control"])
        self.db.users.update_one({"_id": self.owner}, {"$set": {"email_verified": False}})
        self.assertEqual(self.client.get(path).status_code, 403)

    def test_missing_config_duplicate_or_unlinked_owner_denied(self):
        self.sign_in(self.owner)
        with patch.dict(self.app.config, ADMIN_ANALYTICS_EMAIL=""):
            self.assertEqual(self.client.get("/admin/analytics").status_code, 403)
        duplicate = self.add("owner@example.test", 3)
        self.assertEqual(self.client.get("/admin/analytics").status_code, 403)
        self.db.users.delete_one({"_id": duplicate})
        self.db.users.update_one({"_id": self.owner}, {"$unset": {"firebase_uid": ""}})
        self.assertEqual(self.client.get("/admin/analytics").status_code, 403)

    def test_real_views_only_and_one_row_per_account(self):
        self.client.get("/bundle")
        self.sign_in(self.user)
        self.client.get("/dashboard", headers={"Sec-Purpose": "prefetch"})
        self.client.get("/dashboard", headers={"Sec-Fetch-Dest": "empty"})
        self.client.get("/tasks/all")
        self.client.get("/analytics/data")
        self.assertEqual(self.db.account_days.count_documents({}), 0)
        self.assertEqual(self.client.post("/activity/resume", headers={"X-HabitOS-View": "unknown"}).status_code, 400)
        self.client.get("/dashboard")
        self.sign_in(self.user)
        self.client.get("/dashboard")
        self.client.post("/activity/resume", headers={"X-HabitOS-View": "tasks"})
        tid = self.client.post("/tasks/add", data={"title": "Personal item"}).json["id"]
        self.client.post("/tasks/update/" + tid, json={"status": "done"})
        self.assertEqual(self.db.account_days.count_documents({}), 1)
        row = self.db.account_days.find_one()
        self.assertTrue(row["dashboard"] and row["tasks"] and row["finished"])
        self.assertNotIn("Personal item", str(row))
        self.assertNotIn("example.test", str(row))

    def test_retention_denominators_complete_days_and_promo_exclusion(self):
        missing = self.add("missing@example.test", 8)
        ongoing = self.add("ongoing@example.test", 7)
        new = self.add("new@example.test", 0)
        veteran = self.add("veteran@example.test", 31)
        old = self.add("prior@example.test", 42)
        for key, provider in [("live:"+str(self.user), "paypal"), ("live:"+str(new), "promo"),
                              ("live:"+str(self.owner), "upi"), ("sandbox:"+str(missing), "paypal")]:
            self.db.bundle_orders.insert_one(dict(_id=key, provider=provider, status="paid"))
        with self.app.app_context():
            tracking_start(self.db, self.now - timedelta(days=40))
            for uid, ago in [(self.user, 1), (self.user, 1), (self.user, 7), (missing, 2),
                             (ongoing, 0), (veteran, 1), (old, 12), (new, 0), (self.owner, 0)]:
                record_day(self.db, uid, self.now - timedelta(days=ago), "dashboard")
            r = build_report(self.db, self.owner, self.now)
        self.assertEqual((r["total"], r["daily"], r["weekly"], r["new"]), (6, 2, 5, 1))
        self.assertEqual((r["paid"], r["promos"]), (1, 1))
        one, seven, thirty = r["retention"]
        self.assertEqual((one["returned"], one["eligible"]), (1, 4))
        self.assertEqual((seven["returned"], seven["eligible"]), (1, 3))
        self.assertEqual((thirty["returned"], thirty["eligible"]), (1, 1))
        self.assertEqual(r["cohorts"][1]["returned"], 1)
        self.assertIsNone(r["cohorts"][0]["returned"])
        self.assertEqual(r["features"][0][1], 5)

    def test_cutoff_and_not_yet_measured_days(self):
        reset = datetime(2026, 5, 7, 20, 30, tzinfo=timezone.utc)
        self.assertEqual(report_day(reset).isoformat(), "2026-05-08")
        self.assertEqual(report_day(reset - timedelta(seconds=1)).isoformat(), "2026-05-07")
        with self.app.app_context():
            r = build_report(self.db, self.owner, self.now)
        self.assertTrue(all(item["rate"] is None for item in r["retention"]))
        self.assertIsNone(r["trend"][-2]["active"])
        self.assertEqual(r["trend"][-1]["active"], 0)

    def test_selected_day_lists_each_account_once_and_only_after_signup(self):
        self.db.users.update_one({"_id": self.user}, {"$set": {"username": "UsedOnce"}})
        self.add("later@example.test", 0)
        idle = self.add("idle@example.test", 6)
        self.db.users.update_one({"_id": idle}, {"$set": {"username": "IdleMember"}})
        previous = self.now - timedelta(days=2)
        with self.app.app_context():
            tracking_start(self.db, previous - timedelta(days=1))
            for module in ("tasks", "habits", "dashboard", "tasks"):
                record_day(self.db, self.user, previous, module)
            record_day(self.db, idle, self.now, "dashboard")
        self.sign_in(self.owner)
        path = "/admin/analytics?day=" + report_day(previous).isoformat()
        html = self.client.get(path).get_data(as_text=True)
        self.assertIn("1 of 2 accounts", html)
        self.assertEqual(html.count("UsedOnce"), 1)
        self.assertIn('UsedOnce</th><td class="used">Used', html)
        self.assertIn('IdleMember</th><td class="unused">No activity', html)
        self.assertEqual(self.client.get("/admin/analytics?day=2000-01-01").status_code, 400)
        self.assertEqual(self.client.get("/admin/analytics?day=invalid").status_code, 400)
        self.sign_in(self.user)
        self.assertEqual(self.client.get(path).status_code, 403)

    def test_sign_in_alone_does_not_record_activity(self):
        self.sign_in(self.user)
        self.client.get("/login")
        self.client.get("/")
        self.assertEqual(self.db.account_days.count_documents({}), 0)

    def test_failed_analytics_write_does_not_break_today(self):
        self.sign_in(self.user)
        with patch("routes.admin_analytics.record_day", side_effect=OperationFailure("test")):
            self.assertEqual(self.client.get("/dashboard").status_code, 200)
        self.client.get("/dashboard")
        self.assertEqual(self.db.account_days.count_documents({}), 1)
