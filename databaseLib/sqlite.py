"""SQLite database (a single file, nothing to install)."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .base import Database

APP_FOLDER = Path(__file__).resolve().parent.parent


class SQLiteDatabase(Database):
    def __init__(self, settings):
        super().__init__(settings)
        self.path = APP_FOLDER / settings["DB_PATH"]  # an absolute DB_PATH is used as it is

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            with con:  # commit on success, roll back on error
                yield con
        finally:
            con.close()

    def init(self):
        with self.connect() as con:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    google_id TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    last_login REAL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at REAL NOT NULL,
                    last_seen REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)

    def get_settings(self):
        with self.connect() as con:
            return dict(con.execute("SELECT key, value FROM settings").fetchall())

    def save_setting(self, key, value):
        with self.connect() as con:
            con.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))

    def set_admin(self, email):
        with self.connect() as con:
            con.execute("UPDATE users SET is_admin = (email = ?)", (email,))

    def sign_in(self, google_id, email, name, is_admin, token_hash, now, expires_at):
        with self.connect() as con:
            user_id = con.execute(
                """INSERT INTO users (google_id, name, email, is_admin, created_at, last_login)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (google_id) DO UPDATE SET name = excluded.name, email = excluded.email,
                       is_admin = excluded.is_admin, last_login = excluded.last_login
                   RETURNING id""",
                (google_id, name, email, is_admin, now, now)).fetchone()[0]
            con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            con.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (token_hash, user_id, expires_at, now))

    def get_session_user(self, token_hash, now):
        with self.connect() as con:
            row = con.execute(
                """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
                   WHERE s.token_hash = ? AND s.expires_at > ?""",
                (token_hash, now)).fetchone()
        return dict(row) if row else None

    def touch_session(self, token_hash, last_seen, now):
        with self.connect() as con:
            return con.execute(
                "UPDATE sessions SET last_seen = ? WHERE token_hash = ? AND expires_at > ?",
                (last_seen, token_hash, now)).rowcount > 0

    def delete_session(self, token_hash):
        with self.connect() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def get_stats(self, now, online_since, today_start):
        with self.connect() as con:
            totals = con.execute(
                "SELECT COUNT(*) AS total, COALESCE(SUM(created_at >= ?), 0) AS today FROM users WHERE is_admin = 0",
                (today_start,)).fetchone()
            online = con.execute(
                """SELECT COUNT(DISTINCT s.user_id) FROM sessions s JOIN users u ON u.id = s.user_id
                   WHERE u.is_admin = 0 AND s.expires_at > ? AND s.last_seen > ?""",
                (now, online_since)).fetchone()[0]
            users = con.execute(
                """SELECT u.name, u.email, u.created_at, u.last_login,
                          EXISTS (SELECT 1 FROM sessions s WHERE s.user_id = u.id
                                  AND s.expires_at > ? AND s.last_seen > ?) AS online
                   FROM users u WHERE u.is_admin = 0
                   ORDER BY online DESC, u.created_at DESC LIMIT 100""",
                (now, online_since)).fetchall()
        return {"online": online, "signups": totals["total"], "signups_today": totals["today"],
                "users": [dict(u) for u in users]}
