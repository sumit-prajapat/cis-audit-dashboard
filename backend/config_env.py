"""
Runtime settings read from the environment, in one place.

Anything security-sensitive fails closed: an unset APP_ENV counts as production.
(Named config_env because backend/config/ already holds the deployment files.)
"""
import logging
import os

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


APP_ENV = (os.getenv("APP_ENV") or "production").strip().lower()
IS_DEV = APP_ENV in {"development", "dev", "local", "test"}
IS_PRODUCTION = not IS_DEV

FRONTEND_URL = (
    os.getenv("FRONTEND_URL")
    or ("http://localhost:5173" if IS_DEV else "https://cis-audit-dashboard.vercel.app")
).rstrip("/")

# Header set by a trusted proxy that carries the real client IP, for example
# "CF-Connecting-IP" on Render. Leave unset when nothing sits in front of the app:
# clients can forge any header that a proxy does not overwrite.
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER", "").strip()

# Plan limits only make sense when customers can actually buy a bigger plan, so they
# are on by default as soon as Stripe is configured.
ENFORCE_DEVICE_LIMITS = env_bool("ENFORCE_DEVICE_LIMITS", bool(os.getenv("STRIPE_SECRET_KEY")))

SCANNER_TOKEN_HOURS = int(os.getenv("SCANNER_TOKEN_HOURS", "24"))

_PLACEHOLDER_MARKERS = ("change-in-production", "changeme", "fallback-secret", "generate_with", "your-secret")


def _load_secret_key() -> str:
    key = os.getenv("SECRET_KEY", "").strip()
    is_placeholder = not key or any(marker in key.lower() for marker in _PLACEHOLDER_MARKERS)

    if is_placeholder and IS_PRODUCTION:
        raise RuntimeError(
            "SECRET_KEY is missing or still a placeholder. Anyone could forge logins. "
            "Run `python generate_secret.py` and set the result as SECRET_KEY."
        )
    if is_placeholder:
        logger.warning("Using a development SECRET_KEY. Do not use this in production.")
        return key or "development-only-secret-key"
    if len(key) < 32:
        logger.warning("SECRET_KEY is shorter than 32 characters. Generate a longer one.")
    return key


SECRET_KEY = _load_secret_key()

# The key before the last change. Two-factor keys saved under it stay readable, and move to the
# new key the next time their owner signs in. It is not accepted for anything else.
PREVIOUS_SECRET_KEY = os.getenv("PREVIOUS_SECRET_KEY", "").strip()
