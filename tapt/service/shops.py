"""Shop settings, rewards, branding and logos."""
import hashlib
import io
import re
import warnings
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from . import marks, outbox
from .auth import clean_email
from .db import Refused, one
from .ledger import prizes

BRAND = ("name", "kind", "goal", "reward", "points_per_dollar", "style", "lettering", "fill", "color", "color2", "accent", "shape", "mark", "menu_url", "review_url",
         "instagram_url", "link_label", "link_url")
PUBLIC = ("slug", "status", "logo_tag", "logo_wide") + BRAND
CONTACT = ("address", "phone", "contact_email", "latitude", "longitude")
SETTINGS = BRAND + CONTACT + ("timezone", "wait_minutes", "require_receipt")
ON_PASS = BRAND + CONTACT  # What a saved Wallet pass shows.
LOGO_BYTES = 2 * 1024 * 1024
RESERVED = {"admin", "api", "counter", "login", "manage", "pair", "static", "wallet", "welcome"}


def public(db, shop: dict) -> dict:
    return {key: shop[key] for key in PUBLIC} | {"prizes": prizes(db, shop["id"])}


def settings(db, shop: dict) -> dict:
    found = {key: shop[key] for key in PUBLIC[:3] + SETTINGS} | {"prizes": prizes(db, shop["id"])}
    latitude, longitude = found.pop("latitude"), found.pop("longitude")
    return found | {"location": "" if latitude is None else f"{latitude}, {longitude}", "wallet": shop["wallet"]}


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
    for key in ("name", "reward", "link_label", "address"):
        if key in data and not data[key].isprintable():
            raise Refused(422, "bad_text", "Remove unusual characters and try again.")
    for key in ("color", "color2", "accent"):
        if key in data:
            data[key] = data[key].lower()
            if not re.fullmatch(r"#[0-9a-f]{6}", data[key]):
                raise Refused(422, "bad_color", "Choose a color such as #153821.")
    if data.get("mark", "star") not in marks.CHOICES:
        raise Refused(422, "bad_mark", "Choose a stamp shape from the list.")
    for key in ("menu_url", "review_url", "instagram_url", "link_url"):
        if data.get(key):
            data[key] = https(data[key])
    if bool(data.get("link_label")) != bool(data.get("link_url")) and "link_url" in data:
        raise Refused(422, "bad_link", "Give the extra link both a label and an address.")
    if data.get("contact_email"):
        data["contact_email"] = clean_email(data["contact_email"])
    if data.get("phone") and not re.fullmatch(r"\+?[0-9()][0-9 ().-]{5,24}", data["phone"]):
        raise Refused(422, "bad_phone", "Enter a phone number such as (212) 555-0123.")
    if "location" in data:
        data["latitude"], data["longitude"] = place(data.pop("location"))
    if "timezone" in data and not one(db, "SELECT 1 FROM pg_timezone_names WHERE name=%s",
                                      (data["timezone"],)):
        raise Refused(422, "bad_timezone", "Choose a time zone from the list.")
    return data


def place(text: str) -> tuple:
    """Coordinates as maps apps copy them, such as "40.8126, -73.9626". Empty means none."""
    if not text:
        return None, None
    match = re.fullmatch(r"\(?(-?\d{1,2}(?:\.\d{1,20})?) ?, ?(-?\d{1,3}(?:\.\d{1,20})?)\)?", text)
    latitude, longitude = map(float, match.groups()) if match else (999, 999)
    if abs(latitude) > 90 or abs(longitude) > 180 or latitude == longitude == 0:
        raise Refused(422, "bad_location", "Enter a location such as 40.8126, -73.9626.")
    return round(latitude, 6), round(longitude, 6)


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


def _save_prizes(db, shop_id: int, wanted: list):
    """Make the list match. Dropped rewards are switched off, because past events refer to them."""
    kept = []
    for prize in wanted:
        name = " ".join(prize["name"].split())
        if not name or not name.isprintable():
            raise Refused(422, "missing", "Give every reward a name.")
        row = prize.get("id") and one(db, """UPDATE prizes SET name=%s, cost=%s
            WHERE id=%s AND shop_id=%s AND active RETURNING id""", (name, prize["cost"], prize["id"], shop_id))
        row = row or one(db, "INSERT INTO prizes(shop_id, name, cost) VALUES (%s,%s,%s) RETURNING id",
                         (shop_id, name, prize["cost"]))
        kept.append(row["id"])
    db.execute("UPDATE prizes SET active=false WHERE shop_id=%s AND active AND NOT id = ANY(%s)", (shop_id, kept))


def _complete(shop: dict, offered: list):
    """Each kind needs something to earn."""
    if shop["kind"] == "points" and not offered:
        raise Refused(422, "missing", "Add at least one reward.")
    if shop["kind"] == "punch" and not (shop.get("goal") and shop.get("reward")):
        raise Refused(422, "missing", "Enter the reward and how many stamps it takes.")


def create(db, slug: str, data: dict) -> dict:
    if slug in RESERVED or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]", slug):
        raise Refused(422, "bad_slug", "Use 3 to 40 lowercase letters, digits or hyphens for the web address.")
    data = {"kind": "punch", **clean(db, data)}
    _complete(data, data.get("prizes"))
    if data["kind"] == "points":
        data.setdefault("wait_minutes", 0)  # Each entry already needs a typed total.
    fields = [key for key in SETTINGS if key in data]
    shop = one(db, f"""INSERT INTO shops(slug, {', '.join(fields)})
        VALUES (%s{', %s' * len(fields)}) ON CONFLICT (slug) DO NOTHING RETURNING *""",
               [slug] + [data[key] for key in fields])
    if not shop:
        raise Refused(409, "slug_taken", "Another shop already uses that web address.")
    _save_prizes(db, shop["id"], data.get("prizes", []))
    return shop


def update(db, shop_id: int, data: dict) -> dict:
    data = clean(db, data)
    # Locking the row makes a customer who is joining right now wait, so none can slip in mid-switch.
    shop = one(db, "SELECT * FROM shops WHERE id=%s FOR UPDATE", (shop_id,))
    if data.get("kind", shop["kind"]) != shop["kind"] and one(
            db, "SELECT 1 FROM members WHERE shop_id=%s LIMIT 1", (shop_id,)):
        raise Refused(409, "kind_locked", "Customers already have cards here, so the card type can’t change.")
    before, offered = shop, prizes(db, shop_id)
    _complete({**shop, **data}, data["prizes"] if "prizes" in data else offered)
    if fields := [key for key in SETTINGS if key in data]:
        shop = one(db, f"UPDATE shops SET {', '.join(f'{key}=%s' for key in fields)} WHERE id=%s RETURNING *",
                   [data[key] for key in fields] + [shop_id])
    if "prizes" in data:
        _save_prizes(db, shop_id, data["prizes"])
    if any(shop[key] != before[key] for key in ON_PASS) or prizes(db, shop_id) != offered:
        outbox.shop_changed(db, shop_id)
    return shop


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
    image = image.crop(image.getchannel("A").getbbox() or (0, 0, *image.size))  # Empty edges would make it look small.
    image.thumbnail((640, 512))
    image.info.clear()  # Otherwise an embedded color profile, of any content, is saved too.
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def set_logo(db, shop_id: int, raw: bytes | None) -> str:
    image = clean_logo(raw) if raw else None
    tag = hashlib.sha256(image).hexdigest()[:16] if image else ""
    size = Image.open(io.BytesIO(image)).size if image else (1, 1)
    db.execute("UPDATE shops SET logo=%s, logo_tag=%s, logo_wide=%s WHERE id=%s", (image, tag, size[0] > size[1] * 1.6, shop_id))
    outbox.shop_changed(db, shop_id)
    return tag
