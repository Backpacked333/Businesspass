"""Optional, offline Wallet issuance. No credentials or card state stored here.

Not linked from any page in stage 1. Credentials are read per shop, using the
shop's web address in upper case with hyphens as underscores.
"""
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12, pkcs7
    from cryptography.x509.oid import NameOID
except ImportError:
    x509 = None

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None

try:
    import jwt
except ImportError:
    jwt = None


from .sign import text_on


class WalletError(RuntimeError):
    """Safe to display without revealing secret paths or key material."""


_SAVE = "https://pay.google.com/gp/v/save/"


def _get(slug, key):
    return os.getenv(f"RETURNKIT_{slug.upper().replace('-', '_')}_{key}", "").strip()


def _read(slug, key):
    path = Path(_get(slug, key))
    if not path.is_absolute() or not path.is_file():
        raise WalletError("A required signing file is unavailable.")
    return path.read_bytes()


def _apple_config(slug):
    if not x509 or not Image:
        raise WalletError("Install Apple Wallet dependencies.")
    password = (_read(slug, "APPLE_PASSWORD_FILE").rstrip(b"\r\n")
                if _get(slug, "APPLE_PASSWORD_FILE") else None)
    key, cert, _ = pkcs12.load_key_and_certificates(_read(slug, "APPLE_P12"), password)
    wwdr = _read(slug, "APPLE_WWDR")
    ca = (x509.load_pem_x509_certificate(wwdr) if wwdr.startswith(b"-----")
          else x509.load_der_x509_certificate(wwdr))
    cert.verify_directly_issued_by(ca)
    now = dt.datetime.now(dt.timezone.utc)
    if any(not c.not_valid_before_utc <= now <= c.not_valid_after_utc for c in (cert, ca)):
        raise WalletError("An Apple certificate is outside its validity period.")
    uid = cert.subject.get_attributes_for_oid(NameOID.USER_ID)[0].value
    team = cert.subject.get_attributes_for_oid(NameOID.ORGANIZATIONAL_UNIT_NAME)[0].value
    if not uid.startswith("pass.") or uid != _get(slug, "APPLE_PASS_ID") or not team or not key:
        raise WalletError("Check the merchant's Apple pass identity.")
    location = _get(slug, "APPLE_LOCATION")
    locations = []
    if location:
        lat, lon = map(float, location.split(","))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise WalletError("Invalid merchant location.")
        locations.append(dict(latitude=lat, longitude=lon))
    return key, cert, ca, uid, team, locations


def _google_config(slug):
    if not x509 or not jwt:
        raise WalletError("Install Google Wallet dependencies.")
    cls = _get(slug, "GOOGLE_CLASS_ID")
    if not re.fullmatch(r"[0-9]+\.[a-zA-Z0-9._-]+", cls):
        raise WalletError("Invalid Google loyalty class ID.")
    identity = json.loads(_read(slug, "GOOGLE_SERVICE_ACCOUNT"))
    email = identity["client_email"]
    if identity.get("type") != "service_account" or not email.endswith(".gserviceaccount.com"):
        raise WalletError("Invalid Google service account.")
    key = serialization.load_pem_private_key(identity["private_key"].encode(), password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
        raise WalletError("Invalid Google signing key.")
    return key, email, cls


def available(slug) -> dict:
    """Local preflight only: whether this shop's signing files look usable."""
    status = {"apple": False, "google": False}
    for platform, check in (("apple", _apple_config), ("google", _google_config)):
        if not _get(slug, platform.upper() + ("_P12" if platform == "apple" else "_CLASS_ID")):
            continue
        try:
            check(slug)
        except Exception:
            continue
        status[platform] = True
    return status


def _rgb(color):
    if not re.fullmatch(r"#[0-9a-f]{6}", color):
        raise WalletError("Invalid card color.")
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _validate(card):
    if (not re.fullmatch(r"[a-z0-9-]{3,40}", card.get("slug", ""))
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", card["member"])):
        raise WalletError("Invalid shop or member code.")
    for field in ("stamps", "goal", "rewards", "visits"):
        if type(card[field]) is not int or card[field] < 0:
            raise WalletError("Invalid card balance.")
    if card["goal"] < 1 or card["stamps"] > card["goal"]:
        raise WalletError("Invalid reward goal.")
    return card["slug"], card["member"]


def _icon(color, scale):
    # Original four-dot stamp mark, rendered directly at each pass icon resolution.
    size = 29 * scale
    canvas = Image.new("RGB", (size, size), color)
    draw = ImageDraw.Draw(canvas)
    for x, y in ((6, 6), (16, 6), (6, 16), (16, 16)):
        draw.ellipse((x * scale, y * scale, (x + 7) * scale - 1, (y + 7) * scale - 1),
                     fill="#edffad" if x + y == 32 else "white")
    data = io.BytesIO()
    canvas.save(data, format="PNG")
    return data.getvalue()


def _json(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False).encode()


def issue_apple(card: dict) -> bytes:
    """Sign a snapshot with the same serial number on each download."""
    try:
        slug, member = _validate(card)
        key, cert, ca, uid, team, locations = _apple_config(slug)
        color = _rgb(card["color"])
        ink = "rgb" + str(_rgb(text_on(card["color"])))
        snapshot = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        payload = {
            "formatVersion": 1, "passTypeIdentifier": uid, "teamIdentifier": team,
            "serialNumber": f"{slug}-{member}", "organizationName": card["name"],
            "description": f"{card['name']} rewards", "logoText": card["name"],
            "backgroundColor": "rgb" + str(color),
            "foregroundColor": ink, "labelColor": ink,
            "barcodes": [{"format": "PKBarcodeFormatQR", "message": member,
                          "messageEncoding": "iso-8859-1", "altText": member}],
            "storeCard": {
                "primaryFields": [{"key": "progress", "label": "STAMPS AT ISSUE",
                                   "value": f"{card['stamps']} / {card['goal']}"}],
                "secondaryFields": [{"key": "earned", "label": "REWARDS AT ISSUE",
                                     "value": card["rewards"]},
                                    {"key": "visits", "label": "VISITS AT ISSUE",
                                     "value": card["visits"]}],
                "backFields": [{"key": "reward", "label": "Reward", "value": card["reward"]},
                               {"key": "issued", "label": "Snapshot", "value":
                                f"{snapshot}. Check your web card for your live balance."}]
            }
        }
        if locations:
            locations[0]["relevantText"] = f"{card['name']} is nearby"
            payload["locations"] = locations
        files = {"pass.json": _json(payload)}
        for scale, suffix in ((1, ""), (2, "@2x"), (3, "@3x")):
            files[f"icon{suffix}.png"] = _icon(color, scale)
        # This manifest format is prescribed by Apple. CMS signs it with SHA-256.
        manifest = _json({name: hashlib.sha1(data).hexdigest() for name, data in files.items()})
        files["manifest.json"] = manifest
        files["signature"] = (pkcs7.PKCS7SignatureBuilder().set_data(manifest)
                              .add_signer(cert, key, hashes.SHA256()).add_certificate(ca)
                              .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature,
                                                                pkcs7.PKCS7Options.Binary]))
        result = io.BytesIO()
        with ZipFile(result, "w", ZIP_DEFLATED) as package:
            for name, contents in files.items():
                package.writestr(name, contents)
        return result.getvalue()
    except WalletError:
        raise
    except Exception:
        raise WalletError("Apple pass signing failed. Check the merchant configuration.") from None


def issue_google(card: dict) -> str:
    """Create a Save URL for an existing merchant-owned class. No REST writes."""
    try:
        slug, member = _validate(card)
        key, email, cls = _google_config(slug)
        issuer = cls.split(".", 1)[0]
        now = dt.datetime.now(dt.timezone.utc)
        obj = {
            "id": f"{issuer}.returnkit_{slug}_{member}", "classId": cls,
            "state": "ACTIVE", "accountId": member,
            "barcode": {"type": "QR_CODE", "value": member, "alternateText": member},
            "loyaltyPoints": {"label": "At issue",
                              "balance": {"string": f"{card['stamps']}/{card['goal']}"}},
            "textModulesData": [{"id": "snapshot", "header": "Stamps at issue",
                                 "body": f"{now:%Y-%m-%d %H:%M UTC}. Check your web card for your live balance."}],
        }
        claims = {"iss": email, "aud": "google", "typ": "savetowallet",
                  "iat": int(now.timestamp()), "origins": [], "payload": {"loyaltyObjects": [obj]}}
        token = jwt.encode(claims, key, algorithm="RS256")
        if len(token) >= 1800:
            raise WalletError("Google pass data exceeds the safe URL size.")
        return _SAVE + token
    except WalletError:
        raise
    except Exception:
        raise WalletError("Google pass signing failed. Check the merchant configuration.") from None
