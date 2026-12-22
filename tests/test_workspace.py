import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import mongomock
from bson import ObjectId
from flask import Flask

from models.habit_model import get_completion_rate
from routes.dashboard_routes import dashboard_bp
from routes.habit_routes import habit_bp
from routes.task_routes import task_bp
from utils.db import mongo
from utils.habit_days import today


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__, template_folder=str(Path(__file__).parents[1] / 'templates'))
        app.config.update(TESTING=True, SECRET_KEY='local-only')
        for blueprint in (dashboard_bp, habit_bp, task_bp):
            app.register_blueprint(blueprint)
        for endpoint in ('analytics.index', 'profile.index', 'auth.logout', 'bundle.offer'):
            app.add_url_rule('/test/' + endpoint, endpoint=endpoint, view_func=lambda: '')
        self.db = mongomock.MongoClient().test
        mock_db = patch.object(mongo, 'db', self.db)
        mock_db.start()
        self.addCleanup(mock_db.stop)
        self.uid = ObjectId()
        self.db.users.insert_one(dict(_id=self.uid, username='Maya'))
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session.update(user_id=str(self.uid), username='Maya')

    def test_checkin_history_and_rate_boundaries(self):
        now = datetime.combine(today(), datetime.min.time()) + timedelta(hours=12)
        dates = [now - timedelta(days=i) for i in range(31)]
        habit = dict(user_id=self.uid, name='Read', active=True, color='#478369',
                     category='Learning', completions=dates + [now])
        self.assertEqual(get_completion_rate(habit), 100)
        self.assertEqual(get_completion_rate(dict(completions=[dates[-1]])), 0)
        self.db.habits.insert_one(habit)
        html = self.client.get('/habits').get_data(as_text=True)
        self.assertEqual(html.count('role="listitem"'), 7)
        self.assertEqual(html.count('class="logged '), 7)

    def test_today_renders_saved_links_and_updates_progress(self):
        self.db.habits.insert_one(dict(user_id=self.uid, name='Class', active=True,
            resource_url='example.org/class', category='Learning', color='#478369'))
        task = dict(user_id=self.uid, title='Project', due_date=datetime.combine(today(), datetime.min.time()),
                    website_url='https://example.org/project', priority='medium', status='started')
        task_id = self.db.tasks.insert_one(task).inserted_id
        html = self.client.get('/dashboard').get_data(as_text=True)
        self.assertIn('href="https://example.org/class"', html)
        self.assertIn('href="https://example.org/project"', html)
        self.assertIn('0 of 2 complete', html)
        endpoint = '/tasks/update/' + str(task_id)
        self.assertIn('data-task-update="' + endpoint + '"', html)
        self.assertEqual(self.client.post(endpoint, json={'status':'done'}).status_code, 200)
        self.assertIn('1 of 2 complete', self.client.get('/dashboard').get_data(as_text=True))

    def test_dashboard_open_tasks_across_dates_and_completed_history(self):
        day = datetime.combine(today(), datetime.min.time())
        for title, due, status in [('Late work', day-timedelta(days=1), 'started'),
                                   ('Future work', day+timedelta(days=2), 'in_progress'),
                                   ('Unscheduled work', None, 'todo'), ('Finished work', day, 'done')]:
            self.db.tasks.insert_one(dict(user_id=self.uid, title=title, due_date=due,
                                          priority='medium', status=status, created_at=day))
        html = self.client.get('/dashboard').get_data(as_text=True)
        self.assertLess(html.index('Late work'), html.index('Future work'))
        self.assertLess(html.index('Future work'), html.index('Unscheduled work'))
        self.assertNotIn('Finished work', html)
        self.assertIn('1 of 1 complete', html)
        self.assertIn('/tasks?status=done', html)
        board = self.client.get('/tasks?status=done').get_data(as_text=True)
        self.assertIn('Finished work', board)
        self.assertIn('value="done" selected', board)
