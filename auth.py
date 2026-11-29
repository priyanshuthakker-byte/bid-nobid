"""
auth.py — simple team login for the whole app.

- One shared team password: env TEAM_PASSWORD (falls back to ADMIN_TOKEN). Each person also types their name,
  which is stamped on the activity log ("who did what").
- Session = signed cookie (HMAC-SHA256, 14 days). Scripts can still use the X-Admin-Token header.
- If neither TEAM_PASSWORD nor ADMIN_TOKEN is set (local development), login is switched off.
"""
import base64
import hashlib
import hmac
import os
import time
from typing import Optional

COOKIE = "tiq_session"
MAX_AGE = 14 * 24 * 3600

# paths reachable without logging in
PUBLIC_PREFIXES = ("/login", "/api/v2/login", "/api/v2/me", "/healthz", "/assets/", "/favicon")


def team_password() -> str:
    return os.environ.get("TEAM_PASSWORD") or os.environ.get("ADMIN_TOKEN") or ""


def enabled() -> bool:
    return bool(team_password())


def _secret() -> bytes:
    base = os.environ.get("SESSION_SECRET") or os.environ.get("JWT_SECRET") or team_password() or "dev"
    return hashlib.sha256(("tiq:" + base).encode()).digest()


def make_token(name: str) -> str:
    name = (name or "Team").strip()[:40].replace("|", " ")
    exp = str(int(time.time()) + MAX_AGE)
    msg = f"{name}|{exp}".encode()
    sig = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(msg + b"|" + sig.encode()).decode()


def read_token(token: str) -> Optional[str]:
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        name, exp, sig = raw.rsplit("|", 2)
        good = hmac.new(_secret(), f"{name}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        if hmac.compare_digest(sig, good) and int(exp) > time.time():
            return name
    except Exception:
        pass
    return None


def check_password(pw: str) -> bool:
    tp = team_password()
    return bool(tp) and hmac.compare_digest((pw or "").encode(), tp.encode())


def user_from_request(request) -> Optional[str]:
    """Name of the signed-in person, 'Admin' for a valid X-Admin-Token, None if not signed in."""
    if not enabled():
        return "Team"
    tok = request.cookies.get(COOKIE, "")
    name = read_token(tok) if tok else None
    if name:
        return name
    admin = os.environ.get("ADMIN_TOKEN", "")
    hdr = request.headers.get("X-Admin-Token", "")
    if admin and hdr and hmac.compare_digest(hdr.encode(), admin.encode()):
        return "Admin"
    return None


def is_public(path: str) -> bool:
    return path == "/login" or any(path.startswith(p) for p in PUBLIC_PREFIXES)
