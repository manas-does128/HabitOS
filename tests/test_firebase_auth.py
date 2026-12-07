import os
import unittest
from unittest.mock import patch, Mock
from datetime import datetime
import mongomock
import requests
from bson import ObjectId

os.environ.update(AUTH_PROVIDER='firebase', FIREBASE_API_KEY='test-key', FIREBASE_PROJECT_ID='test-project',
                  SECRET_KEY='test-secret-for-unit-tests-only-0123456789', BUNDLE_MODE='off', BUNDLE_ORIGIN='https://example.test')
from app import create_app
from utils import db as db_module
from utils import firebase_auth as firebase
from models.user_model import create_user
from routes.firebase_routes import _link


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().habitos
        with patch('app.init_db'):
            self.app = create_app()
        self.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
        self.db_patch = patch.object(db_module.mongo, 'db', self.db)
        self.db_patch.start()
        self.client = self.app.test_client()
        self.provider = patch('utils.firebase_auth.call')
        self.call = self.provider.start()
        self.call.side_effect = self.response
        self.verified = False
        self.email = 'learner@example.com'
        self.uid = 'firebase-uid'

    def tearDown(self):
        self.provider.stop()
        self.db_patch.stop()

    def response(self, action, payload):
        if action in {'signInWithPassword', 'signUp'}:
            return {'idToken':'test-token', 'localId':self.uid, 'email':self.email}
        if action == 'lookup':
            return {'users':[{'localId':self.uid, 'email':self.email, 'emailVerified':self.verified, 'displayName':'Learner'}]}
        return {}

    def post(self, path='/login', **fields):
        self.client.get(path)
        with self.client.session_transaction() as session:
            csrf = session['auth_csrf']
        return self.client.post(path, data={'auth_csrf':csrf, **fields})

    def sign_in(self, **extra):
        return self.post(identifier=self.email, password='long-password', **extra)

    def test_unverified_cannot_access_app(self):
        self.assertEqual(self.sign_in().status_code, 200)
        with self.client.session_transaction() as s:
            self.assertNotIn('user_id', s)
        self.assertEqual(self.db.users.count_documents({}), 0)
        self.assertIn('/login', self.client.get('/dashboard').location)

    def test_truthy_string_does_not_count_as_verification(self):
        self.verified = "false"
        self.sign_in()
        with self.client.session_transaction() as s:
            self.assertNotIn('user_id', s)

    def test_verified_user_can_login(self):
        self.verified = True
        result = self.sign_in()
        self.assertEqual(result.status_code, 302)
        user = self.db.users.find_one({'email':self.email})
        self.assertTrue(user['email_verified'])
        self.assertNotIn('password', user)
        with self.client.session_transaction() as s:
            self.assertEqual(s['user_id'], str(user['_id']))
            self.assertNotIn('idToken', s)

    def test_existing_data_and_paid_access_retained(self):
        original = create_user('Existing', self.email, 'long-password')
        uid = self.db.users.insert_one(original).inserted_id
        self.db.habits.insert_one({'user_id':uid,'name':'Study'})
        self.db.bundle_orders.insert_one({'_id':'live:'+str(uid), 'status':'paid'})
        self.verified = True
        self.sign_in()
        self.assertEqual(self.db.users.find_one({'email':self.email})['_id'], uid)
        self.assertEqual(self.db.habits.find_one()['user_id'], uid)
        self.assertEqual(self.db.bundle_orders.count_documents({}), 1)
        self.assertNotIn('password', self.db.users.find_one({'_id':uid}))

    def test_legacy_migration_requires_email_confirmation(self):
        self.db.users.insert_one(create_user('Old', self.email, 'long-password'))
        def response(action, payload):
            if action == 'signInWithPassword':
                raise firebase.AuthError('INVALID_LOGIN_CREDENTIALS')
            return self.response(action,payload)
        self.call.side_effect=response
        self.sign_in()
        self.assertTrue(any(c.args[0]=='signUp' for c in self.call.call_args_list))
        with self.client.session_transaction() as s:
            self.assertNotIn('user_id',s)
        self.assertFalse(self.db.users.find_one()['email_verified'])

    def test_wrong_legacy_password_does_not_create_remote_account(self):
        self.db.users.insert_one(create_user('Old',self.email,'different-password'))
        self.call.side_effect=firebase.AuthError('INVALID_LOGIN_CREDENTIALS')
        self.assertEqual(self.sign_in().status_code,400)
        self.assertEqual(self.call.call_count,1)

    def test_linked_identity_cannot_be_replaced(self):
        self.db.users.insert_one({'email':self.email,'username':'Old','firebase_uid':'other-uid'})
        self.verified=True
        self.assertEqual(self.sign_in().status_code,400)
        self.assertEqual(self.db.users.find_one()['firebase_uid'],'other-uid')

    def test_repeated_first_login_does_not_duplicate_user(self):
        self.verified=True
        self.sign_in()
        self.client.get('/logout')
        self.sign_in()
        self.assertEqual(self.db.users.count_documents({}),1)

    def test_csrf_required(self):
        self.assertEqual(self.client.post('/login',data={'identifier':self.email,'password':'pw'}).status_code,400)
        self.call.assert_not_called()

    def test_resend_requires_password_and_never_logs_in(self):
        self.sign_in(action='resend')
        self.assertTrue(any(c.args[0]=='sendOobCode' for c in self.call.call_args_list))
        with self.client.session_transaction() as s:
            self.assertNotIn('user_id',s)

    def test_signup_send_failure_keeps_retry_possible(self):
        def response(action,payload):
            if action=='sendOobCode': raise firebase.AuthError('UNAVAILABLE')
            return self.response(action,payload)
        self.call.side_effect=response
        result=self.post('/register',username='Learner',email=self.email,password='long-password',confirm_password='long-password')
        page=self.client.get(result.location)
        self.assertIn(b"couldn",page.data)
        self.assertIn(b'Resend verification email',page.data)
        self.assertEqual(self.db.users.count_documents({}),0)

    def test_legacy_verification_link_cannot_grant_access(self):
        from itsdangerous import URLSafeTimedSerializer
        self.db.users.insert_one(create_user('Old',self.email,'long-password'))
        token=URLSafeTimedSerializer(self.app.secret_key,salt='habitos-email-verification').dumps(self.email)
        self.client.get('/verify-email/'+token)
        self.assertFalse(self.db.users.find_one()['email_verified'])

    def test_old_session_is_forced_to_reauthenticate(self):
        with self.client.session_transaction() as s:
            s.update(user_id=str(ObjectId()), username='Old')
        self.assertIn('/login',self.client.get('/dashboard').location)

    def test_password_change_uses_firebase(self):
        self.verified=True
        self.sign_in()
        with self.client.session_transaction() as s:
            s['auth_csrf']='csrf-token'
        result=self.client.post('/profile/change-password',data={'auth_csrf':'csrf-token','current_password':'long-password','new_password':'new-password','confirm_password':'new-password'})
        self.assertIn('/login',result.location)
        self.assertTrue(any(c.args[0]=='update' and c.args[1].get('password')=='new-password' for c in self.call.call_args_list))
        with self.client.session_transaction() as s:
            self.assertNotIn('user_id',s)

    def test_invalid_confirmation_password_rejected_before_remote_call(self):
        result=self.post('/register',username='Learner',email=self.email,password='long-password',confirm_password='bad')
        self.assertEqual(result.status_code,400)
        self.call.assert_not_called()

    def test_auth_pages_skip_unneeded_scripts_and_do_not_cache(self):
        page=self.client.get('/login')
        self.assertNotIn(b'chart.umd',page.data)
        self.assertNotIn(b'OneSignalSDK',page.data)
        self.assertEqual(page.headers['Cache-Control'],'no-store')

    def test_account_rate_limit(self):
        for _ in range(10): self.sign_in()
        self.call.reset_mock()
        self.assertEqual(self.sign_in().status_code,400)
        self.call.assert_not_called()

    def test_provider_failure_does_not_grant_session(self):
        self.call.side_effect=firebase.AuthError('UNAVAILABLE')
        self.assertEqual(self.sign_in().status_code,503)
        with self.client.session_transaction() as s:
            self.assertNotIn('user_id',s)


class TransportTest(unittest.TestCase):
    def test_transport_never_exposes_credentials(self):
        from flask import Flask
        app=Flask(__name__); app.config['FIREBASE_API_KEY']='secret-test'
        with app.app_context(), patch('utils.firebase_auth.requests.post', side_effect=requests.Timeout('secret URL')):
            with self.assertRaises(firebase.AuthError) as error:
                firebase.call('lookup',{'idToken':'private-token'})
            self.assertEqual(str(error.exception),'UNAVAILABLE')

    def test_verification_flag_is_boolean(self):
        with patch('utils.firebase_auth.call',return_value={'users':[{'localId':'uid','email':'x@example.com','emailVerified':False}]}):
            self.assertIs(firebase.account('token')['emailVerified'],False)

if __name__ == '__main__': unittest.main()
