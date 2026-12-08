import os
from unittest.mock import patch
from bson import ObjectId
from tests.test_bundle_access import BundleAccessTest

class RegionalCheckoutTest(BundleAccessTest):
    def test_region_controls_prices(self):
        initial=self.client.get('/bundle').get_data(as_text=True)
        self.assertNotIn('US$1.61',initial)
        self.assertNotIn('₹150',initial)
        india=self.client.get('/bundle?region=india').get_data(as_text=True)
        self.assertIn('₹150',india)
        self.assertNotIn('US$1.61',india)
        international=self.client.get('/bundle?region=international').get_data(as_text=True)
        self.assertIn('US$1.61',international)
        self.assertNotIn('₹150',international)

    def test_upi_requires_review_and_reviewer_authorization(self):
        token=self.token()
        with patch.dict(os.environ,{'UPI_REVIEWER_EMAILS':'owner@example.test'}):
            response=self.client.post('/bundle/upi/claim',data={'csrf':token,'region':'india','reference':'123456789012'})
            self.assertEqual(response.status_code,303)
            self.assertEqual(self.db.bundle_orders.find_one()['status'],'pending')
            self.assertEqual(self.client.post('/bundle/upi/approve',data={'csrf':token,'claim_id':'live:'+self.uid,'confirmed':'yes'}).status_code,403)
            self.db.users.insert_one({'_id':ObjectId(self.uid),'email':'owner@example.test','email_verified':True})
            self.assertEqual(self.client.post('/bundle/upi/approve',data={'csrf':token,'claim_id':'live:'+self.uid,'confirmed':'yes'}).status_code,303)
            self.assertEqual(self.db.bundle_orders.find_one()['status'],'paid')
            other=str(ObjectId())
            self.db.upi_claims.insert_one({'_id':'live:'+other,'user_id':other,'reference':'123456789012','status':'pending'})
            self.client.post('/bundle/upi/approve',data={'csrf':token,'claim_id':'live:'+other,'confirmed':'yes'})
            self.assertIsNone(self.db.bundle_orders.find_one({'_id':'live:'+other}))

    def test_region_required_for_paypal(self):
        self.assertEqual(self.client.post('/bundle/start/paypal',data={'csrf':self.token()}).status_code,400)
        self.assertEqual(self.client.post('/bundle/start/paypal',data={'csrf':self.token(),'region':'india'}).status_code,400)
