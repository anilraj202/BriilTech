"""python -m unittest   (temporary database, free port, and a stand-in for Google)"""
import base64
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(DB_TYPE="sqlite", DB_PATH=os.path.join(_tmp.name, "test.db"), ADMIN_EMAIL="Boss@example.com",
                  GOOGLE_CLIENT_ID="test-client", GOOGLE_CLIENT_SECRET="test-secret")
import app  # noqa: E402
from databaseLib import DBAdapter, DBConfigError  # noqa: E402
from databaseLib.base import Database  # noqa: E402
from databaseLib.sqlite import APP_FOLDER, SQLiteDatabase  # noqa: E402


class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db()
        cls.server = app.Server(("127.0.0.1", 0), app.Handler)
        app.BASE_URL = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        with app.database.connect() as con:
            con.execute("DELETE FROM users")

    def call(self, method, path, cookie="", **headers):
        con = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(con.close)
        con.request(method, path, headers={"Cookie": cookie, **headers})
        res = con.getresponse()
        self.addCleanup(res.close)
        cookies = dict(c.split(";")[0].split("=", 1) for c in res.headers.get_all("Set-Cookie", []))
        return res, cookies

    def google(self, email="a@example.com", sub=None, state=None, **changes):
        """Go through the whole sign-in. Returns (where it ended, session cookie)."""
        res, cookies = self.call("GET", "/auth/google")
        sent = {k: v[0] for k, v in parse_qs(urlsplit(res.getheader("Location")).query).items()}
        claims = {"iss": "https://accounts.google.com", "aud": "test-client", "exp": time.time() + 60,
                  "nonce": sent["nonce"], "sub": sub or email, "email": email, "email_verified": True,
                  "name": "A", **changes}
        token = "h." + base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode() + ".s"
        with mock.patch.object(app, "exchange_code", return_value=token), mock.patch("sys.stderr"):
            res, cookies = self.call("GET", f"/auth/google/callback?code=c&state={state or sent['state']}",
                                     "shared_oauth=" + cookies["shared_oauth"])
        session = cookies.get("shared_session")
        return res.getheader("Location"), f"shared_session={session}" if session else None

    def test_signup_login_logout(self):
        where, cookie = self.google()
        self.assertEqual(where, "/")
        self.assertEqual(self.call("GET", "/", cookie)[0].status, 200)
        self.google("new@example.com", sub="a@example.com")  # same person, changed email
        stats = app.get_stats()
        self.assertEqual((stats["signups"], stats["online"]), (1, 1))
        self.assertEqual(stats["users"][0]["email"], "new@example.com")
        self.call("POST", "/api/logout", cookie)
        self.assertEqual(self.call("GET", "/api/me", cookie)[0].status, 401)

    def test_bad_tokens_are_refused(self):
        for bad in ({"iss": "https://evil.example"}, {"aud": "other"}, {"exp": 1}, {"nonce": "x"},
                    {"email_verified": False}):
            with self.subTest(bad):
                self.assertEqual(self.google(**bad), ("/login?error=failed", None))
        self.assertEqual(self.google(state="forged"), ("/login?error=expired", None))
        self.assertEqual(self.call("GET", "/auth/google/callback?code=c&state=")[0].getheader("Location"),
                         "/login?error=expired")
        self.assertEqual(app.get_stats()["signups"], 0)

    def test_wrong_host_and_missing_setup(self):
        res, _ = self.call("GET", "/auth/google", Host="other:1")
        self.assertEqual(res.getheader("Location"), app.BASE_URL + "/auth/google")
        with mock.patch.dict(os.environ, GOOGLE_CLIENT_ID=""):
            self.assertEqual(self.call("GET", "/auth/google")[0].getheader("Location"), "/login?error=setup")
        self.assertIn(b"set up yet", self.call("GET", "/login?error=setup")[0].read())
        self.assertNotIn(b"{{", self.call("GET", "/login?error=<b>")[0].read())

    def test_admin_access(self):
        self.assertEqual(self.call("GET", "/admin")[0].getheader("Location"), "/login")
        _, cookie = self.google()
        self.assertEqual(self.call("GET", "/admin", cookie)[0].getheader("Location"), "/")
        self.assertIn(b"Welcome", self.call("GET", "/", cookie)[0].read())
        self.assertEqual(self.call("GET", "/api/admin/stream", cookie)[0].status, 403)
        self.assertEqual(self.call("GET", "/api/admin/stream")[0].status, 403)
        where, admin = self.google("boss@example.com")
        self.assertEqual(where, "/admin")
        self.assertEqual(self.call("GET", "/admin", admin)[0].status, 200)
        for path in ("/", "/login"):
            self.assertEqual(self.call("GET", path, admin)[0].getheader("Location"), "/admin")
        self.assertEqual(self.call("GET", "/signup")[0].getheader("Location"), "/login")

    def test_live_counts(self):
        _, admin = self.google("boss@example.com")
        stream, _ = self.call("GET", "/api/admin/stream", admin)

        def event():
            while True:
                line = stream.readline()
                self.assertTrue(line, "stream closed")
                if line.startswith(b"data: "):
                    s = json.loads(line[6:])
                    return s["online"], s["signups"], s["signups_today"]

        self.assertEqual(event(), (0, 0, 0))
        _, cookie = self.google()
        self.assertEqual(event(), (1, 1, 1))
        self.call("POST", "/api/leave", cookie)
        self.assertEqual(event(), (0, 1, 1))
        self.call("POST", "/api/ping", cookie)
        self.assertEqual(event(), (1, 1, 1))
        self.call("POST", "/api/logout", cookie)
        self.assertEqual(event(), (0, 1, 1))
        self.call("POST", "/api/logout", admin)
        self.assertEqual(stream.read().strip(), b"")  # logging out ends the stream

    def test_cross_site_post_refused(self):
        self.assertEqual(self.call("POST", "/api/logout", Origin="http://evil.example")[0].status, 403)

    def test_adapter_routes_by_setting(self):
        chosen = DBAdapter({"DB_TYPE": "SQLite"}).backend
        self.assertIsInstance(chosen, SQLiteDatabase)
        self.assertEqual(chosen.path, APP_FOLDER / "app.db")
        for name, expected in (("mongo", "MongoDB is not implemented"), ("postgres", "PostgreSQL is not implemented"),
                               ("oracle", "Unknown DB_TYPE")):
            with self.subTest(name), self.assertRaisesRegex(DBConfigError, expected):
                DBAdapter({"DB_TYPE": name})

    def test_sqlite_has_every_operation(self):
        for name in vars(Database):
            if not name.startswith("__"):
                self.assertIn(name, vars(SQLiteDatabase))


if __name__ == "__main__":
    unittest.main()
