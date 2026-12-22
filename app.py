"""Google sign-in site with a live admin page. Standard library only.

    python app.py           start the site
    python app.py --setup   save or change the Google details and the admin's email

Everyone uses the same Google login. The admin lands on the dashboard (/admin),
everyone else on the welcome page (/).

The answers are kept in the database, so keep app.db private. The database is
chosen in databaseLib/dbsettings.env. Optional environment variables:
    BASE_URL        address people use         (http://localhost:PORT)
    HOST, PORT      where to listen            (127.0.0.1, 8002)
    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, ADMIN_EMAIL   override the saved answers
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import resume_service
from databaseLib import DBAdapter, DBConfigError

ROOT = Path(__file__).resolve().parent
HOST = os.environ.get("HOST") or "127.0.0.1"
PORT = int(os.environ.get("PORT") or "8002")
BASE_URL = (os.environ.get("BASE_URL") or f"http://localhost:{PORT}").rstrip("/")
CLIENT_ID = CLIENT_SECRET = ADMIN_EMAIL = ""  # filled in by load_settings()

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SESSION_SECONDS = 7 * 24 * 3600
# Pages ping every 20s, but browsers slow background tabs to about one ping a minute.
ONLINE_SECONDS = 90
MAX_BODY = 10_000
MAX_RESUME_BODY = 60_000  # a filled-in resume form, or a details.md file

STATIC = {
    "/static/style.css": ("style.css", "text/css; charset=utf-8"),
    "/static/google.svg": ("google.svg", "image/svg+xml"),
    "/static/home.js": ("home.js", "text/javascript; charset=utf-8"),
    "/static/admin.js": ("admin.js", "text/javascript; charset=utf-8"),
}
MESSAGES = {
    "setup": "Google sign-in isn't set up yet. In a terminal, run: python app.py --setup",
    "cancelled": "Google sign-in was cancelled.",
    "expired": "That sign-in attempt expired. Please try again.",
    "failed": "Google sign-in didn't work. Please try again.",
}


# ---------- database ----------

try:
    database = DBAdapter()  # the database chosen in databaseLib/dbsettings.env
except DBConfigError as e:
    sys.exit(f"Database settings: {e}")


def init_db():
    database.init()
    load_settings()


def load_settings():
    global CLIENT_ID, CLIENT_SECRET, ADMIN_EMAIL
    saved = database.get_settings()
    CLIENT_ID, CLIENT_SECRET, ADMIN_EMAIL = (
        (os.environ.get(key) or saved.get(key, "")).strip()
        for key in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "ADMIN_EMAIL"))
    ADMIN_EMAIL = ADMIN_EMAIL.lower()
    database.set_admin(ADMIN_EMAIL)


def setup():
    """Ask for the settings in the terminal. Enter keeps the current value."""
    print("Google sign-in setup\n"
          "1. Open https://console.cloud.google.com/auth/clients\n"
          "2. Create a client of type 'Web application' with this redirect URI:\n"
          f"   {BASE_URL}/auth/google/callback\n"
          "3. Paste the details here.\n")
    for key, label, current in (("GOOGLE_CLIENT_ID", "Client ID", CLIENT_ID),
                                ("GOOGLE_CLIENT_SECRET", "Client secret", CLIENT_SECRET),
                                ("ADMIN_EMAIL", "Admin's Google email", ADMIN_EMAIL)):
        value = ""
        while not value:
            value = input(f"{label}{' (Enter to keep current)' if current else ''}: ").strip() or current
        database.save_setting(key, value)
    print("\nSaved. Google sign-in is ready; a running site picks this up by itself.")


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(google_id, email, name):
    """Create the account on first sign-in, then start a session. Returns (token, is_admin)."""
    token, now = secrets.token_urlsafe(32), time.time()
    is_admin = bool(ADMIN_EMAIL) and email == ADMIN_EMAIL
    database.sign_in(google_id, email, name, is_admin, hash_token(token), now, now + SESSION_SECONDS)
    return token, is_admin


# ---------- Google ----------

def exchange_code(code, verifier):
    """Swap the one-time code for an ID token, directly with Google over HTTPS."""
    body = urlencode({
        "code": code, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
        "redirect_uri": BASE_URL + "/auth/google/callback",
        "grant_type": "authorization_code", "code_verifier": verifier}).encode()
    with urllib.request.urlopen(TOKEN_URL, body, timeout=10) as res:
        return json.load(res)["id_token"]


def read_id_token(id_token, nonce):
    """Return the claims, or raise ValueError.

    The signature needs no separate check because the token comes straight
    from Google over HTTPS, never through the browser.
    """
    payload = id_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    if claims["iss"] not in ("https://accounts.google.com", "accounts.google.com"):
        raise ValueError("wrong issuer")
    if claims["aud"] != CLIENT_ID:
        raise ValueError("token is for another app")
    if claims["exp"] < time.time():
        raise ValueError("token expired")
    if not hmac.compare_digest(claims["nonce"], nonce):
        raise ValueError("wrong nonce")
    if claims.get("email_verified") is not True:
        raise ValueError("email not verified")
    return claims


# ---------- admin figures (the admin account itself is not counted) ----------

def get_stats():
    now = time.time()
    t = time.localtime(now)
    midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
    return database.get_stats(now, now - ONLINE_SECONDS, midnight)


# ---------- web server ----------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, status, body=b"", ctype="application/json", headers=()):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.common_headers()
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def common_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")

    def send_json(self, data, status=200, headers=()):
        self.send(status, json.dumps(data).encode(), headers=headers)

    def error(self, status, message):
        self.send_json({"error": message}, status)

    def page(self, name, status=200, message=""):
        html = (ROOT / "static" / name).read_text(encoding="utf-8").replace("{{message}}", message)
        self.send(status, html.encode(), "text/html; charset=utf-8")

    def redirect(self, path, headers=()):
        self.send(303, headers=[("Location", path), *headers])

    def set_cookie(self, name, value, max_age, path="/"):
        secure = "; Secure" if BASE_URL.startswith("https://") else ""
        return ("Set-Cookie", f"{name}={value}; Path={path}; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}")

    def get_cookie(self, name):
        try:
            morsel = SimpleCookie(self.headers.get("Cookie", "")).get(name)
        except CookieError:
            return None
        return morsel.value if morsel else None

    def token_hash(self):
        token = self.get_cookie("shared_session")
        return hash_token(token) if token else None

    def current_user(self):
        token_hash = self.token_hash()
        return database.get_session_user(token_hash, time.time()) if token_hash else None

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path.rstrip("/") or "/"
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if path in STATIC:
            name, ctype = STATIC[path]
            return self.send(200, (ROOT / "static" / name).read_bytes(), ctype)
        if path == "/auth/google":
            return self.google_start()
        if path == "/auth/google/callback":
            return self.google_callback(query)

        user = self.current_user()
        home = "/admin" if user and user["is_admin"] else "/"
        if path == "/signup":
            return self.redirect("/login")  # one page does both
        if path == "/login":
            return self.redirect(home) if user else self.page(
                "login.html", message=MESSAGES.get(query.get("error"), ""))
        if path == "/":
            if not user:
                return self.redirect("/login")
            return self.redirect(home) if user["is_admin"] else self.page("home.html")
        if path == "/resume":
            return self.page("home.html") if user else self.redirect("/login")
        if path == "/admin":
            if not user:
                return self.redirect("/login")
            return self.page("admin.html") if user["is_admin"] else self.redirect("/")
        if path == "/api/me":
            if not user:
                return self.error(401, "Please log in.")
            return self.send_json({"name": user["name"], "email": user["email"],
                                   "is_admin": bool(user["is_admin"])})
        if path == "/api/admin/stream":
            if not user or not user["is_admin"]:
                return self.error(403, "Admins only.")
            return self.stream_stats()
        self.error(404, "Not found.")

    def google_start(self):
        load_settings()  # picks up --setup without a restart
        if not CLIENT_ID or not CLIENT_SECRET:
            return self.redirect("/login?error=setup")
        # Google returns people to BASE_URL, so the cookie must be set on that host.
        if self.headers.get("Host", "").lower() != urlsplit(BASE_URL).netloc.lower():
            return self.redirect(BASE_URL + "/auth/google")
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.redirect(AUTH_URL + "?" + urlencode({
            "client_id": CLIENT_ID, "redirect_uri": BASE_URL + "/auth/google/callback",
            "response_type": "code", "scope": "openid email profile", "prompt": "select_account",
            "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256"}),
            [self.set_cookie("shared_oauth", f"{state}.{nonce}.{verifier}", 600, "/auth/google")])

    def google_callback(self, query):
        clear = self.set_cookie("shared_oauth", "", 0, "/auth/google")
        parts = (self.get_cookie("shared_oauth") or "").split(".")
        # The state proves this browser started the sign-in.
        if len(parts) != 3 or not hmac.compare_digest(parts[0].encode(), query.get("state", "").encode()):
            return self.redirect("/login?error=expired", [clear])
        if "code" not in query:
            reason = "cancelled" if query.get("error") == "access_denied" else "failed"
            return self.redirect(f"/login?error={reason}", [clear])
        try:
            claims = read_id_token(exchange_code(query["code"], parts[2]), parts[1])
            email = claims["email"].strip().lower()
            token, is_admin = sign_in(claims["sub"], email, claims.get("name") or email)
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
            detail = ""
            if isinstance(e, urllib.error.HTTPError):
                detail = e.read(500).decode(errors="replace")  # Google says what is misconfigured
            print(f"Google sign-in failed: {e!r} {detail}", file=sys.stderr, flush=True)
            return self.redirect("/login?error=failed", [clear])
        self.redirect("/admin" if is_admin else "/",
                      [clear, self.set_cookie("shared_session", token, SESSION_SECONDS)])

    def stream_stats(self):
        """Server-sent events: check every second, send when something changed."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.common_headers()
        self.end_headers()
        previous, last_write = None, 0
        try:
            while True:
                user = self.current_user()
                if not user or not user["is_admin"]:
                    return
                data = json.dumps(get_stats())
                if data != previous:
                    self.wfile.write(f"data: {data}\n\n".encode())
                    previous, last_write = data, time.time()
                elif time.time() - last_write > 15:
                    self.wfile.write(b": keep-alive\n\n")
                    last_write = time.time()
                time.sleep(1)
        except OSError:
            pass  # the browser went away

    def resume_api(self, path, body):
        if not self.current_user():
            return self.error(401, "Please log in.")
        try:
            if path == "/api/resume/parse":  # a details.md file, turned into form values
                return self.send_json(resume_service.parse_markdown_text(body.decode("utf-8-sig")))
            if path == "/api/resume/pdf":
                details = resume_service.clean_details(json.loads(body))
                pdf = resume_service.generate_resume_pdf(details)
                return self.send(200, pdf, "application/pdf", [
                    ("Content-Disposition", 'attachment; filename="resume.pdf"')])
        except (ValueError, RecursionError) as e:  # bad JSON or text (UnicodeDecodeError is a ValueError)
            message = str(e) if isinstance(e, resume_service.DetailsError) else "That is not a valid resume."
            return self.error(400, message)
        except ImportError:
            return self.error(503, "The PDF maker is not installed. Run: pip install -r cvLib/requirements.txt")
        self.error(404, "Not found.")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        path = urlsplit(self.path).path
        if not 0 <= length <= (MAX_RESUME_BODY if path.startswith("/api/resume/") else MAX_BODY):
            return self.error(413, "Request is too large.")
        body = self.rfile.read(length)

        # Refuse posts that come from other sites.
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            return self.error(403, "Cross-site request refused.")

        if path.startswith("/api/resume/"):
            return self.resume_api(path, body)
        if path == "/api/logout":
            database.delete_session(self.token_hash())
            return self.send_json({"ok": True}, headers=[self.set_cookie("shared_session", "", 0)])
        if path in ("/api/ping", "/api/leave"):
            now = time.time()
            found = database.touch_session(self.token_hash(), now if path == "/api/ping" else 0, now)
            return self.send_json({"ok": True}) if found else self.error(401, "Please log in.")
        self.error(404, "Not found.")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, address reuse would let two copies share the port silently.
    allow_reuse_address = os.name != "nt"


def main():
    init_db()
    if "--setup" in sys.argv[1:]:
        try:
            return setup()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nSetup was not finished. Run python app.py --setup again to continue.")
    try:
        server = Server((HOST, PORT), Handler)
    except OSError as e:
        sys.exit(f"Cannot listen on {HOST}:{PORT}: {e}")
    if not (CLIENT_ID and CLIENT_SECRET and ADMIN_EMAIL):
        print("Google sign-in is not set up yet. Run: python app.py --setup")
    print(f"Site:   {BASE_URL}/\nAdmin:  {BASE_URL}/admin\nCtrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
