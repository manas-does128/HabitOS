import os
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from bson import ObjectId
import mongomock
from flask import g
from app import create_app
from utils.db import mongo
from utils.analytics import weekly_review


class DailyUse(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'AUTH_PROVIDER': 'firebase', 'FIREBASE_API_KEY': 'test',
            'FIREBASE_PROJECT_ID': 'sample', 'SECRET_KEY': 'local-unit-test',
            'BUNDLE_MODE': 'off', 'ONESIGNAL_APP_ID': '', 'BUNDLE_KIT_B64': '', 'BUNDLE_KIT_PATH': ''})
        env.start()
        self.addCleanup(env.stop)
        with patch('app.init_db'):
            self.app = create_app()
        self.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
        self.db = mongomock.MongoClient().test
        db_patch = patch.object(mongo, 'db', self.db)
        db_patch.start()
        self.addCleanup(db_patch.stop)
        self.uid = ObjectId()
        self.db.users.insert_one(dict(_id=self.uid, username='Maya', email='maya@example.test'))
        self.client = self.app.test_client()
        with self.client.session_transaction() as s:
            s.update(user_id=str(self.uid), username='Maya', auth_provider='firebase')

    def add(self, title='A', **extra):
        return self.client.post('/tasks/add', data={'title':title, **extra})

    def change(self, tid, **values):
        return self.client.post('/tasks/update/' + tid, json=values)

    def test_free_slots_and_reopening(self):
        a, b = self.add().json['id'], self.add('B').json['id']
        self.assertEqual(self.add('C').status_code, 402)
        self.assertEqual(self.change(a, status='done').status_code, 200)
        self.assertEqual(self.add('C').status_code, 200)
        self.assertEqual(self.change(a, status='todo').status_code, 402)
        self.assertEqual(self.db.tasks.find_one({'title':'A'})['status'], 'done')
        self.assertEqual(self.change(b, status='done').status_code, 200)
        self.assertEqual(self.change(a, status='started').status_code, 200)
        task = self.db.tasks.find_one({'title':'A'})
        self.assertNotIn('completed_at', task)
        self.assertEqual(len(task['previous_completions']), 1)
        self.assertEqual(self.add('D').status_code, 402)

    def test_old_done_slots_and_paid_access(self):
        self.db.tasks.insert_one(dict(user_id=self.uid, title='Old', status='done', free_slot=str(self.uid)))
        self.assertEqual(self.add().status_code, 200)
        self.assertEqual(self.add().status_code, 200)
        self.db.bundle_orders.insert_one({'_id':'live:'+str(self.uid), 'status':'paid'})
        self.assertEqual(self.add().status_code, 200)

    def test_edit_validation_and_history(self):
        self.assertEqual(self.add(reminder_time='19:10').status_code, 400)
        self.assertEqual(self.add(due_date='2026-12-23',reminder_time='24:01').status_code, 400)
        tid = self.add(website_url='example.org').json['id']
        self.assertEqual(self.change(tid,title='   ').status_code,400)
        self.assertEqual(self.change(tid,priority='bad').status_code,400)
        self.assertEqual(self.change(tid,status='done').status_code,200)
        stamp = datetime(2026,1,4,20,40)
        self.db.tasks.update_one({'_id':ObjectId(tid)}, {'$set':{'completed_at':stamp}})
        self.assertEqual(self.change(tid,title='New',description='My notes',priority='high',
                                     due_date='2026-12-24',reminder_time='18:45').status_code,200)
        self.assertEqual(self.change(tid,status='done').status_code,200)
        row=self.db.tasks.find_one({'title':'New'})
        self.assertEqual(row['completed_at'],stamp)
        self.assertEqual(row['website_url'],'https://example.org')
        self.assertEqual(row['reminder_time'],'18:45')
        self.client.set_cookie('habitos_zone','Asia/Kolkata')
        self.assertEqual(self.client.get('/analytics/day?date=2026-01-05').json['tasks_done'],1)
        self.assertIn(b'Completed Jan 05, 2026',self.client.get('/tasks').data)
        self.assertEqual(self.change(tid,due_date='').status_code,200)
        self.assertFalse(self.db.tasks.find_one()['reminder_time'])
        other=self.db.tasks.insert_one(dict(user_id=ObjectId(),title='private')).inserted_id
        self.assertEqual(self.change(str(other),title='not mine').status_code,404)

    def test_report_skips_rest_and_unfinished_today(self):
        self.db.habits.insert_one(dict(user_id=self.uid, name='Read', active=True,
            days_of_week=['Monday','Wednesday'],created_at=datetime(2026,1,1),
            completions=[datetime(2026,1,5,12),datetime(2026,1,7,12),datetime(2026,1,12,12)]))
        self.db.tasks.insert_one(dict(user_id=self.uid,status='done',
            completed_at=datetime(2026,1,19,1,59),updated_at=datetime(2026,1,19,3)))
        with self.app.test_request_context('/analytics'):
            g.habit_today=date(2026,1,19)
            report=weekly_review(self.uid)
        self.assertEqual(report['recent'],dict(done=1,missed=1,tasks=1,rate=50))
        self.assertEqual(report['prior']['rate'],100)
        self.assertEqual(report['focus']['name'],'Read')
        self.assertIn(b'Your weekly review',self.client.get('/analytics').data)

    def test_export_only_my_data(self):
        self.db.tasks.insert_one(dict(user_id=self.uid,title='Report',attachments=[dict(name='notes',size=4,data=b'test')]))
        self.db.tasks.insert_one(dict(user_id=ObjectId(),title='Other'))
        self.db.habits.insert_one(dict(user_id=self.uid,name='Study',completions=[datetime(2026,1,2,14)]))
        response=self.client.get('/profile/export')
        self.assertIn('attachment',response.headers['Content-Disposition'])
        self.assertEqual(response.json['tasks'],[dict(title='Report',attachments=[dict(name='notes',size=4)])])
        self.assertEqual(response.json['habits'][0]['completions'],['2026-01-02T14:00:00+00:00'])
        self.assertEqual(self.app.test_client().get('/profile/export').status_code,302)

    def test_public_demo_without_kit_or_price(self):
        html=self.app.test_client().get('/bundle').data
        self.assertIn(b'sampleDay',html)
        self.assertIn(b'Start for free',html)
        self.assertNotIn(b'Starter Kit',html)
        self.assertNotIn(b'US$',html)
        self.assertNotIn('₹'.encode(),html)
        self.assertIn(b'Weekly review',self.client.get('/dashboard').data)

    def test_next_step_advances_to_tomorrow_after_finishing_today(self):
        day = date(2026, 1, 6)
        first = self.add('Finish project', due_date=day.isoformat(), reminder_time='09:00').json['id']
        self.add('Prepare slides', due_date=(day + timedelta(days=1)).isoformat(), reminder_time='08:00')
        with patch('routes.dashboard_routes.today', return_value=day):
            html = self.client.get('/dashboard').get_data(as_text=True)
            self.assertIn('Next up · 09:00', html)
            self.assertEqual(self.change(first, status='done').status_code, 200)
            html = self.client.get('/dashboard').get_data(as_text=True)
            self.assertIn('Tomorrow · 08:00', html)
            self.assertNotIn('Finish project', html)
            self.assertIn('Finish project', self.client.get('/tasks?status=done').get_data(as_text=True))

    def test_legacy_download_only_shown_to_previous_buyers(self):
        key = 'live:' + str(self.uid)
        self.db.bundle_orders.insert_one({'_id': key, 'status': 'paid'})
        with patch.dict(os.environ, {'BUNDLE_KIT_B64': 'JVBERi0xLjQK'}):
            self.assertIn(b'Download PDF', self.client.get('/bundle').data)
            self.db.bundle_orders.update_one({'_id': key}, {'$set': {'product': 'plus'}})
            self.assertNotIn(b'Download PDF', self.client.get('/bundle').data)

    def test_task_notification_once_on_due_date(self):
        self.db.push_devices.insert_one(dict(_id='sample',owner=self.uid,zone='Asia/Kolkata',
                                            since=datetime(2026,1,1)))
        for title,status,day in [('Reading','todo',5), ('Finished','done',5), ('Other day','todo',6)]:
            self.db.tasks.insert_one(dict(user_id=self.uid, title=title, status=status, due_date=datetime(2026,1,day),
                                          reminder_time='23:59'))
        now=datetime(2026,1,5,18,31,tzinfo=timezone.utc)
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now
        with patch.dict(os.environ,dict(ONESIGNAL_APP_ID='sample',ONESIGNAL_REST_API_KEY='test',REMINDER_CRON_SECRET='fixture')), \
                patch('routes.push.datetime',Clock), patch('routes.push.requests.post') as send:
            send.return_value.json.return_value={'id':'accepted'}
            for count in [1,0]:
                result=self.client.post('/push/dispatch',headers={'Authorization':'Bearer fixture'})
                self.assertEqual(result.json,{'sent':count,'failed':0})
            send.assert_called_once()
            body=send.call_args.kwargs['json']
            self.assertIn('Reading',body['headings']['en'])
            self.assertIn('/tasks#task-',body['url'])
