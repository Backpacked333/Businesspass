"""Settings from the environment. Read on use, so tests and commands can set them."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCT = "Returnkit"


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url:
        raise RuntimeError("Set DATABASE_URL to a Postgres connection string.")
    return url


def dev() -> bool:
    """Local development over plain http. Never true on Vercel."""
    return os.getenv("RETURNKIT_DEV") == "1" and not os.getenv("VERCEL")


def secret() -> str:
    value = os.getenv("RETURNKIT_SECRET", "")
    if len(value) < 32:
        if dev():
            return "local-development-secret-not-for-production"
        raise RuntimeError("Set RETURNKIT_SECRET to at least 32 random characters.")
    return value


def public_url() -> str:
    """The address printed on signs and put in links. Empty means use the request."""
    url = os.getenv("RETURNKIT_URL", "").rstrip("/")
    if os.getenv("VERCEL_ENV") == "preview" and os.getenv("VERCEL_URL"):
        return "https://" + os.environ["VERCEL_URL"]
    if not url and not dev():
        raise RuntimeError("Set RETURNKIT_URL to the public address, such as https://example.com.")
    return url
