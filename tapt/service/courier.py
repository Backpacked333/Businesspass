"""Sends due Wallet updates to Apple and Google.

A row is claimed by moving its `due_at` a minute ahead, so nothing is locked
while on the network and a sender that dies loses nothing. If the card changed
meanwhile its version won't match, and it stays due.
"""
import asyncio
import hashlib
import json
import logging
import os
import secrets
import ssl
import tempfile
import time

import httpx
import jwt
from cryptography.hazmat.primitives import serialization

from . import issuers, wallet
from .db import Refused, one, tx

log = logging.getLogger("tapt.wallet")
APNS = "https://api.push.apple.com"
GOOGLE = "https://walletobjects.googleapis.com/walletobjects/v1"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/wallet_object.issuer"
BATCH, LEASE, TRIES = 60, 60, 12
FIRST_WAIT, LONGEST_WAIT = 30, 6 * 3600
LIMITS = httpx.Limits(max_connections=8)
TIMEOUT = httpx.Timeout(10, connect=5)
_tokens = {}  # Google's access tokens, by service account.


class Trouble(Exception):
    """A send that didn't work. `ours` means the connection itself needs an operator."""

    def __init__(self, reason: str, ours: bool = False):
        super().__init__(reason)
        self.ours = ours


def _trouble(error: Exception) -> Trouble:
    return error if isinstance(error, Trouble) else Trouble(f"{type(error).__name__}: {error}"[:200])


# --- the queue -------------------------------------------------------------------

def send_due(site: str, seconds: float = 20) -> int:
    """Send until nothing is due or time is short. Returns how many passes were brought up to date."""
    sent, stop = 0, time.monotonic() + seconds
    while time.monotonic() < stop:
        with tx() as db:
            entries = _claim(db)
        if not entries:
            break
        results = asyncio.run(_send(entries, site))
        with tx() as db:
            for entry in entries:  # Already in id order, as every other writer locks them.
                _finish(db, entry, results[entry["id"]])
        sent += sum(not isinstance(result, Trouble) for result in results.values())
    return sent


def _claim(db) -> list[dict]:
    claimed = db.execute("""UPDATE wallet_passes SET due_at = now() + make_interval(secs => %s), attempts = attempts + 1
        WHERE id IN (SELECT p.id FROM wallet_passes p JOIN wallet_issuers i ON i.id = p.issuer_id
            WHERE p.due_at <= now() AND i.sealed_key IS NOT NULL AND (i.expires_at IS NULL OR i.expires_at > now())
            ORDER BY p.due_at LIMIT %s FOR UPDATE OF p SKIP LOCKED) RETURNING id, due_at""", (LEASE, BATCH)).fetchall()
    entries = wallet.load(db, "p.id = ANY(%s)", ([row["id"] for row in claimed],))
    leases = {row["id"]: row["due_at"] for row in claimed}
    for entry in entries:
        entry["lease"] = leases[entry["id"]]
        entry["devices"] = [row["push_token"] for row in db.execute(
            "SELECT DISTINCT push_token FROM wallet_devices WHERE pass_id=%s", (entry["id"],))]
        entry["class_sent"] = _class_sent(db, entry)
    return entries


def _class_sent(db, entry: dict) -> str:
    found = one(db, "SELECT sent FROM wallet_classes WHERE shop_id=%s AND issuer_id=%s", (entry["shop_id"], entry["issuer_id"]))
    return found["sent"] if found else ""


# Two senders can overlap: one slow with an old balance, one with the newest. Whichever finishes, the pass is only
# settled if nothing changed since this sender claimed it and no older send ended meanwhile. Otherwise it goes again.
_SETTLED = "version = %(version)s AND due_at = %(lease)s"


def _finish(db, entry: dict, result):
    known = {name: entry[name] for name in ("id", "version", "lease")}
    if isinstance(result, Trouble):
        wait = min(LONGEST_WAIT, FIRST_WAIT * 2 ** (entry["attempts"] - 1))
        db.execute(f"""UPDATE wallet_passes SET due_at = CASE WHEN NOT ({_SETTLED}) THEN now()
                       WHEN %(stop)s THEN NULL ELSE now() + make_interval(secs => %(wait)s) END WHERE id = %(id)s""",
                   known | {"stop": entry["attempts"] >= TRIES, "wait": wait})
        log.warning("wallet send failed: pass %s, try %s, %s", entry["id"], entry["attempts"], result)
        if result.ours:
            db.execute("UPDATE wallet_issuers SET problem=%s WHERE id=%s", (str(result)[:200], entry["issuer_id"]))
        return
    db.execute(f"""UPDATE wallet_passes SET due_at = CASE WHEN {_SETTLED} THEN NULL ELSE now() END, attempts = 0,
                   saved = %(saved)s, told = %(told)s WHERE id = %(id)s""",
               known | {"saved": result.get("saved", entry["saved"]), "told": result.get("told", entry["told"])})
    if result.get("gone"):
        db.execute("DELETE FROM wallet_devices WHERE pass_id=%s AND push_token = ANY(%s)", (entry["id"], result["gone"]))
    if entry["issuer"]["problem"]:
        db.execute("UPDATE wallet_issuers SET problem='' WHERE id=%s", (entry["issuer_id"],))


async def _send(entries: list[dict], site: str) -> dict:
    """A result or a Trouble for every entry."""
    groups = {}
    for entry in entries:
        groups.setdefault(entry["issuer_id"], []).append(entry)

    async def run(group):
        try:
            return await (_apple if group[0]["platform"] == "apple" else _google)(group, site)
        except Exception as error:
            return {entry["id"]: _trouble(error) for entry in group}

    return {key: result for part in await asyncio.gather(*map(run, groups.values())) for key, result in part.items()}


async def _each(entries: list[dict], work) -> dict:
    async def one_of(entry):
        try:
            return entry["id"], await work(entry)
        except Trouble as trouble:
            return entry["id"], trouble
        except httpx.HTTPError as error:
            return entry["id"], _trouble(error)

    return dict(await asyncio.gather(*map(one_of, entries)))


# --- Apple -----------------------------------------------------------------------

def trust() -> ssl.SSLContext:
    return ssl.create_default_context()


def _identity(signer: issuers.Apple) -> ssl.SSLContext:
    """The same certificate that signs a pass must identify us to the push service."""
    context, password = trust(), secrets.token_urlsafe(24).encode()
    with tempfile.TemporaryDirectory() as folder:  # Python only loads these from files.
        path = os.path.join(folder, "identity.pem")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(signer.certificate.public_bytes(serialization.Encoding.PEM))
            file.write(signer.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.BestAvailableEncryption(password)))
        context.load_cert_chain(path, password=password)
    return context


async def _apple(entries: list[dict], _site: str) -> dict:
    if not any(entry["devices"] for entry in entries):
        return {entry["id"]: {} for entry in entries}
    issuer = entries[0]["issuer"]
    headers = {"apns-topic": issuer["identifier"], "apns-push-type": "background", "apns-priority": "5"}
    async with httpx.AsyncClient(http2=True, verify=_identity(issuers.apple(issuer)), timeout=TIMEOUT,
                                 limits=httpx.Limits(max_connections=1), trust_env=False) as client:
        async def push(entry):
            gone = [token for token in entry["devices"] if await _push(client, token, headers)]
            return {"gone": gone}

        return await _each(entries, push)


async def _push(client, token: str, headers: dict) -> bool:
    """Tell one phone to look again. The push is empty. Returns whether the phone no longer has the pass."""
    response = await client.post(f"{APNS}/3/device/{token}", json={}, headers=headers)
    if response.status_code == 200:
        return False
    try:
        reason = str(response.json().get("reason", ""))
    except (ValueError, AttributeError):
        reason = ""
    if response.status_code == 410 or reason in ("BadDeviceToken", "DeviceTokenNotForTopic", "Unregistered"):
        return True
    refused = response.status_code == 403 or "Topic" in reason
    raise Trouble(f"Apple answered {response.status_code} {reason}".strip(), ours=refused)


# --- Google ----------------------------------------------------------------------

async def _access(client, signer: issuers.Google) -> str:
    held = _tokens.get(signer.email)
    if held and held[1] > time.time() + 60:
        return held[0]
    now = int(time.time())
    assertion = jwt.encode({"iss": signer.email, "scope": SCOPE, "aud": GOOGLE_TOKEN, "iat": now, "exp": now + 3600},
                           signer.key, algorithm="RS256")
    response = await client.post(GOOGLE_TOKEN, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                                     "assertion": assertion})
    if response.status_code != 200:
        raise Trouble(f"Google sign-in answered {response.status_code}", ours=400 <= response.status_code < 500)
    data = response.json()
    _tokens[signer.email] = (data["access_token"], now + int(data.get("expires_in", 3600)))
    return data["access_token"]


async def _call(client, access: str, method: str, path: str, body: dict | None = None) -> httpx.Response:
    return await client.request(method, f"{GOOGLE}/{path}", json=body, headers={"Authorization": f"Bearer {access}"})


async def _put(client, access: str, kind: str, body: dict) -> dict:
    """Replace a class or object, or create it the first time."""
    response = await _call(client, access, "PUT", f"{kind}/{body['id']}", body)
    if response.status_code == 404:
        response = await _call(client, access, "POST", kind, body)
        if response.status_code == 409:  # Another sender created it a moment ago.
            response = await _call(client, access, "PUT", f"{kind}/{body['id']}", body)
    if response.status_code != 200:
        if response.status_code == 401:
            _tokens.clear()
        raise Trouble(f"Google answered {response.status_code} for a {kind.removeprefix('loyalty').lower()}",
                      ours=response.status_code in (401, 403))
    return response.json()


async def _google(entries: list[dict], site: str) -> dict:
    signer = issuers.google(entries[0]["issuer"])
    async with httpx.AsyncClient(timeout=TIMEOUT, limits=LIMITS, trust_env=False) as client:
        access = await _access(client, signer)
        ready = {}
        for entry in entries:  # The class comes first: a card can't exist without it.
            if entry["shop_id"] not in ready:
                ready[entry["shop_id"]] = await _class(client, access, entry, site)

        async def put(entry):
            if isinstance(ready.get(entry["shop_id"]), Trouble):
                raise ready[entry["shop_id"]]
            made = await _put(client, access, "loyaltyObject", wallet.google_object(entry, site))
            line = wallet.status(entry)[1]
            if entry["told"] and entry["told"] != line and not entry["quiet"]:
                await _tell(client, access, entry, line)
            return {"saved": bool(made.get("hasUsers")), "told": line}

        return await _each(entries, put)


async def _class(client, access: str, entry: dict, site: str) -> Trouble | None:
    body = wallet.google_class(entry, site)
    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:32]
    if entry["class_sent"] == fingerprint:
        return None
    try:
        await _put(client, access, "loyaltyClass", body)
    except (Trouble, httpx.HTTPError) as error:
        return _trouble(error)
    with tx() as db:
        db.execute("""INSERT INTO wallet_classes(shop_id, issuer_id, sent) VALUES (%s,%s,%s)
                      ON CONFLICT (shop_id, issuer_id) DO UPDATE SET sent=excluded.sent""",
                   (entry["shop_id"], entry["issuer_id"], fingerprint))
    return None


async def _tell(client, access: str, entry: dict, line: str):
    """Google allows three alerts a day for each card. The card itself is already right, so a refusal is fine."""
    message = {"id": f"v{entry['version']}", "header": entry["shop"]["name"], "body": line, "messageType": "TEXT_AND_NOTIFY"}
    try:
        await _call(client, access, "POST", f"loyaltyObject/{wallet.object_id(entry)}/addMessage", {"message": message})
    except httpx.HTTPError:
        pass


def give_google(serial: str, site: str) -> str:
    """Create or refresh one card at Google while its owner waits, then return the save page."""
    with tx() as db:
        entry, = wallet.load(db, "p.serial=%s", (serial,))
        entry["class_sent"] = _class_sent(db, entry)
    result = asyncio.run(_send([entry], site))[entry["id"]]
    with tx() as db:
        if isinstance(result, Trouble):
            if result.ours:
                db.execute("UPDATE wallet_issuers SET problem=%s WHERE id=%s", (str(result)[:200], entry["issuer_id"]))
            log.warning("wallet issue failed: %s", result)
        else:
            db.execute(f"""UPDATE wallet_passes SET saved=%s, told=%s,
                           due_at = CASE WHEN version<>%s THEN now()
                               ELSE coalesce(due_at, now() + interval '{wallet.CHECK_SAVED}') END WHERE id=%s""",
                       (result["saved"], result["told"], entry["version"], entry["id"]))
    if isinstance(result, Trouble):
        raise Refused(502, "wallet_down", "Google Wallet didn’t answer. Try again in a minute.")
    return wallet.google_link(entry)


def check_google(signer: issuers.Google, identifier: str):
    """Prove a new connection works before keeping it."""
    async def check():
        async with httpx.AsyncClient(timeout=TIMEOUT, trust_env=False) as client:
            _tokens.pop(signer.email, None)
            access = await _access(client, signer)
            return await client.get(f"{GOOGLE}/loyaltyClass", params={"issuerId": identifier, "maxResults": 1},
                                    headers={"Authorization": f"Bearer {access}"})

    try:
        code = asyncio.run(check()).status_code
    except Trouble:
        raise Refused(422, "bad_account", "Google didn’t accept that key. Make a new one in Google Cloud.") from None
    except httpx.HTTPError:
        raise Refused(502, "wallet_down", "Google didn’t answer. Try again in a minute.") from None
    if code != 200:
        raise Refused(422, "bad_account", "Google accepted the key but not this issuer ID. In the Google Pay and Wallet Console, "
                      "give the service account access and turn on the Google Wallet API.")
