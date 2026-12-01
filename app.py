import os
import secrets
import sys
import time
from collections import defaultdict, deque

sys.path.insert(0, "src")

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session

from rackinsight.agent import AgentSession

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]

# ---- Phase 3: Authentication and access control ----

AUTH_MODE = os.getenv("RACKINSIGHT_REQUIRE_AUTH", "0")

if AUTH_MODE not in ("0", "1"):
    raise RuntimeError("Invalid authentication configuration.")

AUTH_REQUIRED = AUTH_MODE == "1"

ACCESS_USERNAME = os.getenv("RACKINSIGHT_ACCESS_USERNAME", "")
ACCESS_PASSWORD = os.getenv("RACKINSIGHT_ACCESS_PASSWORD", "")

if AUTH_REQUIRED and not (ACCESS_USERNAME and ACCESS_PASSWORD):
    raise RuntimeError("Access credentials are not configured.")


@app.before_request
def require_authentication():

    if not AUTH_REQUIRED:
        return None

    key = f"auth:{request.remote_addr}"

    # Check whether the client is temporarily blocked.
    if rate_limited(key, AUTH_LIMIT, record=False):
        return (
            "Too many authentication attempts. Try again later.",
            429,
            {
                "Retry-After": str(AUTH_LIMIT[1]),
                "Cache-Control": "no-store"
            }
        )

    auth = request.authorization

    if auth and auth.type == "basic":

        username_valid = secrets.compare_digest(
            (auth.username or "").encode("utf-8"),
            ACCESS_USERNAME.encode("utf-8")
        )

        password_valid = secrets.compare_digest(
            (auth.password or "").encode("utf-8"),
            ACCESS_PASSWORD.encode("utf-8")
        )

        if username_valid and password_valid:
            return None

        # Record an incorrect credential attempt.
        rate_limited(key, AUTH_LIMIT)

    return (
        "Authentication required.",
        401,
        {
            "WWW-Authenticate": 'Basic realm="RackInsight AI"',
            "Cache-Control": "no-store"
        }
    )

# Session cookie only sent over HTTPS, hidden from JavaScript, not sent to other sites
app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=16 * 1024,  # reject any request body over 16 KB
)

# ---- Limits ----
MAX_MESSAGE_CHARS = 2000      # longest message a technician can send
MAX_TURNS = 40                # messages per conversation before a reset is required
MAX_SESSIONS = 200            # conversations kept in memory at once
CHAT_LIMIT = (20, 60)         # 20 messages per 60 seconds per user
AUTH_LIMIT = (10, 60)
MAX_RATE_LIMIT_KEYS = 4096

SESSIONS = {}                 # session id -> {"agent": AgentSession, "turns": int}
_hits = defaultdict(deque)    # rate-limit key -> timestamps of recent requests


def rate_limited(key, limit, *, record=True):
    """Check and enforce a bounded rate limit."""

    max_hits, window = limit
    now = time.monotonic()

    hits = _hits.get(key)

    if hits is None:

        # Remove expired entries when storage is full.
        if len(_hits) >= MAX_RATE_LIMIT_KEYS:

            longest_window = max(
                CHAT_LIMIT[1],
                AUTH_LIMIT[1],
                window
            )

            for old_key, timestamps in list(_hits.items()):
                if not timestamps or (
                    timestamps[-1] <= now - longest_window
                ):
                    del _hits[old_key]

        # Reject new keys if storage remains full.
        if len(_hits) >= MAX_RATE_LIMIT_KEYS:
            return True

        if not record:
            return False

        hits = _hits[key]

    while hits and hits[0] <= now - window:
        hits.popleft()

    if len(hits) >= max_hits:
        return True

    if record:
        hits.append(now)

    return False


def get_conversation():
    sid = session.get("sid")
    if sid not in SESSIONS:
        if len(SESSIONS) >= MAX_SESSIONS:
            SESSIONS.pop(next(iter(SESSIONS)))  # drop the oldest conversation
        sid = secrets.token_hex(16)
        session["sid"] = sid
        SESSIONS[sid] = {"agent": AgentSession(), "turns": 0}
    return SESSIONS[sid]


@app.after_request
def security_headers(resp):
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000"
    return resp


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Request too large."), 413


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/chat")
def chat():
    if rate_limited(f"chat:{request.remote_addr}", CHAT_LIMIT):
        app.logger.warning("Chat rate limit hit from %s", request.remote_addr)
        return jsonify(error="You're sending messages too fast. Wait a moment."), 429

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify(error="Message is empty."), 400
    if len(message) > MAX_MESSAGE_CHARS:
        return jsonify(error=f"Message is too long (max {MAX_MESSAGE_CHARS} characters)."), 400

    convo = get_conversation()
    if convo["turns"] >= MAX_TURNS:
        return jsonify(error="This conversation is too long. Click New conversation to start over."), 400
    convo["turns"] += 1

    try:
        reply = convo["agent"].reply(message)
    except Exception:
        app.logger.exception("Agent error")
        return jsonify(error="The agent ran into a problem. Please try again."), 500
    return jsonify(reply=reply)


@app.post("/api/reset")
def reset():
    SESSIONS.pop(session.pop("sid", None), None)
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5001,
        debug=False,
        ssl_context=("certs/cert.pem", "certs/key.pem"),
    )
