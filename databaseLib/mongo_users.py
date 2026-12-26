"""Users in a MongoDB collection: create, read, update, delete.

    from databaseLib.mongo_users import UserCollection

    users = UserCollection.connect()   # address from MONGO_URL; or connect(url, "dbname"), or UserCollection(collection)
    user = users.create("asha", "asha@example.com", role="student")
    users.record_login(user["uuid"])
    users.update(user["uuid"], role="employee")
    users.delete(user["uuid"])

A user is a plain dict:
    uuid          1, 2, 3 ... counts up by one for each new user (a number, not a random UUID)
    username      3-30 letters, digits, "." "_" "-"; unique (capital letters count)
    email_id      lower-cased; unique
    role          "student", "employee" or "admin" (platform admin)
    signup_date   when the user was created (UTC)
    recent_login  when record_login() was last called (UTC), or None
    name          display name (optional, up to 100 characters)
    google_id     the Google account id, for people who sign in with Google (optional; unique)

Needs pymongo (pip install pymongo).
"""
import re
from datetime import datetime, timezone

from bson.codec_options import CodecOptions
from pymongo import ASCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

ROLES = ("student", "employee", "admin")
USERNAME = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CHANGEABLE = ("username", "email_id", "role", "name", "google_id")


class UserError(ValueError):
    """The user's details are not valid. The message is safe to show to a person."""


class DuplicateUserError(UserError):
    """That username or email is already taken."""


def _now():
    """Now in UTC, to the millisecond (all MongoDB keeps), so a saved date reads back the same."""
    now = datetime.now(timezone.utc)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def _check(field, value):
    """Return the cleaned value of one field, or raise UserError."""
    if not isinstance(value, str):
        raise UserError(f"{field} must be text.")
    value = value.strip()
    if field == "username" and not USERNAME.match(value):
        raise UserError("username must be 3-30 letters, digits, '.', '_' or '-'.")
    if field == "email_id":
        value = value.lower()
        if len(value) > 254 or not EMAIL.match(value):
            raise UserError("email_id is not a valid email address.")
    if field == "role" and value not in ROLES:
        raise UserError(f"role must be one of: {', '.join(ROLES)}.")
    if field == "name" and len(value) > 100:
        raise UserError("name must be at most 100 characters.")
    if field == "google_id" and not 0 < len(value) <= 100:
        raise UserError("google_id must be 1-100 characters.")
    return value


class UserCollection:
    def __init__(self, collection, counters=None):
        """collection: a pymongo Collection for users.
        counters: where the uuid counter is kept (default: a 'counters' collection in the same database)."""
        # tz_aware, so dates come back as UTC dates (MongoDB itself stores UTC).
        self.users = collection.with_options(codec_options=CodecOptions(tz_aware=True))
        self.counters = counters if counters is not None else collection.database["counters"]
        self.users.create_index([("uuid", ASCENDING)], unique=True)
        self.users.create_index([("username", ASCENDING)], unique=True)
        self.users.create_index([("email_id", ASCENDING)], unique=True)
        # unique, but only for users that have one (others have no google_id at all)
        self.users.create_index([("google_id", ASCENDING)], unique=True,
                                partialFilterExpression={"google_id": {"$type": "string"}})

    @classmethod
    def connect(cls, url=None, database=None, collection="users"):
        """Connect to MongoDB and use database.collection.

        url: a MongoDB connection string. If left out, MONGO_URL is used, from the environment
        or from databaseLib/dbsettings.env. database: if left out, the name at the end of the URL
        (mongodb://host:27017/app -> "app"), else "app".
        """
        from .dbadapter import read_settings  # only needed here
        url = url or read_settings().get("MONGO_URL")
        if not url:
            raise UserError("No MongoDB address. Set MONGO_URL in databaseLib/dbsettings.env or in the environment.")
        client = MongoClient(url, serverSelectionTimeoutMS=5000, tz_aware=True)
        name = database or (client.get_default_database("app").name)
        return cls(client[name][collection])

    # ---------- create ----------

    def _next_uuid(self):
        """The next number, 1, 2, 3 ... MongoDB does the +1 in one step, so two writers never get the same one."""
        counter = self.counters.find_one_and_update(
            {"_id": self.users.name}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
        return counter["seq"]

    def create(self, username, email_id, role="student", name="", google_id=None):
        """Add a user and return it. Raises UserError, or DuplicateUserError if already taken."""
        doc = {"username": _check("username", username), "email_id": _check("email_id", email_id),
               "role": _check("role", role), "name": _check("name", name)}
        if google_id is not None:
            doc["google_id"] = _check("google_id", google_id)
        for field in ("username", "email_id", "google_id"):  # a clear message before the database has to refuse
            if field not in doc:
                continue
            if self.users.find_one({field: doc[field]}, {"_id": 1}):
                raise DuplicateUserError(f"That {field} is already taken.")
        doc.update(uuid=self._next_uuid(), signup_date=_now(), recent_login=None)
        try:
            self.users.insert_one(doc)  # the unique indexes still catch two people racing
        except DuplicateKeyError:
            raise DuplicateUserError("That username, email_id or google_id is already taken.") from None
        return self._clean(doc)

    # ---------- read ----------

    @staticmethod
    def _clean(doc):
        """A user as a plain dict, without MongoDB's internal _id."""
        return {k: v for k, v in doc.items() if k != "_id"} if doc else None

    def get(self, uuid):
        """The user with this uuid, or None."""
        return self._clean(self.users.find_one({"uuid": uuid}))

    def get_by_email(self, email_id):
        return self._clean(self.users.find_one({"email_id": str(email_id).strip().lower()}))

    def get_by_google_id(self, google_id):
        return self._clean(self.users.find_one({"google_id": str(google_id)}))

    def get_by_username(self, username):
        return self._clean(self.users.find_one({"username": str(username).strip()}))

    def list(self, role=None, skip=0, limit=50):
        """Users in the order they signed up. Filter by role, and page with skip and limit."""
        query = {"role": _check("role", role)} if role is not None else {}
        cursor = self.users.find(query).sort("uuid", ASCENDING).skip(max(int(skip), 0)).limit(min(max(int(limit), 1), 500))
        return [self._clean(d) for d in cursor]

    def count(self, role=None):
        return self.users.count_documents({"role": _check("role", role)} if role is not None else {})

    # ---------- update ----------

    def update(self, uuid, /, **changes):
        """Change username, email_id and/or role. Returns the updated user, or None if there is no such user."""
        unknown = set(changes) - set(CHANGEABLE)
        if unknown:
            raise UserError(f"These fields cannot be changed: {', '.join(sorted(unknown))}.")
        values = {field: _check(field, value) for field, value in changes.items()}
        if not values:
            return self.get(uuid)
        try:
            doc = self.users.find_one_and_update({"uuid": uuid}, {"$set": values}, return_document=ReturnDocument.AFTER)
        except DuplicateKeyError:
            raise DuplicateUserError("That username, email_id or google_id is already taken.") from None
        return self._clean(doc)

    def record_login(self, uuid):
        """Set recent_login to now. Returns the updated user, or None if there is no such user."""
        return self._clean(self.users.find_one_and_update(
            {"uuid": uuid}, {"$set": {"recent_login": _now()}}, return_document=ReturnDocument.AFTER))

    # ---------- delete ----------

    def delete(self, uuid):
        """Remove the user. Returns True if there was one. Its uuid is never given to anyone else."""
        return self.users.delete_one({"uuid": uuid}).deleted_count == 1
