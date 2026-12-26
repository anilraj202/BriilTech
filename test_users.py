"""python -m unittest test_users   (uses mongomock, an in-memory stand-in for MongoDB)"""
import unittest
from datetime import datetime, timezone

try:
    import mongomock
    from databaseLib.mongo_users import ROLES, DuplicateUserError, UserCollection, UserError
except ImportError:  # pymongo or mongomock is not installed
    mongomock = None


@unittest.skipIf(mongomock is None, "needs: pip install pymongo mongomock")
class UserCollectionTest(unittest.TestCase):
    def setUp(self):
        self.users = UserCollection(mongomock.MongoClient()["app"]["users"])

    def test_create_and_read(self):
        a = self.users.create(" asha ", "Asha@Example.COM", "employee")
        b = self.users.create("ravi", "ravi@example.com")
        self.assertEqual((a["uuid"], b["uuid"]), (1, 2))
        self.assertEqual((a["username"], a["email_id"], a["role"], b["role"]),
                         ("asha", "asha@example.com", "employee", "student"))
        self.assertNotIn("_id", a)
        self.assertIsNone(a["recent_login"])
        self.assertLess(abs((datetime.now(timezone.utc) - a["signup_date"]).total_seconds()), 5)
        self.assertEqual(self.users.get(1), a)
        self.assertEqual(self.users.get_by_email(" ASHA@example.com ")["uuid"], 1)
        self.assertEqual(self.users.get_by_username("ravi")["uuid"], 2)
        self.assertIsNone(self.users.get(99))

    def test_uuid_is_never_reused(self):
        self.users.create("one", "1@example.com")
        two = self.users.create("two", "2@example.com")
        self.assertTrue(self.users.delete(two["uuid"]))
        self.assertEqual(self.users.create("three", "3@example.com")["uuid"], 3)
        self.assertFalse(self.users.delete(two["uuid"]))

    def test_checks_and_duplicates(self):
        for args in (("ab", "a@example.com"), ("bad name", "a@example.com"), ("okname", "nope"),
                     ("okname", "a@example.com", "boss"), (5, "a@example.com"), ("okname", None)):
            with self.subTest(args), self.assertRaises(UserError):
                self.users.create(*args)
        self.users.create("asha", "asha@example.com")
        with self.assertRaisesRegex(DuplicateUserError, "username"):
            self.users.create("asha", "other@example.com")
        with self.assertRaisesRegex(DuplicateUserError, "email_id"):
            self.users.create("other", "ASHA@example.com")
        self.assertEqual(self.users.count(), 1)

    def test_list_and_count(self):
        for i, role in enumerate(("student", "employee", "student", "admin"), 1):
            self.users.create(f"user{i}", f"u{i}@example.com", role)
        self.assertEqual([u["uuid"] for u in self.users.list()], [1, 2, 3, 4])
        self.assertEqual([u["uuid"] for u in self.users.list("student")], [1, 3])
        self.assertEqual([u["uuid"] for u in self.users.list(skip=1, limit=2)], [2, 3])
        self.assertEqual((self.users.count(), self.users.count("admin")), (4, 1))
        with self.assertRaises(UserError):
            self.users.list("boss")

    def test_update_and_login(self):
        self.users.create("asha", "asha@example.com")
        self.users.create("ravi", "ravi@example.com")
        updated = self.users.update(1, username="asha2", role="admin")
        self.assertEqual((updated["username"], updated["role"], updated["email_id"]), ("asha2", "admin", "asha@example.com"))
        self.assertEqual(self.users.update(1), self.users.get(1))  # nothing to change
        self.assertIsNone(self.users.update(99, role="admin"))
        with self.assertRaises(DuplicateUserError):
            self.users.update(1, username="ravi")
        for bad in ({"uuid": 5}, {"signup_date": None}, {"role": "boss"}, {"email_id": "x"}):
            with self.subTest(bad), self.assertRaises(UserError):
                self.users.update(1, **bad)
        before = self.users.get(1)["recent_login"]
        logged = self.users.record_login(1)
        self.assertIsNone(before)
        self.assertLess(abs((datetime.now(timezone.utc) - logged["recent_login"]).total_seconds()), 5)
        self.assertIsNone(self.users.record_login(99))

    def test_roles(self):
        self.assertEqual(ROLES, ("student", "employee", "admin"))


if __name__ == "__main__":
    unittest.main()
