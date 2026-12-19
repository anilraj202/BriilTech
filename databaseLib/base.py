"""The operations every database must provide. app.py uses only these.

Times are seconds since 1970. Users are returned as plain dicts.
"""


class Database:
    def __init__(self, settings):
        """settings: dict of the values in dbsettings.env."""
        self.settings = settings

    def init(self):
        """Create tables or collections that don't exist yet."""
        raise NotImplementedError

    def get_settings(self):
        """Return the saved app settings as a dict."""
        raise NotImplementedError

    def save_setting(self, key, value):
        raise NotImplementedError

    def set_admin(self, email):
        """Make the user with this email the only admin."""
        raise NotImplementedError

    def sign_in(self, google_id, email, name, is_admin, token_hash, now, expires_at):
        """Create or update the user, drop expired sessions, and start a new session."""
        raise NotImplementedError

    def get_session_user(self, token_hash, now):
        """Return the user as a dict, or None if the session is missing or expired."""
        raise NotImplementedError

    def touch_session(self, token_hash, last_seen, now):
        """Set when the session was last seen. Return False if it is missing or expired."""
        raise NotImplementedError

    def delete_session(self, token_hash):
        raise NotImplementedError

    def get_stats(self, now, online_since, today_start):
        """Return online, signups, signups_today and users (newest 100), without the admin."""
        raise NotImplementedError
