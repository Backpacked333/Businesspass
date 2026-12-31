"""Wallet routes: customers, Apple's phones, public pictures, operators and the schedule."""
import datetime as dt
import hmac
import logging
import os
import re
from email.utils import format_datetime, parsedate_to_datetime

from fastapi import Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from . import art, auth, config, courier, issuers, ledger, shops, wallet
from .db import Refused, one, rows, tx

log = logging.getLogger("tapt.wallet")
DEVICE = re.compile(r"[A-Za-z0-9._-]{1,100}")
PUSH_TOKEN = re.compile(r"[0-9A-Fa-f]{32,200}")
MOST_DEVICES = 20
LOOK_BACK = dt.timedelta(seconds=30)  # A slower transaction can commit an earlier time later.
FOREVER = {"Cache-Control": "public, max-age=31536000, s-maxage=31536000, immutable"}


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Empty(_Body):
    pass


class Which(_Body):
    shop: str | None = Field(None, max_length=40)


class Certificate(Which):
    file: str = Field(max_length=16_000)


class GoogleAccount(Which):
    issuer: str = Field(pattern=r"^\s*[0-9]{5,30}\s*$")
    file: str = Field(max_length=16_000)


class Switch(_Body):
    on: bool


class PushToken(BaseModel):  # Apple may add fields.
    pushToken: str = Field(max_length=200)


class Logs(BaseModel):
    logs: list[str] = Field(max_length=100)


def for_operator(db) -> dict:
    """The operator dashboard's Wallet section."""
    late = one(db, """SELECT count(*)::int AS n FROM wallet_passes WHERE due_at < now() - interval '15 minutes'
                      OR due_at > now() AND attempts > 1""")["n"]
    return {"shared": issuers.overview(db, None), "attention": issuers.attention(db), "late": late,
            "badges": wallet.BADGES, "schedule": bool(os.getenv("CRON_SECRET")) or config.dev()}


def for_shop(db, account: dict, shop: dict) -> dict:
    """The Wallet section of one shop's page."""
    result = {"on": shop["wallet"], "saved": wallet.saved(db, shop["id"]), "missing": wallet.missing(shop),
              "offered": wallet.offered(db, shop)}
    if account["role"] == "operator":
        result["own"] = issuers.overview(db, shop["id"])
    return result


def _seconds(moment: dt.datetime) -> dt.datetime:
    return moment.astimezone(dt.timezone.utc).replace(microsecond=0)


def add_routes(app, site, client_ip):
    # --- customers ---

    def member_of(db, request, slug) -> tuple[dict, dict]:
        shop = shops.by_slug(db, slug)
        return shop, ledger.find(db, shop["id"], request.cookies.get("rk_card", ""))

    def back_to_card(slug: str, error: Refused) -> RedirectResponse:
        """These are opened as pages, so a problem is shown on the card page instead of as raw data."""
        log.info("wallet not given: %s", error.code)
        return RedirectResponse(f"/s/{slug}?wallet={'busy' if error.status == 429 else 'sorry'}", 303)

    @app.get("/api/shops/{slug}/wallet/apple")
    def add_to_apple(request: Request, slug: str):
        try:
            auth.throttle(f"wallet:{client_ip(request)}", 60, 10)
            with tx() as db:
                shop, member = member_of(db, request, slug)
                entry, = wallet.load(db, "p.serial=%s", (wallet.issue(db, "apple", shop, member),))
                db.execute("UPDATE wallet_passes SET fetched_at=now() WHERE id=%s", (entry["id"],))
            made = wallet.apple_pass(entry, site(request))
        except Refused as error:
            return back_to_card(slug, error)
        return Response(made, media_type=wallet.APPLE_TYPE,
                        headers={"Content-Disposition": f'attachment; filename="{slug}.pkpass"'})

    @app.get("/api/shops/{slug}/wallet/google")
    def add_to_google(request: Request, slug: str):
        try:
            auth.throttle(f"wallet:{client_ip(request)}", 60, 10)
            with tx() as db:
                shop, member = member_of(db, request, slug)
                serial = wallet.issue(db, "google", shop, member)
            return RedirectResponse(courier.give_google(serial, site(request)), 303)
        except Refused as error:
            return back_to_card(slug, error)

    # --- pictures Google shows. They hold a progress count and nothing about a person. ---

    def pictured(slug: str):
        with tx() as db:
            shop = shops.by_slug(db, slug)
            if not shop["wallet"] and not one(db, "SELECT 1 FROM wallet_passes WHERE shop_id=%s LIMIT 1", (shop["id"],)):
                raise Refused(404, "no_picture", "No picture.")
            prizes = ledger.prizes(db, shop["id"])
        return shop, prizes, art.tag(shop, prizes)

    def picture(raw: bytes) -> Response:
        return Response(raw, media_type="image/png", headers=FOREVER)

    def moved(path: str) -> RedirectResponse:
        """An address from before the shop changed. Only one address per picture is ever drawn, so copies can be kept."""
        return RedirectResponse(path, 302, headers={"Cache-Control": "public, max-age=300, s-maxage=300"})

    @app.get("/wallet/logo/{slug}/{tag}.png")
    def picture_logo(slug: str, tag: str):
        shop, prizes, current = pictured(slug)
        if tag != current:
            return moved(f"/wallet/logo/{slug}/{current}.png")
        return picture(art.square(art.look(shop, prizes), bytes(shop["logo"]) if shop["logo"] else None, 660, .2))

    @app.get("/wallet/art/{slug}/{tag}/{filled}-{reached}.png")
    def picture_art(slug: str, tag: str, filled: int, reached: int):
        shop, prizes, current = pictured(slug)
        if (filled, reached) not in art.pairs(shop, prizes):
            raise Refused(404, "no_picture", "No picture.")
        if tag != current:
            return moved(f"/wallet/art/{slug}/{current}/{filled}-{reached}.png")
        return picture(art.strip(art.look(shop, prizes), filled, reached, art.HERO))

    # --- Apple's phones. The addresses, answers and codes below are fixed by Apple. ---

    def held(db, request, pass_type: str, serial: str) -> dict:
        """The pass this phone names, if it also knows the pass's token."""
        row = one(db, """SELECT p.*, i.identifier FROM wallet_passes p JOIN wallet_issuers i ON i.id = p.issuer_id
                         WHERE p.serial=%s AND p.platform='apple'""", (serial,))
        given = request.headers.get("authorization", "").removeprefix("ApplePass ")
        if not row or row["identifier"] != pass_type or not hmac.compare_digest(given.encode(), row["token"].encode()):
            raise Refused(401, "unauthorized", "Unknown pass.")
        return row

    phones = "/wallet/apple/v1/devices/{device}/registrations/{pass_type}"

    @app.post(phones + "/{serial}")
    def register(request: Request, device: str, pass_type: str, serial: str, data: PushToken):
        with tx() as db:
            row = held(db, request, pass_type, serial)
            if not DEVICE.fullmatch(device) or not PUSH_TOKEN.fullmatch(data.pushToken):
                raise Refused(400, "bad_device", "Unusable device details.")
            one(db, "SELECT 1 FROM wallet_passes WHERE id=%s FOR UPDATE", (row["id"],))
            # A phone's push token can change. Its newest one is right for every pass it holds.
            db.execute("""UPDATE wallet_devices SET push_token=%s WHERE device=%s AND push_token<>%s
                          AND pass_id IN (SELECT id FROM wallet_passes WHERE issuer_id=%s)""",
                       (data.pushToken, device, data.pushToken, row["issuer_id"]))
            new = one(db, """INSERT INTO wallet_devices(device, pass_id, push_token) VALUES (%s,%s,%s)
                             ON CONFLICT DO NOTHING RETURNING device""", (device, row["id"], data.pushToken))
            db.execute("""DELETE FROM wallet_devices WHERE pass_id=%s AND device NOT IN (
                SELECT device FROM wallet_devices WHERE pass_id=%s ORDER BY created_at DESC, device LIMIT %s)""",
                       (row["id"], row["id"], MOST_DEVICES))
            if new:  # A stamp may have landed between downloading the pass and this call.
                db.execute("""UPDATE wallet_passes SET due_at=now(), attempts=0
                              WHERE id=%s AND changed_at > coalesce(fetched_at, changed_at)""", (row["id"],))
        return JSONResponse({}, 201 if new else 200)

    @app.delete(phones + "/{serial}")
    def unregister(request: Request, device: str, pass_type: str, serial: str):
        with tx() as db:
            row = held(db, request, pass_type, serial)
            db.execute("DELETE FROM wallet_devices WHERE device=%s AND pass_id=%s", (device, row["id"]))
        return JSONResponse({})

    @app.get(phones)
    def changed(device: str, pass_type: str, passesUpdatedSince: str = ""):
        since = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        if re.fullmatch(r"[0-9]{1,17}", passesUpdatedSince):
            since = dt.datetime.fromtimestamp(min(int(passesUpdatedSince), 10**16) / 1e6, dt.timezone.utc) - LOOK_BACK
        with tx() as db:
            found = rows(db, """SELECT p.serial, p.changed_at FROM wallet_devices d JOIN wallet_passes p ON p.id = d.pass_id
                JOIN wallet_issuers i ON i.id = p.issuer_id WHERE d.device=%s AND i.identifier=%s AND p.changed_at > %s
                ORDER BY p.id LIMIT 500""", (device, pass_type, since))
        if not found:
            return Response(status_code=204)
        return {"serialNumbers": [row["serial"] for row in found],
                "lastUpdated": str(round(max(row["changed_at"] for row in found).timestamp() * 1e6))}

    @app.get("/wallet/apple/v1/passes/{pass_type}/{serial}")
    def latest(request: Request, pass_type: str, serial: str):
        with tx() as db:
            row = held(db, request, pass_type, serial)
            moment = _seconds(row["changed_at"])
            try:
                known = parsedate_to_datetime(request.headers.get("if-modified-since", ""))
            except (ValueError, TypeError):
                known = None
            if known and known.tzinfo and known >= moment:
                return Response(status_code=304)
            entry, = wallet.load(db, "p.id=%s", (row["id"],))
            moment = _seconds(entry["changed_at"])
            db.execute("UPDATE wallet_passes SET fetched_at=now() WHERE id=%s", (row["id"],))
        return Response(wallet.apple_pass(entry, site(request)), media_type=wallet.APPLE_TYPE,
                        headers={"Last-Modified": format_datetime(moment, usegmt=True)})

    @app.post("/wallet/apple/v1/log")
    def phone_log(data: Logs):
        for line in data.logs[:5]:
            log.warning("a phone reported: %s", "".join(c if c.isprintable() else " " for c in line[:300]))
        return JSONResponse({})

    # --- sending ---

    @app.post("/api/counter/send")
    def send_from_counter(request: Request, _data: Empty):
        """The counter asks for this after a stamp and doesn't wait for the answer."""
        with tx() as db:
            auth.staff_for(db, request.cookies.get("rk_device"), request.cookies.get("rk_staff"))
        return {"sent": courier.send_due(site(request), 8)}

    @app.post("/api/manage/{slug}/send")
    def send_from_shop(request: Request, slug: str, _data: Empty):
        with tx() as db:
            auth.require_shop(db, request.cookies.get("rk_account"), slug)
        return {"sent": courier.send_due(site(request), 8)}

    @app.get("/api/cron/wallet")
    def send_on_schedule(request: Request):
        """Every minute, for anything the pages didn't get sent."""
        secret = os.getenv("CRON_SECRET", "")
        if len(secret) < 16 or not hmac.compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {secret}".encode()):
            raise Refused(401, "unauthorized", "Not allowed.")
        return {"sent": courier.send_due(site(request), 15)}

    # --- operators ---

    def chosen(db, request, slug: str | None) -> tuple[dict, int | None]:
        """The operator, and the shop this connection is for. None means every shop."""
        account = auth.require_operator(db, request.cookies.get("rk_account"))
        return account, shops.by_slug(db, slug)["id"] if slug else None

    @app.post("/api/admin/wallet/apple/request")
    def apple_request(request: Request, data: Which):
        with tx() as db:
            account, shop_id = chosen(db, request, data.shop)
            text = issuers.apple_request(db, shop_id)
            auth.audit(db, "wallet request made", "apple", shop_id, account["id"])
        return {"name": f"{data.shop or 'wallet'}.certSigningRequest", "file": text}

    @app.post("/api/admin/wallet/apple/certificate")
    def apple_certificate(request: Request, data: Certificate):
        with tx() as db:
            account, shop_id = chosen(db, request, data.shop)
            issuers.apple_certificate(db, shop_id, issuers.decode_file(data.file))
            auth.audit(db, "wallet connected", "apple", shop_id, account["id"])
            return issuers.overview(db, shop_id)["apple"]

    @app.post("/api/admin/wallet/google")
    def google_connect(request: Request, data: GoogleAccount):
        with tx() as db:
            account, shop_id = chosen(db, request, data.shop)
        sealed, signer = issuers.google_account(data.file)
        courier.check_google(signer, data.issuer.strip())
        with tx() as db:
            issuers.save_google(db, shop_id, data.issuer.strip(), sealed)
            auth.audit(db, "wallet connected", "google", shop_id, account["id"])
            return issuers.overview(db, shop_id)["google"]

    @app.post("/api/admin/shops/{slug}/wallet")
    def switch(request: Request, slug: str, data: Switch):
        with tx() as db:
            account, shop_id = chosen(db, request, slug)
            db.execute("UPDATE shops SET wallet=%s WHERE id=%s", (data.on, shop_id))
            auth.audit(db, f"wallet {'on' if data.on else 'off'}", "", shop_id, account["id"])
        return {"on": data.on}
