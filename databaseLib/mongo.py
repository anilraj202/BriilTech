"""MongoDB database: every operation in base.py, on collections in one MongoDB database.

Choose it with DB_TYPE=mongo and MONGO_URL=... in dbsettings.env (needs: pip install pymongo).

    users      one document per person (see mongo_users.py). Google sign-in adds one the first time.
    sessions   one document per login: _id is the token hash
    settings   one document per saved setting
    counters   the numbers behind each user's uuid
"""
import re
from datetime import datetime, timezone

from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

from .base import Database
from .dbadapter import DBConfigError
from .mongo_users import DuplicateUserError, UserCollection, UserError

BAD_USERNAME_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def _epoch(moment):
    return moment.timestamp() if moment else None


def _username_from(email):
    """asha.rao@example.com -> asha.rao (the first part of the email, made safe)."""
    base = BAD_USERNAME_CHARS.sub("", email.split("@")[0])[:24]
    return base if len(base) >= 3 else (base + "user")[:24]


class MongoDatabase(Database):
    def __init__(self, settings, client=None):
        """client: an existing MongoClient (used by the tests); otherwise MONGO_URL is used."""
        super().__init__(settings)
        if client is None:
            url = settings.get("MONGO_URL")
            if not url:
                raise DBConfigError("DB_TYPE=mongo needs MONGO_URL in databaseLib/dbsettings.env "
                                    "(for example mongodb://localhost:27017/app).")
            client = MongoClient(url, serverSelectionTimeoutMS=5000, tz_aware=True)
            try:
                client.admin.command("ping")
            except PyMongoError as e:
                raise DBConfigError(f"Could not connect to MongoDB: {e}") from None
        database = client.get_default_database("app")
        self.users = UserCollection(database["users"], database["counters"])
        self.sessions = database["sessions"]
        self.settings_collection = database["settings"]

    def init(self):
        self.sessions.create_index([("user_uuid", ASCENDING)])
        self.sessions.create_index([("expires_at", ASCENDING)])

    # ---------- settings ----------

    def get_settings(self):
        return {d["_id"]: d["value"] for d in self.settings_collection.find()}

    def save_setting(self, key, value):
        self.settings_collection.replace_one({"_id": key}, {"_id": key, "value": value}, upsert=True)

    # ---------- people ----------

    @staticmethod
    def _as_app_user(user):
        """The dict app.py expects (it uses name, email and is_admin; the rest is extra)."""
        return {**user, "name": user.get("name") or user["username"], "email": user["email_id"],
                "is_admin": user["role"] == "admin", "created_at": _epoch(user["signup_date"]),
                "last_login": _epoch(user["recent_login"])}

    def set_admin(self, email):
        email = (email or "").strip().lower()
        raw = self.users.users
        raw.update_many({"role": "admin", "email_id": {"$ne": email}}, {"$set": {"role": "student"}})
        if email:
            raw.update_many({"email_id": email}, {"$set": {"role": "admin"}})

    def _new_username(self, email):
        base = _username_from(email)
        for n in range(1, 1000):
            candidate = base if n == 1 else f"{base[:27]}{n}"
            if not self.users.get_by_username(candidate):
                return candidate
        raise UserError("Could not find a free username.")

    def sign_in(self, google_id, email, name, is_admin, token_hash, now, expires_at):
        """Add the person on their first Google sign-in (or update them), then start a session."""
        email = email.strip().lower()
        name = (name or email).strip()[:100]
        for attempt in (1, 2):
            user = self.users.get_by_google_id(google_id) or self.users.get_by_email(email)
            try:
                if user is None:  # first time: no record yet, so add one
                    user = self.users.create(self._new_username(email), email, "admin" if is_admin else "student",
                                             name=name, google_id=google_id)
                else:
                    changes = {"name": name, "google_id": google_id}
                    if user["email_id"] != email:
                        changes["email_id"] = email
                    if is_admin:
                        changes["role"] = "admin"
                    elif user["role"] == "admin":
                        changes["role"] = "student"  # no longer the admin
                    try:
                        user = self.users.update(user["uuid"], **changes)
                    except DuplicateUserError:  # that email now belongs to another record: keep the old one
                        changes.pop("email_id", None)
                        user = self.users.update(user["uuid"], **changes)
                break
            except DuplicateUserError:
                if attempt == 2:  # two sign-ins at the same moment: the second one finds the record on retry
                    raise
        self.users.record_login(user["uuid"])
        self.sessions.delete_many({"expires_at": {"$lt": now}})
        self.sessions.insert_one({"_id": token_hash, "user_uuid": user["uuid"], "expires_at": expires_at,
                                  "last_seen": now})

    # ---------- sessions ----------

    def get_session_user(self, token_hash, now):
        session = self.sessions.find_one({"_id": token_hash, "expires_at": {"$gt": now}})
        user = self.users.get(session["user_uuid"]) if session else None
        return self._as_app_user(user) if user else None

    def touch_session(self, token_hash, last_seen, now):
        return self.sessions.update_one({"_id": token_hash, "expires_at": {"$gt": now}},
                                        {"$set": {"last_seen": last_seen}}).matched_count > 0

    def delete_session(self, token_hash):
        self.sessions.delete_one({"_id": token_hash})

    # ---------- admin numbers ----------

    def get_stats(self, now, online_since, today_start):
        people = {"role": {"$ne": "admin"}}
        online_ids = set(self.sessions.distinct(
            "user_uuid", {"expires_at": {"$gt": now}, "last_seen": {"$gt": online_since}}))
        online = list(self.users.users.find({**people, "uuid": {"$in": list(online_ids)}}, {"_id": 0})
                      .sort("signup_date", -1).limit(100))
        others = list(self.users.users.find({**people, "uuid": {"$nin": list(online_ids)}}, {"_id": 0})
                      .sort("signup_date", -1).limit(max(100 - len(online), 0)))
        since = datetime.fromtimestamp(today_start, timezone.utc)
        return {
            "online": self.users.users.count_documents({**people, "uuid": {"$in": list(online_ids)}}),
            "signups": self.users.users.count_documents(people),
            "signups_today": self.users.users.count_documents({**people, "signup_date": {"$gte": since}}),
            "users": [{"name": u.get("name") or u["username"], "email": u["email_id"],
                       "created_at": _epoch(u["signup_date"]), "last_login": _epoch(u["recent_login"]),
                       "online": int(u["uuid"] in online_ids)} for u in online + others],
        }
