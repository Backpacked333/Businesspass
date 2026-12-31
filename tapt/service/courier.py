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
import re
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
BATCH, TRIES = 40, 12
LIMIT, LEASE = 10, 60  # Seconds one batch may take, and how long it holds its passes if it dies.
CHECK_SAVED = 600  # Seconds until we ask Google whether a new card was saved.
FIRST_WAIT, LONGEST_WAIT = 30, 6 * 3600
LIMITS = httpx.Limits(max_connections=8)
TIMEOUT = httpx.Timeout(10, connect=5)
_tokens = {}  # Google's access tokens, by service account.


class Trouble(Exception):
    """A send that didn't work. `ours` means the connection itself needs an operator."""

    def __init__(self, reason: str, ours: bool = False, gone: list | None = None):
        super().__init__(reason)
        self.ours, self.gone = ours, gone or []


def _trouble(error: Exception) -> Trouble:
    if isinstance(error, Trouble):
        return error
    if isinstance(error, Refused):
        return Trouble(error.detail, ours=error.code == "key_closed")
    if re.search(r"ALERT_(BAD_|UNSUPPORTED_)?CERTIFICATE|ALERT_UNKNOWN_CA|ALERT_ACCESS_DENIED", str(error)):
        return Trouble("Apple refused the certificate", ours=True)
    return Trouble(f"{type(error).__name__}: {error}"[:200])


# --- the queue -------------------------------------------------------------------
# One sender holds a pass at a time, until `busy_until`. A change that arrives meanwhile moves `due_at`,
# so whoever holds the pass sees it's due once more and sends it again.

def send_due(site: str, seconds: float) -> int:
    """Start batches for this many seconds. Returns how many passes were brought up to date.

    The last batch may run for LIMIT longer. Together they must stay under the 30 seconds vercel.json allows.
    """
    sent, stop = 0, time.monotonic() + seconds
    while time.monotonic() < stop:
        with tx() as db:
            entries = _claim(db)
        if not entries:
            break
        results = asyncio.run(_send(entries, site))
        sent += sum(not isinstance(result, Trouble) for result in results.values())
    return sent


_FREE = "(p.busy_until IS NULL OR p.busy_until <= now())"


def _claim(db, serial: str = "") -> list[dict]:
    """Take whatever is due, or one pass its owner is waiting for."""
    # Senders that were cut off never reported back, so their tries are counted here.
    db.execute(f"""UPDATE wallet_passes SET due_at = NULL WHERE id IN (SELECT p.id FROM wallet_passes p
        WHERE p.due_at <= now() AND p.attempts >= %s AND {_FREE} ORDER BY p.id FOR UPDATE SKIP LOCKED)""", (TRIES,))
    claimed = db.execute(f"""UPDATE wallet_passes SET busy_until = now() + make_interval(secs => %(lease)s),
            attempts = attempts + (%(serial)s = '')::int
        WHERE id IN (SELECT p.id FROM wallet_passes p JOIN wallet_issuers i ON i.id = p.issuer_id
            WHERE CASE WHEN %(serial)s = '' THEN p.due_at <= now() ELSE p.serial = %(serial)s END AND {_FREE}
              AND i.sealed_key IS NOT NULL AND (i.expires_at IS NULL OR i.expires_at > now())
            ORDER BY p.due_at LIMIT %(batch)s FOR UPDATE OF p SKIP LOCKED) RETURNING id""",
        {"lease": LEASE, "serial": serial, "batch": BATCH}).fetchall()
    entries = wallet.load(db, "p.id = ANY(%s)", ([row["id"] for row in claimed],))
    for entry in entries:
        entry["devices"] = [row["push_token"] for row in db.execute(
            "SELECT DISTINCT push_token FROM wallet_devices WHERE pass_id=%s", (entry["id"],))]
        found = one(db, "SELECT sent FROM wallet_classes WHERE shop_id=%s AND issuer_id=%s", (entry["shop_id"], entry["issuer_id"]))
        entry["class_sent"] = found["sent"] if found else ""
    return entries


def _settle(db, entry: dict, wait: float | None, result: dict | None = None):
    """Let go of a pass. `wait` is how long until it's due again, if nothing happened to it meanwhile."""
    result = result or {}
    db.execute("""UPDATE wallet_passes SET
            due_at = CASE WHEN busy_until IS DISTINCT FROM %(lease)s THEN now()  -- We were too slow, so check once more.
                          WHEN version <> %(version)s OR due_at IS DISTINCT FROM %(due)s THEN due_at
                          ELSE now() + make_interval(secs => %(wait)s) END,
            busy_until = CASE WHEN busy_until = %(lease)s THEN NULL ELSE busy_until END,
            attempts = CASE WHEN %(done)s THEN 0 ELSE attempts END, saved = %(saved)s, told = %(told)s
        WHERE id = %(id)s""",
        {"lease": entry["busy_until"], "version": entry["version"], "due": entry["due_at"], "wait": wait, "done": bool(result),
         "saved": result.get("saved", entry["saved"]), "told": result.get("told", entry["told"]), "id": entry["id"]})


def _finish(entries: list[dict], results: dict, giving: bool = False):
    """Record how one connection's passes went."""
    with tx() as db:
        for entry in entries:  # Already in id order, as every other writer locks them.
            result = results[entry["id"]]
            gone = result.gone if isinstance(result, Trouble) else result.get("gone")
            if gone:
                db.execute("DELETE FROM wallet_devices WHERE pass_id=%s AND push_token = ANY(%s)", (entry["id"], gone))
            if not isinstance(result, Trouble):
                _settle(db, entry, CHECK_SAVED if giving and not result["saved"] else None, {"done": True, **result})
                continue
            log.warning("wallet send failed: pass %s, try %s, %s", entry["id"], entry["attempts"], result)
            if giving:  # Nobody has this card yet, so there's nothing to keep trying for.
                db.execute("UPDATE wallet_passes SET busy_until=NULL WHERE id=%s AND busy_until=%s", (entry["id"], entry["busy_until"]))
            else:
                _settle(db, entry, None if entry["attempts"] >= TRIES else min(LONGEST_WAIT, FIRST_WAIT * 2 ** (entry["attempts"] - 1)))
    # In a transaction of its own: connecting locks the issuer first and its passes second.
    issuer = entries[0]["issuer"]
    ours = next((str(result)[:200] for result in results.values() if isinstance(result, Trouble) and result.ours), None)
    accepted = any(not isinstance(result, Trouble) and result.get("accepted") for result in results.values())
    if ours or accepted and issuer["problem"]:
        with tx() as db:  # Not if it was connected again while we were sending.
            db.execute("UPDATE wallet_issuers SET problem=%s WHERE id=%s AND sealed_key=%s AND certificate IS NOT DISTINCT FROM %s",
                       (ours or "", issuer["id"], issuer["sealed_key"], issuer["certificate"]))


async def _send(entries: list[dict], site: str, giving: bool = False) -> dict:
    """A result or a Trouble for every entry. Each connection is recorded as soon as it's done, so one can't hold up another."""
    groups = {}
    for entry in entries:
        groups.setdefault(entry["issuer_id"], []).append(entry)

    async def run(group) -> dict:
        results, trouble = {}, Trouble("ran out of time")
        try:
            async with asyncio.timeout(LIMIT):
                await (_apple if group[0]["platform"] == "apple" else _google)(group, site, results)
        except TimeoutError:
            pass
        except Exception as error:
            trouble = _trouble(error)
        results = {entry["id"]: results.get(entry["id"], trouble) for entry in group}
        _finish(group, results, giving)
        return results

    return {key: result for part in await asyncio.gather(*map(run, groups.values())) for key, result in part.items()}


async def _each(entries: list[dict], work, results: dict):
    async def one_of(entry):
        try:
            results[entry["id"]] = await work(entry)
        except (Trouble, httpx.HTTPError) as error:
            results[entry["id"]] = _trouble(error)

    await asyncio.gather(*map(one_of, entries))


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


async def _apple(entries: list[dict], _site: str, results: dict):
    results.update({entry["id"]: {} for entry in entries if not entry["devices"]})  # Nobody to tell.
    entries = [entry for entry in entries if entry["devices"]]
    if not entries:
        return
    issuer = entries[0]["issuer"]
    headers = {"apns-topic": issuer["identifier"], "apns-push-type": "background", "apns-priority": "5"}
    async with httpx.AsyncClient(http2=True, verify=_identity(issuers.apple(issuer)), timeout=TIMEOUT,
                                 limits=httpx.Limits(max_connections=1), trust_env=False) as client:
        async def push(entry):
            gone, trouble = [], None
            for token in entry["devices"]:  # One bad phone mustn't stop the customer's others.
                try:
                    if await _push(client, token, headers):
                        gone.append(token)
                except (Trouble, httpx.HTTPError) as error:
                    trouble = trouble or _trouble(error)
            if trouble:
                raise Trouble(str(trouble), trouble.ours, gone)
            return {"gone": gone, "accepted": True}

        await _each(entries, push, results)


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


async def _google(entries: list[dict], site: str, results: dict):
    signer = issuers.google(entries[0]["issuer"])
    async with httpx.AsyncClient(timeout=TIMEOUT, limits=LIMITS, trust_env=False) as client:
        access = await _access(client, signer)
        looks = {entry["shop_id"]: entry for entry in entries}  # The class comes first: a card can't exist without it.
        ready = dict(zip(looks, await asyncio.gather(*(_class(client, access, entry, site) for entry in looks.values()))))

        async def put(entry):
            if isinstance(ready.get(entry["shop_id"]), Trouble):
                raise ready[entry["shop_id"]]
            made = await _put(client, access, "loyaltyObject", wallet.google_object(entry, site))
            line = wallet.status(entry)[1]
            if entry["told"] and entry["told"] != line and not entry["quiet"]:
                await _tell(client, access, entry, line)
            return {"saved": bool(made.get("hasUsers")), "told": line, "accepted": True}

        await _each(entries, put, results)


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
    for _ in range(12):
        with tx() as db:
            entries = _claim(db, serial)
            if not entries:
                entry, = wallet.load(db, "p.serial=%s", (serial,))
        if entries:
            entry, = entries
            if isinstance(asyncio.run(_send(entries, site, giving=True))[entry["id"]], Trouble):
                break
            return wallet.google_link(entry)
        if entry["told"]:  # Google has the card, and another sender is updating it right now.
            return wallet.google_link(entry)
        time.sleep(.25)
    raise Refused(502, "wallet_down", "Google Wallet didn’t answer. Try again in a minute.")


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
