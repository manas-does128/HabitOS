from unittest import TestCase
from unittest.mock import patch
from app import create_app

class Forwarding(TestCase):
    def setUp(self):
        with patch.dict("os.environ", {"RENDER_EXTERNAL_HOSTNAME":"habitos-1.onrender.com"}), patch("app.init_db",side_effect=AssertionError):
            self.c = create_app().test_client()

    def test_bookmarks(self):
        for path, name in [("/", "today"),("/tasks?token=private","tasks"),("/habits","habits"),("/login","today"),("/verify-email/example","today"),("/analytics","analytics")]:
            response = self.c.get(path)
            self.assertEqual(response.status_code,302)
            self.assertEqual(response.location,"https://habitosdaily.web.app/#"+name)
            self.assertEqual(response.headers["Referrer-Policy"],"no-referrer")
    def test_no_credential_replay(self):
        for path in ("/push/dispatch","/login","/habits/add","/bundle/upi/claim"):
            r = self.c.post(path, data={"password":"never-forward"})
            self.assertEqual(r.status_code,410)
            self.assertNotIn(b"never-forward",r.data)
        self.assertEqual(self.c.get("/sw.js").mimetype,"application/javascript")
