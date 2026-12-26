"""python -m unittest test_mongo_db   (MongoDatabase on mongomock, an in-memory stand-in for MongoDB)"""
import time
import unittest

try:
    import mongomock
    from databaseLib import DBAdapter, DBConfigError
    from databaseLib.base import Database
    from databaseLib.mongo import MongoDatabase
except ImportError:  # pymongo or mongomock is not installed
    mongomock = None


@unittest.skipIf(mongomock is None, "needs: pip install pymongo mongomock")
class MongoDatabaseTest(unittest.TestCase):
    def setUp(self):
        self.db = MongoDatabase({}, client=mongomock.MongoClient())
        self.db.init()
        self.now = time.time()

    def sign_in(self, google_id="g1", email="asha@example.com", name="Asha", admin=False, token="t1"):
        self.db.sign_in(google_id, email, name, admin, token, self.now, self.now + 3600)

    def test_first_sign_in_adds_the_user(self):
        self.assertEqual(self.db.users.count(), 0)
        self.sign_in()
        user = self.db.get_session_user("t1", self.now)
        self.assertEqual((user["name"], user["email"], user["is_admin"], user["uuid"]), ("Asha", "asha@example.com", False, 1))
        self.assertEqual((user["username"], user["role"]), ("asha", "student"))
        self.assertAlmostEqual(user["last_login"], self.now, delta=5)
        self.assertEqual(self.db.users.count(), 1)

    def test_second_sign_in_updates_not_duplicates(self):
        self.sign_in()
        self.sign_in(email="New@Example.com", name="Asha R", token="t2")  # same Google id, changed email
        self.assertEqual(self.db.users.count(), 1)
        user = self.db.get_session_user("t2", self.now)
        self.assertEqual((user["email"], user["name"], user["uuid"]), ("new@example.com", "Asha R", 1))
        self.assertIsNotNone(self.db.get_session_user("t1", self.now))  # both logins stay valid

    def test_usernames_do_not_clash(self):
        self.sign_in("g1", "asha@one.com", token="a")
        self.sign_in("g2", "asha@two.com", token="b")
        self.sign_in("g3", "x@three.com", token="c")
        self.assertEqual([u["username"] for u in self.db.users.list()], ["asha", "asha2", "xuser"])

    def test_existing_record_is_linked_by_email(self):
        self.db.users.create("old", "asha@example.com", "employee")
        self.sign_in()
        self.assertEqual(self.db.users.count(), 1)
        user = self.db.get_session_user("t1", self.now)
        self.assertEqual((user["role"], user["google_id"]), ("employee", "g1"))  # role is kept

    def test_admin_follows_the_setting(self):
        self.sign_in("g1", "boss@example.com", "Boss", True, "boss")
        self.assertTrue(self.db.get_session_user("boss", self.now)["is_admin"])
        self.sign_in("g1", "boss@example.com", "Boss", False, "boss2")  # no longer the admin
        self.assertFalse(self.db.get_session_user("boss2", self.now)["is_admin"])
        self.sign_in("g2", "other@example.com", "Other", False, "o")
        self.db.set_admin("Other@example.com")
        self.assertTrue(self.db.get_session_user("o", self.now)["is_admin"])
        self.assertEqual([u["role"] for u in self.db.users.list()], ["student", "admin"])

    def test_sessions(self):
        self.sign_in()
        self.assertIsNone(self.db.get_session_user("nope", self.now))
        self.assertIsNone(self.db.get_session_user("t1", self.now + 7200))  # expired
        self.assertTrue(self.db.touch_session("t1", self.now + 5, self.now))
        self.assertFalse(self.db.touch_session("t1", self.now, self.now + 7200))
        self.assertFalse(self.db.touch_session("nope", self.now, self.now))
        self.db.delete_session("t1")
        self.assertIsNone(self.db.get_session_user("t1", self.now))
        self.sign_in(token="old")
        self.db.sessions.update_one({"_id": "old"}, {"$set": {"expires_at": self.now - 1}})
        self.sign_in(token="new")  # signing in clears expired sessions
        self.assertEqual(sorted(s["_id"] for s in self.db.sessions.find()), ["new"])

    def test_stats(self):
        self.sign_in("g1", "a@example.com", "A", token="a")
        self.sign_in("g2", "b@example.com", "B", token="b")
        self.sign_in("g3", "boss@example.com", "Boss", True, "boss")
        self.db.touch_session("a", self.now, self.now)
        self.db.touch_session("b", self.now - 500, self.now)  # not seen lately
        self.db.touch_session("boss", self.now, self.now)  # admins are not counted
        stats = self.db.get_stats(self.now, self.now - 90, self.now - 3600)
        self.assertEqual((stats["online"], stats["signups"], stats["signups_today"]), (1, 2, 2))
        self.assertEqual([(u["email"], u["online"]) for u in stats["users"]], [("a@example.com", 1), ("b@example.com", 0)])
        self.assertEqual(set(stats["users"][0]), {"name", "email", "created_at", "last_login", "online"})
        self.assertEqual(self.db.get_stats(self.now, self.now - 90, self.now + 3600)["signups_today"], 0)
        self.db.delete_session("a")
        self.assertEqual(self.db.get_stats(self.now, self.now - 90, 0)["online"], 0)

    def test_settings(self):
        self.assertEqual(self.db.get_settings(), {})
        self.db.save_setting("A", "1")
        self.db.save_setting("A", "2")
        self.assertEqual(self.db.get_settings(), {"A": "2"})

    def test_has_every_operation_and_adapter_routes_to_it(self):
        for name in vars(Database):
            if not name.startswith("__"):
                self.assertIn(name, vars(MongoDatabase))
        with self.assertRaisesRegex(DBConfigError, "MONGO_URL"):
            DBAdapter({"DB_TYPE": "mongo"})


if __name__ == "__main__":
    unittest.main()
