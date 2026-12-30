"""Shop settings, branding and logos."""
import hashlib
import io
import re
import warnings
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from .db import Refused, one

BRAND = ("name", "goal", "reward", "color", "accent", "menu_url", "review_url",
         "instagram_url", "link_label", "link_url")
PUBLIC = ("slug", "status", "logo_tag") + BRAND
SETTINGS = BRAND + ("timezone", "wait_minutes", "require_receipt")
LOGO_BYTES = 2 * 1024 * 1024
RESERVED = {"admin", "api", "counter", "login", "manage", "pair", "static", "welcome"}


def public(shop: dict) -> dict:
    return {key: shop[key] for key in PUBLIC}


def settings(shop: dict) -> dict:
    return {key: shop[key] for key in PUBLIC[:3] + SETTINGS}


def by_slug(db, slug: str) -> dict:
    shop = one(db, "SELECT * FROM shops WHERE slug=%s", (slug,))
    if not shop:
        raise Refused(404, "no_shop", "Shop not found.")
    return shop


def clean(db, data: dict) -> dict:
    """Validate settings that have already passed type and length checks."""
    data = {k: " ".join(v.split()) if isinstance(v, str) else v for k, v in data.items()}
    for key in ("name", "reward"):
        if key in data and not data[key]:
            raise Refused(422, "missing", f"Enter the {'shop name' if key == 'name' else 'reward'}.")
    for key in ("name", "reward", "link_label"):
        if key in data and not data[key].isprintable():
            raise Refused(422, "bad_text", "Remove unusual characters and try again.")
    for key in ("color", "accent"):
        if key in data:
            data[key] = data[key].lower()
            if not re.fullmatch(r"#[0-9a-f]{6}", data[key]):
                raise Refused(422, "bad_color", "Choose a color such as #153821.")
    for key in ("menu_url", "review_url", "instagram_url", "link_url"):
        if data.get(key):
            data[key] = https(data[key])
    if bool(data.get("link_label")) != bool(data.get("link_url")) and "link_url" in data:
        raise Refused(422, "bad_link", "Give the extra link both a label and an address.")
    if "timezone" in data and not one(db, "SELECT 1 FROM pg_timezone_names WHERE name=%s",
                                      (data["timezone"],)):
        raise Refused(422, "bad_timezone", "Choose a time zone from the list.")
    return data


def https(url: str) -> str:
    try:
        parts = urlsplit(url)
        valid = (parts.scheme == "https" and parts.hostname and "." in parts.hostname
                 and not parts.username and parts.port in (None, 443) and " " not in url)
    except ValueError:
        valid = False
    if not valid or not url.isprintable():
        raise Refused(422, "bad_link", "Links must be full addresses that start with https://")
    return url


def create(db, slug: str, data: dict) -> dict:
    if slug in RESERVED or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]", slug):
        raise Refused(422, "bad_slug", "Use 3 to 40 lowercase letters, digits or hyphens for the web address.")
    data = clean(db, data)
    fields = [key for key in SETTINGS if key in data]
    shop = one(db, f"""INSERT INTO shops(slug, {', '.join(fields)})
        VALUES (%s{', %s' * len(fields)}) ON CONFLICT (slug) DO NOTHING RETURNING *""",
               [slug] + [data[key] for key in fields])
    if not shop:
        raise Refused(409, "slug_taken", "Another shop already uses that web address.")
    return shop


def update(db, shop_id: int, data: dict) -> dict:
    data = clean(db, data)
    fields = [key for key in SETTINGS if key in data]
    return one(db, f"UPDATE shops SET {', '.join(f'{key}=%s' for key in fields)} WHERE id=%s RETURNING *",
               [data[key] for key in fields] + [shop_id])


def clean_logo(raw: bytes) -> bytes:
    """Decode and re-encode, which drops metadata and anything hidden in the file."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as source:
                if source.width * source.height > 30_000_000:
                    raise ValueError
                image = ImageOps.exif_transpose(source).convert("RGBA")
    except Exception:
        raise Refused(422, "bad_logo", "Use a PNG, JPEG or WebP image.") from None
    image.thumbnail((512, 512))
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def set_logo(db, shop_id: int, raw: bytes | None) -> str:
    image = clean_logo(raw) if raw else None
    tag = hashlib.sha256(image).hexdigest()[:16] if image else ""
    db.execute("UPDATE shops SET logo=%s, logo_tag=%s WHERE id=%s", (image, tag, shop_id))
    return tag
