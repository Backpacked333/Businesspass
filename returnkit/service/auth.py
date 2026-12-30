"""Accounts, authenticator codes, paired devices, staff PINs, sessions, throttles."""
import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken

from . import config
from .db import Refused, one, rows, tx

EMAIL = re.compile(r"[^@\s,;<>\"]{1,64}@[^@\s,;<>\"]{1,185}\.[^@\s.,;<>\"]{2,63}")
SESSION_HOURS = {"operator": 12, "owner": 24 * 7, "staff": 12}
WELCOME_HOURS = 72
PAIR_MINUTES = 15


# --- secrets -----------------------------------------------------------------

def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_secret(value: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(value.encode(), salt=salt, n=2**14, r=8, p=2, maxmem=2**26)
    return f"{salt.hex()}${key.hex()}"


def check_secret(value: str, stored: str) -> bool:
    salt, key = stored.split("$")
    tried = hashlib.scrypt(value.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=2, maxmem=2**26)
    return hmac.compare_digest(tried, bytes.fromhex(key))


# Checked when an account doesn't exist, so timing doesn't reveal which do.
_NOBODY = hash_secret(secrets.token_hex(16))


def _box() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.secret().encode()).digest()))


def seal(value: str) -> str:
    return _box().encrypt(value.encode()).decode()


def unseal(value: str) -> str:
    try:
        return _box().decrypt(value.encode()).decode()
    except InvalidToken:
        raise RuntimeError("RETURNKIT_SECRET does not match the stored authenticator data.") from None


def totp(secret: str, step: int) -> str:
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[at:at + 4])[0] & 0x7fffffff) % 1_000_000:06d}"


def totp_match(secret: str, code: str, after: int = 0) -> int | None:
    """Return the matching time step. Steps up to `after` were already used."""
    code, now = re.sub(r"\s", "", code), int(time.time()) // 30
    for step in (now, now - 1, now + 1):
        if step > after and hmac.compare_digest(totp(secret, step).encode(), code.encode()):
            return step
    return None


# --- throttles ---------------------------------------------------------------

def _mac(text: str) -> str:
    return hmac.new(config.secret().encode(), text.encode(), hashlib.sha256).hexdigest()


def throttle(key: str, limit: int, minutes: int, detail: str = ""):
    """Count an attempt in its own transaction, so a refused request still counts."""
    key = _mac(key)
    with tx() as db:
        hits = one(db, """INSERT INTO throttles AS t (key, hits) VALUES (%s, 1)
            ON CONFLICT (key) DO UPDATE SET
              hits = CASE WHEN t.started_at < now() - make_interval(mins => %s) THEN 1 ELSE t.hits + 1 END,
              started_at = CASE WHEN t.started_at < now() - make_interval(mins => %s) THEN now()
                           ELSE t.started_at END
            RETURNING hits""", (key, minutes, minutes))["hits"]
    if hits > limit:
        raise Refused(429, "slow_down", detail or f"Too many attempts. Wait {minutes} minutes and try again.")


def forgive(db, key: str, hits: int | None = None):
    """Forget a counted key, or only its latest `hits`."""
    if hits is None:
        db.execute("DELETE FROM throttles WHERE key=%s", (_mac(key),))
    else:
        db.execute("UPDATE throttles SET hits = greatest(hits - %s, 0) WHERE key=%s", (hits, _mac(key)))


def known(email: str) -> str:
    """Marks a browser that has signed in as this person. It opens nothing by itself."""
    return _mac(f"known:{email}")


def sweep(db):
    db.execute("DELETE FROM throttles WHERE started_at < now() - interval '1 day'")
    db.execute("DELETE FROM sessions WHERE expires_at < now()")
    db.execute("DELETE FROM links WHERE expires_at < now()")


# --- accounts ----------------------------------------------------------------

def clean_email(value: str) -> str:
    value = value.strip()
    if not EMAIL.fullmatch(value) or not value.isprintable():
        raise Refused(422, "bad_email", "Check the email address.")
    return value.lower()


def audit(db, action: str, detail: str = "", shop_id=None, account_id=None):
    db.execute("INSERT INTO audit(shop_id, account_id, action, detail) VALUES (%s,%s,%s,%s)",
               (shop_id, account_id, action, detail))


def _session(db, role: str, **owner) -> tuple[str, int]:
    token, hours = secrets.token_urlsafe(32), SESSION_HOURS[role]
    db.execute("""INSERT INTO sessions(token_hash, account_id, staff_id, device_id, expires_at)
                  VALUES (%s,%s,%s,%s, now() + make_interval(hours => %s))""",
               (digest(token), owner.get("account_id"), owner.get("staff_id"),
                owner.get("device_id"), hours))
    return token, hours * 3600


def login(email: str, password: str, code: str, ip: str, seen: str = "") -> tuple[dict, str, int]:
    email = email.strip().lower()[:254]
    throttle(f"login-ip:{ip}", 40, 15)
    throttle(f"login:{ip}:{email}", 8, 15)
    # Counted apart, so a stranger's guesses can't lock people out of browsers they already use.
    if hmac.compare_digest(seen.encode(), known(email).encode()):
        throttle(f"login-known:{email}", 60, 60)
    else:
        throttle(f"login-email:{email}", 60, 60)
    with tx() as db:
        account = one(db, "SELECT * FROM accounts WHERE lower(email)=%s", (email,))
        usable = bool(account and account["password_hash"] and not account["disabled_at"])
        if not check_secret(password, account["password_hash"] if usable else _NOBODY) or not usable:
            raise Refused(401, "bad_login", "The email or password is incorrect.")
        # Lock, then look again: a password reset that lands meanwhile must win.
        if not one(db, """SELECT 1 FROM accounts WHERE id=%s AND password_hash=%s AND disabled_at IS NULL
                          FOR UPDATE""", (account["id"], account["password_hash"])):
            raise Refused(401, "bad_login", "The email or password is incorrect.")
        if account["role"] == "operator":
            if not code.strip():
                raise Refused(401, "need_code", "Enter the 6-digit code from your authenticator app.")
            step = totp_match(unseal(account["totp_secret"]), code, account["totp_step"])
            # The guarded update stops one code being used by two requests at once.
            if not step or not one(db, """UPDATE accounts SET totp_step=%s
                                          WHERE id=%s AND totp_step < %s RETURNING id""",
                                   (step, account["id"], step)):
                raise Refused(401, "bad_code", "That code is incorrect or already used. Try the next one.")
        forgive(db, f"login:{ip}:{email}")
        sweep(db)
        token, seconds = _session(db, account["role"], account_id=account["id"])
        return account, token, seconds


def account_for(db, token: str | None) -> dict:
    account = token and one(db, """SELECT a.id, a.email, a.name, a.role FROM sessions s
        JOIN accounts a ON a.id = s.account_id
        WHERE s.token_hash=%s AND s.expires_at > now() AND a.disabled_at IS NULL""", (digest(token),))
    if not account:
        raise Refused(401, "sign_in", "Sign in to continue.")
    return account


def require_operator(db, token) -> dict:
    account = account_for(db, token)
    if account["role"] != "operator":
        raise Refused(403, "not_allowed", "Your account can’t open this page.")
    return account


def require_shop(db, token, slug: str) -> tuple[dict, dict]:
    """The signed-in account and the shop, only when that account may manage it."""
    account = account_for(db, token)
    shop = one(db, """SELECT s.* FROM shops s WHERE s.slug=%s AND (%s OR EXISTS (
        SELECT 1 FROM account_shops g WHERE g.shop_id = s.id AND g.account_id = %s))""",
               (slug, account["role"] == "operator", account["id"]))
    if not shop:
        raise Refused(404, "no_shop", "Shop not found.")
    return account, shop


def end_session(db, token: str | None):
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash=%s", (digest(token),))


def create_account(db, email: str, name: str, role: str) -> dict:
    name = " ".join(name.split())
    if not name.isprintable():
        raise Refused(422, "bad_text", "Check the name and try again.")
    person = one(db, """INSERT INTO accounts(email, name, role) VALUES (%s,%s,%s)
                        ON CONFLICT (lower(email)) DO NOTHING RETURNING *""", (clean_email(email), name, role))
    if not person:
        raise Refused(409, "email_used", "That email already has an account.")
    return person


def welcome_link(db, account_id: int) -> str:
    """A one-time link to set a password. Making a new one cancels the last."""
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM links WHERE account_id=%s", (account_id,))
    db.execute("""INSERT INTO links(token_hash, kind, account_id, expires_at)
                  VALUES (%s, 'welcome', %s, now() + make_interval(hours => %s))""",
               (digest(token), account_id, WELCOME_HOURS))
    return token


def _welcome(db, token):
    link = one(db, """SELECT l.*, a.email, a.role FROM links l JOIN accounts a ON a.id = l.account_id
        WHERE l.token_hash=%s AND l.kind='welcome' AND l.expires_at > now() AND a.disabled_at IS NULL
        FOR UPDATE OF l""", (digest(token),))
    if not link:
        raise Refused(410, "link_used", "This link has expired or was already used. Ask for a new one.")
    return link


def welcome(db, token: str) -> dict:
    link = _welcome(db, token)
    result = {"email": link["email"], "role": link["role"]}
    if link["role"] == "operator":
        secret = unseal(link["totp_secret"]) if link["totp_secret"] else (
            base64.b32encode(secrets.token_bytes(20)).decode())
        if not link["totp_secret"]:
            db.execute("UPDATE links SET totp_secret=%s WHERE token_hash=%s",
                       (seal(secret), link["token_hash"]))
        label = quote(f"{config.PRODUCT}:{link['email']}")
        result |= {"secret": secret,
                   "uri": f"otpauth://totp/{label}?secret={secret}&issuer={quote(config.PRODUCT)}"}
    return result


def finish_welcome(db, token: str, password: str, code: str) -> dict:
    link = _welcome(db, token)
    if not 10 <= len(password) <= 200:
        raise Refused(422, "weak_password", "Use at least 10 characters.")
    step, sealed = 0, None
    if link["role"] == "operator":
        if not link["totp_secret"]:
            raise Refused(409, "no_setup", "Reload this page and set up your authenticator app first.")
        sealed = link["totp_secret"]
        step = totp_match(unseal(sealed), code)
        if not step:
            raise Refused(422, "bad_code", "That authenticator code is incorrect. Try the next one.")
    db.execute("UPDATE accounts SET password_hash=%s, totp_secret=%s, totp_step=%s WHERE id=%s",
               (hash_secret(password), sealed, step, link["account_id"]))
    db.execute("DELETE FROM links WHERE account_id=%s", (link["account_id"],))
    db.execute("DELETE FROM sessions WHERE account_id=%s", (link["account_id"],))
    forgive(db, f"login-email:{link['email'].lower()}")
    audit(db, "password set", link["email"], account_id=link["account_id"])
    return link


# --- counter devices and staff -------------------------------------------------

def pair_link(db, shop_id: int, label: str) -> str:
    token = secrets.token_urlsafe(32)
    db.execute("""INSERT INTO links(token_hash, kind, shop_id, label, expires_at)
                  VALUES (%s, 'pair', %s, %s, now() + make_interval(mins => %s))""",
               (digest(token), shop_id, label, PAIR_MINUTES))
    return token


def cancel_pair_links(db, account_id: int, shop_id: int | None = None):
    """When someone loses access, so do the unused pairing links for their shops."""
    db.execute("""DELETE FROM links WHERE kind='pair' AND shop_id IN (
        SELECT shop_id FROM account_shops WHERE account_id=%s AND (%s::bigint IS NULL OR shop_id=%s))""",
               (account_id, shop_id, shop_id))


def pair(db, token: str) -> str:
    link = one(db, """DELETE FROM links WHERE token_hash=%s AND kind='pair' AND expires_at > now()
                      RETURNING shop_id, label""", (digest(token),))
    if not link:
        raise Refused(410, "link_used", "This pairing link has expired or was already used. Make a new one.")
    secret = secrets.token_urlsafe(32)
    db.execute("INSERT INTO devices(shop_id, label, token_hash) VALUES (%s,%s,%s)",
               (link["shop_id"], link["label"], digest(secret)))
    audit(db, "counter paired", link["label"], link["shop_id"])
    return secret


def device_for(db, token: str | None) -> dict:
    device = token and one(db, """SELECT d.id, d.label, d.shop_id FROM devices d
        WHERE d.token_hash=%s AND d.revoked_at IS NULL""", (digest(token),))
    if not device:
        raise Refused(401, "not_paired", "This device isn’t set up as a counter yet.")
    return device


def staff_for(db, device_token, staff_token) -> dict:
    """Who is at the counter. The shop always comes from the paired device."""
    device = device_for(db, device_token)
    who = staff_token and one(db, """SELECT p.id, p.name, p.shop_id FROM sessions s
        JOIN staff p ON p.id = s.staff_id
        WHERE s.token_hash=%s AND s.expires_at > now() AND s.device_id=%s
          AND p.active AND p.shop_id=%s""", (digest(staff_token), device["id"], device["shop_id"]))
    if not who:
        raise Refused(401, "staff_sign_in", "Enter your PIN to continue.")
    return {**who, "device_id": device["id"]}


def staff_login(device_token, staff_id: int, pin: str) -> tuple[str, int]:
    with tx() as db:
        device = device_for(db, device_token)
    throttle(f"pin:{device['id']}:{staff_id}", 5, 5)
    throttle(f"pin-device:{device['id']}", 25, 5)
    throttle(f"pin-day:{staff_id}", 30, 24 * 60, "Too many wrong PINs today. Ask the owner to set a new one.")
    with tx() as db:
        who = one(db, "SELECT * FROM staff WHERE id=%s AND shop_id=%s AND active",
                  (staff_id, device["shop_id"]))
        if not check_secret(pin, who["pin_hash"] if who else _NOBODY) or not who:
            raise Refused(401, "bad_pin", "That PIN is incorrect.")
        if not one(db, "SELECT 1 FROM staff WHERE id=%s AND pin_hash=%s AND active FOR SHARE",
                   (staff_id, who["pin_hash"])):
            raise Refused(401, "bad_pin", "That PIN is incorrect.")
        forgive(db, f"pin-day:{staff_id}", hits=1)  # Only wrong ones count toward the day.
        forgive(db, f"pin:{device['id']}:{staff_id}")
        forgive(db, f"pin-device:{device['id']}")
        sweep(db)
        return _session(db, "staff", staff_id=who["id"], device_id=device["id"])


def check_pin(pin: str) -> str:
    if not re.fullmatch(r"[0-9]{4,6}", pin):
        raise Refused(422, "bad_pin", "Use a PIN of 4 to 6 digits.")
    if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
        raise Refused(422, "weak_pin", "Choose a PIN that’s harder to guess.")
    return hash_secret(pin)


def staff_list(db, shop_id: int, active_only=False) -> list:
    return rows(db, "SELECT id, name, active FROM staff WHERE shop_id=%s AND (active OR NOT %s) "
                    "ORDER BY active DESC, lower(name), id", (shop_id, active_only))
