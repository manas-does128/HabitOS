import os
import unittest
from unittest.mock import patch
from bson import ObjectId
import mongomock
from flask import Flask
from routes.bundle_routes import bundle_bp
from utils.db import mongo
from utils.plans import is_paid
from utils import bundle_payments as payments

class BundleAccessTest(unittest.TestCase):
    def setUp(self):
        self.db=mongomock.MongoClient().habitos
        self.app=Flask(__name__)
        self.app.secret_key='test-secret'
        self.app.config.update(BUNDLE_MODE='live',BUNDLE_ORIGIN='https://example.test',TESTING=True)
        self.app.template_folder=str(__import__('pathlib').Path(__file__).parents[1] / 'templates')
        for endpoint in ('dashboard.index', 'analytics.index', 'habits.index', 'profile.index', 'tasks.index', 'auth.login', 'auth.register', 'auth.logout'):
            self.app.add_url_rule('/test/' + endpoint.replace('.', '/'), endpoint=endpoint, view_func=lambda: '')
        self.app.register_blueprint(bundle_bp)
        self.p=patch.object(mongo,'db',self.db); self.p.start()
        self.client=self.app.test_client()
        self.uid=str(ObjectId())
        self.db.bundle_orders.insert_one({'_id':'live:'+self.uid,'status':'pending','provider':'paypal'})
        with self.client.session_transaction() as s: s['user_id']=self.uid; s['username']='tester'
        self.env=patch.dict(os.environ,{'BUNDLE_PROMO_CODE':'VIP-FREE','BUNDLE_KIT_B64':'JVBERi0xLjQK'},clear=False); self.env.start()

    def tearDown(self): self.env.stop(); self.p.stop()

    def token(self):
        self.client.get('/bundle')
        with self.client.session_transaction() as s: return s['checkout_token']

    def test_promo_unlocks_access_without_payment_and_is_idempotent(self):
        token=self.token()
        first=self.client.post('/bundle/redeem',data={'csrf':token,'promo_code':'vip-free'})
        self.assertEqual(first.status_code,303)
        self.assertEqual(self.db.bundle_orders.count_documents({'_id':'live:'+self.uid}),1)
        with self.app.test_request_context('/'):
            from flask import session
            session['user_id'] = self.uid
            self.assertTrue(is_paid())
        self.assertEqual(self.client.get('/bundle/kit').status_code,200)
        self.assertEqual(self.client.post('/bundle/redeem',data={'csrf':token,'promo_code':'bad'}).status_code,303)

    def test_no_promo_code_means_no_free_claim(self):
        with patch.dict(os.environ,{'BUNDLE_PROMO_CODE':''}):
            self.assertEqual(self.client.post('/bundle/redeem',data={'csrf':self.token(),'promo_code':'VIP-FREE'}).status_code,303)
        self.assertEqual(self.db.bundle_orders.find_one() ['status'],'pending')

    def test_paypal_order_uses_current_checkout_context_shape(self):
        response=type('Response',(),{'json':lambda self:{'id':'order-1','links':[{'rel':'payer-action','href':'https://paypal.test/approve'}]},'raise_for_status':lambda self:None})()
        with patch.object(payments,'paypal_api',return_value=response) as api:
            opened=payments.create_checkout({'reference':'ref-1','provider':'paypal','mode':'live','usd':'1.61'},'https://habitos.test/bundle/return','https://habitos.test/bundle')
        sent=api.call_args.kwargs['json']
        self.assertIn('payment_source',sent)
        self.assertNotIn('application_context',sent)
        self.assertEqual(opened['checkout_url'],'https://paypal.test/approve')

if __name__=='__main__': unittest.main()
