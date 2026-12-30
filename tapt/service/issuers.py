"""Who signs Wallet passes: Apple certificates and Google service accounts.

A connection belongs to one shop, or to every shop when `shop_id` is null. The
server makes Apple's private key itself, so the key is never downloaded or sent.
"""
import base64
import binascii
import datetime as dt
import json
import re
from functools import lru_cache
from typing import NamedTuple

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from . import auth, config
from .db import Refused, one, rows

WARN_DAYS = 30
READY = "sealed_key IS NOT NULL AND (expires_at IS NULL OR expires_at > now())"


class Apple(NamedTuple):
    key: rsa.RSAPrivateKey
    certificate: x509.Certificate
    authority: x509.Certificate


class Google(NamedTuple):
    key: rsa.RSAPrivateKey
    email: str


# --- finding one ---------------------------------------------------------------

def for_shop(db, platform: str, shop_id: int) -> dict | None:
    """The working connection a new pass should use. The shop's own comes first."""
    return next((row for row in rows(db, f"""SELECT * FROM wallet_issuers WHERE platform=%s AND {READY}
        AND (shop_id=%s OR shop_id IS NULL) ORDER BY shop_id NULLS LAST""", (platform, shop_id)) if not _closed(row)), None)


def _own(db, platform: str, shop_id: int | None, lock: bool = False) -> dict | None:
    return one(db, f"""SELECT * FROM wallet_issuers WHERE platform=%s AND shop_id IS NOT DISTINCT FROM %s
                       {'FOR UPDATE' if lock else ''}""", (platform, shop_id))


def overview(db, shop_id: int | None) -> dict:
    """What an operator sees. Never includes a key."""
    result = {}
    for platform in ("apple", "google"):
        row = _own(db, platform, shop_id)
        ends = row and row["expires_at"]
        left = ends and (ends - dt.datetime.now(dt.timezone.utc)).days
        result[platform] = {
            "state": "none" if not row else "waiting" if not row["sealed_key"] else
                     "expired" if ends and left < 0 else "ready",
            "identifier": row["identifier"] if row else "", "expires_at": ends,
            "renew": bool(ends) and left < WARN_DAYS, "requested": bool(row and row["sealed_request"]),
            "problem": (row["sealed_key"] and _closed(row) or row["problem"]) if row else ""}
    return result


def attention(db) -> list:
    """Connections that need an operator soon or now."""
    found = rows(db, f"""SELECT i.*, s.slug, s.name, i.expires_at < now() + interval '{WARN_DAYS} days' AS ending
        FROM wallet_issuers i LEFT JOIN shops s ON s.id = i.shop_id WHERE i.sealed_key IS NOT NULL ORDER BY i.id""")
    found = [{**row, "problem": _closed(row) or row["problem"]} for row in found]
    return [{key: row[key] for key in ("platform", "slug", "name", "expires_at", "problem")}
            for row in found if row["problem"] or row["ending"]]


# --- Apple ---------------------------------------------------------------------

def apple_request(db, shop_id: int | None) -> str:
    """A certificate request to upload to Apple. Asking again gives the same one, so a lost file does no harm."""
    db.execute("INSERT INTO wallet_issuers(platform, shop_id) VALUES ('apple', %s) ON CONFLICT DO NOTHING", (shop_id,))
    row = _own(db, "apple", shop_id, lock=True)
    key = _opens(row["sealed_request"])
    if not key:
        key = rsa.generate_private_key(65537, 2048)
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
        db.execute("UPDATE wallet_issuers SET sealed_request=%s WHERE id=%s", (auth.seal(pem), row["id"]))
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"{config.product()} Wallet")])
    return (x509.CertificateSigningRequestBuilder().subject_name(subject).sign(key, hashes.SHA256())
            .public_bytes(serialization.Encoding.PEM).decode())


def authorities() -> list:
    """Apple's own intermediate certificates. Every pass certificate is issued by one of them."""
    return [x509.load_der_x509_certificate(file.read_bytes())
            for file in sorted((config.ROOT / "service" / "certs").glob("*.cer"))]


def _authority(certificate) -> x509.Certificate | None:
    for authority in authorities():
        try:
            certificate.verify_directly_issued_by(authority)
            return authority
        except (ValueError, TypeError, InvalidSignature):
            continue
    return None


def _opens(sealed: str | None):
    """The key inside, or None. A key sealed before TAPT_SECRET changed can't be opened, only replaced."""
    try:
        return sealed and _private(auth.unseal(sealed))
    except RuntimeError:
        return None


def _public(key) -> bytes:
    return key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def apple_certificate(db, shop_id: int | None, raw: bytes) -> dict:
    """Finish connecting, or renew, with the certificate Apple made from our request."""
    try:
        certificate = (x509.load_pem_x509_certificate(raw) if raw.lstrip().startswith(b"-----")
                       else x509.load_der_x509_certificate(raw))
        name = {part.oid: part.value for part in certificate.subject}
        identifier, team = name.get(NameOID.USER_ID, ""), name.get(NameOID.ORGANIZATIONAL_UNIT_NAME, "")
    except ValueError:
        raise Refused(422, "bad_certificate", "That isn’t a certificate. Choose the pass.cer file from Apple.") from None
    if not re.fullmatch(r"pass\.[A-Za-z0-9.-]{1,150}", identifier) or not re.fullmatch(r"[A-Z0-9]{10}", team):
        raise Refused(422, "bad_certificate", "That certificate isn’t for Wallet passes. In Apple’s site, make one for a Pass Type ID.")
    if not _authority(certificate):
        raise Refused(422, "bad_certificate", "That certificate wasn’t issued by Apple.")
    now = dt.datetime.now(dt.timezone.utc)
    if not certificate.not_valid_before_utc <= now < certificate.not_valid_after_utc:
        raise Refused(422, "bad_certificate", "That certificate has expired. Make a new one.")
    row = _own(db, "apple", shop_id, lock=True)
    sealed = row and next((s for s in (row["sealed_request"], row["sealed_key"]) if _opens(s)
                           and _public(_opens(s).public_key()) == _public(certificate.public_key())), None)
    if not sealed:
        raise Refused(409, "wrong_request", "That certificate was made from a different request. "
                      "Download the request file here again and use that one.")
    _same_identity(db, row, identifier, "Pass Type ID")
    db.execute("""UPDATE wallet_issuers SET identifier=%s, team=%s, certificate=%s, expires_at=%s, sealed_key=%s,
                  sealed_request = CASE WHEN sealed_request = %s THEN NULL ELSE sealed_request END, problem='' WHERE id=%s""",
               (identifier, team, certificate.public_bytes(serialization.Encoding.DER), certificate.not_valid_after_utc,
                sealed, sealed, row["id"]))
    _resend(db, row["id"])
    return row


def _same_identity(db, row: dict, identifier: str, label: str):
    """Saved passes are tied to the identity they were made with, for good."""
    if row["identifier"] not in ("", identifier) and one(
            db, "SELECT 1 FROM wallet_passes WHERE issuer_id=%s LIMIT 1", (row["id"],)):
        raise Refused(409, "identity_locked", f"Customers already have cards from {row['identifier']}, "
                      f"so this needs the same {label}.")


def _resend(db, issuer_id: int):
    """A renewed connection sends whatever was stuck behind the old one."""
    db.execute("""UPDATE wallet_passes SET due_at=now(), attempts=0 WHERE id IN (
        SELECT id FROM wallet_passes WHERE issuer_id=%s ORDER BY id FOR UPDATE)""", (issuer_id,))


# --- Google --------------------------------------------------------------------

def google_account(text: str) -> tuple[str, Google]:
    """Read a service account file. Returns only the parts we need, ready to seal."""
    try:
        data = json.loads(text)
        email, pem = data["client_email"], data["private_key"]
        key = serialization.load_pem_private_key(pem.encode(), password=None)
        if (data["type"] != "service_account" or not re.fullmatch(r"[a-z0-9@.-]+\.gserviceaccount\.com", email)
                or not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refused(422, "bad_account", "That isn’t a service account key. Choose the JSON file from Google Cloud.") from None
    return json.dumps({"client_email": email, "private_key": pem}), Google(key, email)


def save_google(db, shop_id: int | None, identifier: str, account: str) -> dict:
    db.execute("INSERT INTO wallet_issuers(platform, shop_id) VALUES ('google', %s) ON CONFLICT DO NOTHING", (shop_id,))
    row = _own(db, "google", shop_id, lock=True)
    _same_identity(db, row, identifier, "issuer ID")
    db.execute("UPDATE wallet_issuers SET identifier=%s, sealed_key=%s, problem='' WHERE id=%s",
               (identifier, auth.seal(account), row["id"]))
    db.execute("DELETE FROM wallet_classes WHERE issuer_id=%s", (row["id"],))
    _resend(db, row["id"])
    return row


# --- using one -----------------------------------------------------------------

def _private(pem: str):
    # Our own sealed key, checked when it was stored. Checking it again takes longer than signing.
    return serialization.load_pem_private_key(pem.encode(), password=None, unsafe_skip_rsa_key_validation=True)


@lru_cache(maxsize=64)
def _apple(sealed_key: str, certificate: bytes) -> Apple:
    loaded = x509.load_der_x509_certificate(certificate)
    return Apple(_private(auth.unseal(sealed_key)), loaded, _authority(loaded))


@lru_cache(maxsize=64)
def _google(sealed_key: str) -> Google:
    account = json.loads(auth.unseal(sealed_key))
    return Google(_private(account["private_key"]), account["client_email"])


CLOSED = "The saved key no longer opens, because TAPT_SECRET changed. Connect again."


def _open(make, *sealed):
    try:
        return make(*sealed)
    except RuntimeError:
        raise Refused(503, "key_closed", CLOSED) from None


def apple(issuer: dict) -> Apple:
    return _open(_apple, issuer["sealed_key"], bytes(issuer["certificate"]))


def google(issuer: dict) -> Google:
    return _open(_google, issuer["sealed_key"])


def _closed(row: dict) -> str:
    """Why this connection's key can't be used, if it can't."""
    try:
        (apple if row["platform"] == "apple" else google)(row)
        return ""
    except Refused as refused:
        return refused.detail


def decode_file(text: str) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise Refused(422, "bad_certificate", "That file couldn’t be read. Choose it again.") from None
