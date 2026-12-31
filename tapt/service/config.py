"""Settings from the environment. Read on use, so tests and commands can set them."""
import os
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parent.parent


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url:
        raise RuntimeError("Set DATABASE_URL to a Postgres connection string.")
    if not dev() and not conninfo_to_dict(url).get("sslmode"):
        url = make_conninfo(url, sslmode="require")  # The default can fall back to plain text.
    return url


def product() -> str:
    """The service's own name, wherever customers and shops see it."""
    return os.getenv("TAPT_NAME", "").strip() or "Punch Pass"


def dev() -> bool:
    """Local development over plain http. Never true on Vercel."""
    return os.getenv("TAPT_DEV") == "1" and not os.getenv("VERCEL")


def secret() -> str:
    value = os.getenv("TAPT_SECRET", "")
    if len(value) < 32:
        if dev():
            return "local-development-secret-not-for-production"
        raise RuntimeError("Set TAPT_SECRET to at least 32 random characters.")
    return value


def public_url() -> str:
    """The address printed on signs and put in links. Empty means use the request."""
    url = os.getenv("TAPT_URL", "").rstrip("/")
    if os.getenv("VERCEL_ENV") == "preview" and os.getenv("VERCEL_URL"):
        return "https://" + os.environ["VERCEL_URL"]
    if not url and not dev():
        raise RuntimeError("Set TAPT_URL to the public address, such as https://example.com.")
    return url
