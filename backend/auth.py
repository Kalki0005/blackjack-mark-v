"""
Sessions, one-time login codes and rate limits.

A session is a signed token holding the user id. It is checked on every REST
call and once when the socket connects; the server never trusts a username
sent by a client.
"""

import secrets
import threading
import time

from itsdangerous import BadSignature, URLSafeTimedSerializer

SESSION_MAX_AGE = 30 * 24 * 3600
PLACEHOLDER_KEYS = {"", "replace_me", "dev_secret_change_me"}


def signing_key(configured):
    """The configured key, or a random one if it is missing or a placeholder.
    With a random key everyone has to sign in again after a restart."""
    if (configured or "") in PLACEHOLDER_KEYS:
        print("SECRET_KEY is not set in backend/.env: using a temporary one, "
              "so sign-ins will not survive a restart.")
        return secrets.token_hex(32)
    return configured


class Sessions:
    def __init__(self, key):
        self._signer = URLSafeTimedSerializer(key, salt="blackjack-session")

    def issue(self, user_id):
        return self._signer.dumps(user_id)

    def user_id(self, token):
        """The user id in a valid token, else None."""
        if not isinstance(token, str) or not token:
            return None
        try:
            uid = self._signer.loads(token, max_age=SESSION_MAX_AGE)
        except BadSignature:                      # also covers expired
            return None
        return uid if isinstance(uid, int) else None


class OneTimeCodes:
    """Hands a login from an OAuth redirect to the page without putting the
    session token in a URL. Each code works once, for a minute."""

    TTL = 60

    def __init__(self):
        self._codes = {}
        self._lock = threading.Lock()

    def create(self, user_id):
        code = secrets.token_urlsafe(24)
        now = time.monotonic()
        with self._lock:
            self._codes = {c: v for c, v in self._codes.items() if v[1] > now}
            self._codes[code] = (user_id, now + self.TTL)
        return code

    def redeem(self, code):
        with self._lock:
            user_id, expires = self._codes.pop(code, (None, 0)) \
                if isinstance(code, str) else (None, 0)
        return user_id if expires > time.monotonic() else None


class RateLimiter:
    """Token bucket per key: `burst` at once, refilled at `per_minute`."""

    def __init__(self, per_minute, burst):
        self.rate = per_minute / 60
        self.burst = burst
        self._buckets = {}
        self._lock = threading.Lock()

    def allow(self, key, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            if len(self._buckets) > 10000:        # forget buckets that refilled
                self._buckets = {k: v for k, v in self._buckets.items()
                                 if v[0] + (now - v[1]) * self.rate < self.burst}
            tokens, seen = self._buckets.get(key, (self.burst, now))
            tokens = min(self.burst, tokens + (now - seen) * self.rate)
            ok = tokens >= 1
            self._buckets[key] = (tokens - 1 if ok else tokens, now)
            return ok
