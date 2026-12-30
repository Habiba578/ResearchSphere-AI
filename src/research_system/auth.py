
"""Security helpers for the password-protected public demo."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

COOKIE_NAME = "researchsphere_session"
DEFAULT_SESSION_TTL = 8 * 60 * 60

LOCAL_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}


def auth_enabled() -> bool:
    return os.getenv("DEMO_AUTH_ENABLED", "false").strip().lower() == "true"


def ensure_auth_config() -> None:
    if not auth_enabled():
        return

    if not os.getenv("DEMO_PASSWORD"):
        raise RuntimeError(
            "DEMO_PASSWORD is required when demo authentication is enabled."
        )

    secret = os.getenv("DEMO_AUTH_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError(
            "DEMO_AUTH_SECRET must contain at least 32 characters."
        )


def session_ttl() -> int:
    try:
        value = int(
            os.getenv("DEMO_SESSION_TTL_SECONDS", str(DEFAULT_SESSION_TTL))
        )
    except ValueError:
        value = DEFAULT_SESSION_TTL

    return max(300, min(value, 86400))


def allowed_origins() -> set[str]:
    configured = os.getenv("DEMO_ALLOWED_ORIGINS", "").strip()

    if not configured:
        return LOCAL_ORIGINS.copy()

    return {
        origin.strip().rstrip("/")
        for origin in configured.split(",")
        if origin.strip()
    }


def require_valid_origin(request: Request) -> None:
    origin = request.headers.get("origin")

    if not origin:
        raise HTTPException(
            status_code=403,
            detail="Request origin could not be verified.",
        )

    try:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Invalid origin")
    except ValueError:
        raise HTTPException(
            status_code=403,
            detail="Invalid request origin.",
        )

    if origin.rstrip("/") not in allowed_origins():
        raise HTTPException(
            status_code=403,
            detail="Request origin is not allowed.",
        )


def verify_password(password: str) -> bool:
    ensure_auth_config()
    expected = os.getenv("DEMO_PASSWORD", "")

    return bool(expected) and hmac.compare_digest(password, expected)


def create_session_token() -> str:
    ensure_auth_config()

    expiry = int(time.time()) + session_ttl()
    message = f"researchsphere:{expiry}".encode("utf-8")
    secret = os.environ["DEMO_AUTH_SECRET"].encode("utf-8")

    signature = hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()

    return f"{expiry}.{signature}"


def verify_session_token(token: str | None) -> bool:
    ensure_auth_config()

    if not token:
        return False

    try:
        expiry_text, supplied_signature = token.split(".", 1)
        expiry = int(expiry_text)
    except (ValueError, TypeError):
        return False

    if expiry <= int(time.time()):
        return False

    message = f"researchsphere:{expiry}".encode("utf-8")
    secret = os.environ["DEMO_AUTH_SECRET"].encode("utf-8")

    expected_signature = hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(
        supplied_signature,
        expected_signature,
    )


def require_session(request: Request) -> None:
    if not auth_enabled():
        return

    ensure_auth_config()

    token = request.cookies.get(COOKIE_NAME)

    if not verify_session_token(token):
        raise HTTPException(
            status_code=401,
            detail="Please log in to continue.",
        )

    if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        require_valid_origin(request)


def cookie_settings() -> dict:
    return {
        "key": COOKIE_NAME,
        "httponly": True,
        "secure": (
            os.getenv("DEMO_COOKIE_SECURE", "false").strip().lower()
            == "true"
        ),
        "samesite": "strict",
        "max_age": session_ttl(),
        "path": "/",
    }
