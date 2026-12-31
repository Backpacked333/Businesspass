"""HTTP routes. Rules live in the other modules; this one checks input and access."""
import ipaddress
import logging
import os
from html import escape
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import DataError
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import auth, config, leads, ledger, outbox, reports, shops, sign, wallet, wallet_web
from .db import Refused, Unavailable, current, one, rows, tx

log = logging.getLogger("tapt")
CARD_DAYS = 400
DEVICE_DAYS = 400
MAX_JSON = 32 * 1024
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
       "font-src 'self'; manifest-src 'self'; connect-src 'self'; media-src 'self' blob:; form-action 'self'; base-uri 'none'; "
       "frame-ancestors 'none'")


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


Key = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")


class Empty(Body):
    pass


class Join(Body):
    name: str = Field("", max_length=60)
    email: str = Field("", max_length=254)
    marketing: bool = False
    key: str | None = Field(None, pattern=r"^[A-Za-z0-9-]{32,64}$")


class Code(Body):
    code: str = Field(max_length=40)


class Token(Body):
    token: str = Field(max_length=100)


class Finish(Token):
    password: str = Field(max_length=200)
    code: str = Field("", max_length=12)


class Login(Body):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    code: str = Field("", max_length=12)


class Pin(Body):
    staff_id: int = Field(ge=1, le=2**62)
    pin: str = Field(max_length=6)


class Stamp(Code):
    key: str = Key
    receipt: str = Field("", max_length=64)
    amount: str = Field("", max_length=12)
    override: bool = False
    scanned: bool = False


class Redeem(Code):
    key: str = Key
    receipt: str = Field("", max_length=64)
    prize_id: int | None = Field(None, ge=1, le=2**62)
    cost: int | None = Field(None, ge=1, le=100_000)


class Undo(Body):
    event_id: int = Field(ge=1, le=2**62)
    key: str = Key


class Email(Body):
    email: str = Field(max_length=254)


class Find(Body):
    who: str = Field("", max_length=254)
    group: Literal["all", "regular", "starting", "away", "ready"] = "all"
    page: int = Field(0, ge=0, le=10_000)


class Replace(Body):
    member_id: int = Field(ge=1, le=2**62)
    key: str = Key


class Prize(Body):
    id: int | None = Field(None, ge=1, le=2**62)
    name: str = Field(min_length=1, max_length=60)
    cost: int = Field(ge=1, le=100_000)


Scene = Literal["solid", "fade", "aurora", "silk", "halo"]
Glass = Literal["clear", "frost", "color"]
Shape = Literal["round", "square"]


class Settings(Body):
    name: str | None = Field(None, max_length=60)
    kind: Literal["punch", "points"] | None = None
    goal: int | None = Field(None, ge=2, le=20)
    points_per_dollar: int | None = Field(None, ge=1, le=100)
    prizes: list[Prize] | None = Field(None, max_length=10)
    reward: str | None = Field(None, max_length=60)
    scene: Scene | None = None
    seed: int | None = Field(None, ge=0, le=99)
    color: str | None = Field(None, max_length=7)
    color2: str | None = Field(None, max_length=7)
    color3: str | None = Field(None, max_length=7)
    glass: Glass | None = None
    accent: str | None = Field(None, max_length=7)
    shape: Shape | None = None
    mark: str | None = Field(None, max_length=20)
    timezone: str | None = Field(None, max_length=64)
    address: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=30)
    contact_email: str | None = Field(None, max_length=254)
    location: str | None = Field(None, max_length=60)
    wait_minutes: int | None = Field(None, ge=0, le=1440)
    require_receipt: bool | None = None
    menu_url: str | None = Field(None, max_length=300)
    review_url: str | None = Field(None, max_length=300)
    instagram_url: str | None = Field(None, max_length=300)
    link_label: str | None = Field(None, max_length=30)
    link_url: str | None = Field(None, max_length=300)

    def given(self) -> dict:
        return {k: v for k, v in self.model_dump(exclude={"slug"}).items() if v is not None}


class NewShop(Settings):
    slug: str = Field(max_length=40)
    name: str = Field(max_length=60)


class Lead(Body):
    contact: str = Field(max_length=254)
    name: str = Field(max_length=60)
    reward: str = Field(max_length=60)
    goal: int = Field(ge=2, le=20)
    scene: Scene
    seed: int = Field(ge=0, le=99)
    color: str = Field(max_length=7)
    color2: str = Field(max_length=7)
    color3: str = Field(max_length=7)
    glass: Glass
    accent: str = Field(max_length=7)
    shape: Shape
    mark: str = Field(max_length=20)


class Status(Body):
    status: Literal["active", "paused"]


class Access(Body):
    allowed: bool


class Person(Body):
    email: str = Field(max_length=254)
    name: str = Field("", max_length=60)


class Owner(Person):
    confirmed: bool = False


class NewStaff(Body):
    name: str = Field(max_length=40)
    pin: str = Field(max_length=6)


class EditStaff(Body):
    pin: str | None = Field(None, max_length=6)
    active: bool | None = None


class Label(Body):
    label: str = Field(max_length=40)


def client_ip(request: Request) -> str:
    # Vercel sets x-real-ip itself, so a visitor can't choose it. Anywhere else
    # the header is untrusted and the socket address is used.
    if os.getenv("VERCEL"):
        address = request.headers.get("x-real-ip", "unknown")
    else:
        address = request.client.host if request.client else "unknown"
    try:
        if ipaddress.ip_address(address).version == 6:  # One household or phone holds a whole /64.
            return str(ipaddress.ip_network(f"{address}/64", strict=False))
    except ValueError:
        pass
    return address


def base_url(request: Request) -> str:
    return config.public_url() or str(request.base_url).rstrip("/")


def give_cookie(response: Response, name: str, value: str, seconds: int, path: str = "/", samesite="strict"):
    response.set_cookie(name, value, max_age=seconds, httponly=True, secure=not config.dev(),
                        samesite=samesite, path=path)


def drop_cookie(response: Response, name: str, path: str = "/"):
    response.delete_cookie(name, path=path, httponly=True, secure=not config.dev(), samesite="strict")


def same_origin(request: Request) -> bool:
    """Browsers always send Origin or Sec-Fetch-Site with these requests."""
    origin = request.headers.get("origin")
    if origin:
        try:
            parts = urlsplit(origin)
        except ValueError:
            return False
        return (parts.netloc.lower() == request.headers.get("host", "").lower()
                and (parts.scheme == "https" or config.dev()))
    return request.headers.get("sec-fetch-site") == "same-origin"


def create_app() -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=config.ROOT / "static"), name="static")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method not in ("GET", "HEAD"):
            size = request.headers.get("content-length", "")
            is_logo = request.url.path.endswith("/logo")
            kind = request.headers.get("content-type", "").split(";")[0].strip()
            from_phone = request.url.path.startswith("/wallet/apple/")  # Not a browser: it has a token and no cookies.
            if from_phone and request.method == "DELETE":
                response = await call_next(request)
            elif not from_phone and not same_origin(request):
                response = JSONResponse({"code": "origin", "detail": "Open this page directly and try again."}, 403)
            elif not size.isdigit() or int(size) > (shops.LOGO_BYTES if is_logo else MAX_JSON):
                response = JSONResponse({"code": "too_big", "detail": "Use an image up to 2 MB." if is_logo
                                         else "That request is too large."}, 413)
            elif not is_logo and kind != "application/json":
                response = JSONResponse({"code": "json", "detail": "Send JSON."}, 415)
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)
        headers = response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        headers["Referrer-Policy"] = "no-referrer"
        headers["X-Frame-Options"] = "DENY"
        headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=(self)"
        headers["Content-Security-Policy"] = CSP
        if not config.dev():
            headers["Strict-Transport-Security"] = "max-age=31536000"
        headers.setdefault("Cache-Control", "no-cache" if request.url.path.startswith("/static/") else "no-store")
        return response

    @app.exception_handler(Refused)
    async def refused(_request, error: Refused):
        return JSONResponse({"code": error.code, "detail": error.detail, **error.extra}, error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request, _error):
        return JSONResponse({"code": "invalid", "detail": "Check the highlighted details and try again."}, 422)

    @app.exception_handler(DataError)
    async def unusable(_request, error):
        log.warning("refused unusable text: %s", type(error).__name__)
        return JSONResponse({"code": "invalid", "detail": "Check the highlighted details and try again."}, 422)

    @app.exception_handler(Unavailable)
    async def unavailable(_request, error):
        log.error("database unavailable: %s", type(error).__name__)
        return JSONResponse({"code": "unavailable", "detail": "The service is briefly unavailable. Try again."}, 503)

    # --- pages ---

    def page(name, **words):
        text = (config.ROOT / "pages" / f"{name}.html").read_text(encoding="utf-8")
        for key, value in {"product": config.product(), **words}.items():
            text = text.replace("{{%s}}" % key, escape(value))
        return HTMLResponse(text)

    @app.get("/counter.webmanifest")
    def manifest():
        """Lets a tablet keep the counter on its home screen and open it full screen."""
        icon = {"type": "image/png", "sizes": "512x512"}
        return JSONResponse({
            "id": "/counter", "name": f"{config.product()} counter", "short_name": "Counter", "start_url": "/counter", "scope": "/",
            "display": "standalone", "background_color": "#f4f4f2", "theme_color": "#f4f4f2",
            "icons": [{**icon, "src": "/static/icon-512.png"}, {**icon, "src": "/static/icon-maskable.png", "purpose": "maskable"}]},
            media_type="application/manifest+json")

    @app.get("/")
    def landing(request: Request):
        return page("landing", address=base_url(request))

    @app.post("/api/leads")
    def ask_for_card(request: Request, data: Lead):
        auth.throttle(f"lead:{client_ip(request)}", 6, 60)
        with tx() as db:
            leads.add(db, data.model_dump())
        return {"ok": True}

    for path, name in {"/login": "login", "/welcome": "welcome", "/counter": "counter", "/pair": "counter",
                       "/admin": "home", "/manage": "home", "/manage/{slug}": "manage",
                       "/s/{slug}": "shop", "/privacy": "privacy"}.items():
        app.add_api_route(path, lambda name=name: page(name), methods=["GET"], name=f"page:{path}")

    @app.get("/healthz")
    def health():
        with tx() as db:
            ready = current(db)
        return JSONResponse({"ok": ready} if ready else {"ok": False, "detail": "Migrations are pending."},
                            200 if ready else 503)

    # --- customers ---

    def card_cookie(response, shop, member):
        give_cookie(response, "rk_card", member["code"], CARD_DAYS * 86400,
                    f"/api/shops/{shop['slug']}", samesite="lax")

    def show_card(db, response, shop, member):
        card_cookie(response, shop, member)
        return {"shop": shops.public(db, shop), "wallet": {**wallet.offered(db, shop), "badges": wallet.BADGES},
                "card": {**ledger.card(member, shop), "qr": sign.qr_svg(member["code"])}}

    @app.get("/api/shops/{slug}")
    def shop_page(request: Request, response: Response, slug: str):
        code = request.cookies.get("rk_card")
        with tx() as db:
            shop = shops.by_slug(db, slug)
            if code:
                try:
                    return show_card(db, response, shop, ledger.find(db, shop["id"], code))
                except Refused:
                    drop_cookie(response, "rk_card", f"/api/shops/{slug}")
                    return {"shop": shops.public(db, shop), "card": None, "lost": True}
            return {"shop": shops.public(db, shop), "card": None}

    @app.post("/api/shops/{slug}/join")
    def join(request: Request, response: Response, slug: str, data: Join):
        with tx() as db:
            shops.by_slug(db, slug)  # First, or made-up addresses would each be counted and stored.
        # Generous, because a whole shop can share one Wi-Fi address.
        auth.throttle(f"join:{client_ip(request)}:{slug}", 60, 10)
        email = auth.clean_email(data.email) if data.email.strip() else ""
        name = " ".join(data.name.split())
        if not name.isprintable():
            raise Refused(422, "bad_text", "Check the name and try again.")
        with tx() as db:
            shop = shops.by_slug(db, slug)
            if code := request.cookies.get("rk_card"):
                try:
                    return show_card(db, response, shop, ledger.find(db, shop["id"], code))
                except Refused:
                    pass
            return show_card(db, response, shop, ledger.join(db, shop, name, email, data.marketing, data.key))

    @app.post("/api/shops/{slug}/open")
    def open_card(request: Request, response: Response, slug: str, data: Code):
        """Open a card from its private link, on this or another phone."""
        auth.throttle(f"open:{client_ip(request)}", 60, 10)
        with tx() as db:
            shop = shops.by_slug(db, slug)
            return show_card(db, response, shop, ledger.find(db, shop["id"], data.code))

    @app.get("/api/shops/{slug}/logo")
    def logo(slug: str):
        with tx() as db:
            shop = shops.by_slug(db, slug)
        if not shop["logo"]:
            raise Refused(404, "no_logo", "No logo.")
        return Response(bytes(shop["logo"]), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})

    # --- counter ---

    def at_counter(request, db) -> tuple[dict, ledger.Actor]:
        who = auth.staff_for(db, request.cookies.get("rk_device"), request.cookies.get("rk_staff"))
        return who, ledger.Actor(who["shop_id"], who["id"], who["device_id"])

    def counter_shop(db, shop_id) -> dict:
        shop = one(db, "SELECT * FROM shops WHERE id=%s", (shop_id,))
        return {**shops.public(db, shop), "require_receipt": shop["require_receipt"]}

    def answer(db, actor, result) -> dict:
        """The shop comes along each time, so an owner's change shows at the counter with the next scan.
        `send` asks the page to have Wallet updates sent, which never holds up the counter."""
        return {**result, "shop": counter_shop(db, actor.shop_id), "send": outbox.waiting(db, actor.shop_id)}

    @app.post("/api/counter/pair")
    def pair(request: Request, response: Response, data: Token):
        auth.throttle(f"pair:{client_ip(request)}", 20, 10)
        with tx() as db:
            token = auth.pair(db, data.token)
        give_cookie(response, "rk_device", token, DEVICE_DAYS * 86400)
        drop_cookie(response, "rk_staff")
        return {"paired": True}

    @app.get("/api/counter")
    def counter(request: Request, response: Response):
        with tx() as db:
            device = auth.device_for(db, request.cookies.get("rk_device"))
            give_cookie(response, "rk_device", request.cookies["rk_device"], DEVICE_DAYS * 86400)  # Keep it alive.
            try:
                who = auth.staff_for(db, request.cookies.get("rk_device"), request.cookies.get("rk_staff"))
            except Refused:
                who = None
            return {"shop": counter_shop(db, device["shop_id"]),
                    "device": device["label"], "staff": who and who["name"], "undo_seconds": ledger.UNDO_SECONDS,
                    "people": auth.staff_list(db, device["shop_id"], active_only=True)}

    @app.post("/api/counter/login")
    def counter_login(request: Request, response: Response, data: Pin):
        token, seconds = auth.staff_login(request.cookies.get("rk_device"), data.staff_id, data.pin)
        give_cookie(response, "rk_staff", token, seconds)
        return {"ok": True}

    @app.post("/api/counter/logout")
    def counter_logout(request: Request, response: Response, _data: Empty):
        with tx() as db:
            auth.end_session(db, request.cookies.get("rk_staff"))
        drop_cookie(response, "rk_staff")
        return {"ok": True}

    @app.post("/api/counter/stamp")
    def stamp(request: Request, data: Stamp):
        with tx() as db:
            _, actor = at_counter(request, db)
            result = ledger.stamp(db, actor, data.code, data.key, data.receipt, data.override, data.scanned,
                                  data.amount)
            return answer(db, actor, result)

    @app.post("/api/counter/redeem")
    def redeem(request: Request, data: Redeem):
        with tx() as db:
            _, actor = at_counter(request, db)
            result = ledger.redeem(db, actor, data.code, data.key, data.receipt, data.prize_id, data.cost)
            return answer(db, actor, result)

    @app.post("/api/counter/undo")
    def undo(request: Request, data: Undo):
        with tx() as db:
            _, actor = at_counter(request, db)
            return answer(db, actor, ledger.undo(db, actor, data.event_id, data.key))

    @app.post("/api/counter/find")
    def counter_find(request: Request, data: Email):
        with tx() as db:
            who, actor = at_counter(request, db)
        auth.throttle(f"find:{who['device_id']}", 30, 10)
        return {"members": find_members(actor.shop_id, data.email)}

    @app.post("/api/counter/replace")
    def replace(request: Request, data: Replace):
        with tx() as db:
            who, actor = at_counter(request, db)
            result = ledger.replace(db, actor, data.member_id, data.key)
            shop = one(db, "SELECT slug FROM shops WHERE id=%s", (actor.shop_id,))
            if not result.get("replayed"):
                auth.audit(db, "card replaced", f"by {who['name']}", actor.shop_id)
        link = f"{base_url(request)}/s/{shop['slug']}#{result['card']['code']}"
        return {**result, "qr": sign.qr_svg(link), "send": True}

    def see_browser(response, email):
        give_cookie(response, "rk_known", auth.known(email.lower()), CARD_DAYS * 86400, "/api/login")

    def find_members(shop_id: int, email: str) -> list:
        with tx() as db:
            return rows(db, """SELECT id, name, visits, rewards, points, joined_at FROM members
                WHERE shop_id=%s AND lower(email)=%s AND email <> '' ORDER BY visits DESC, id LIMIT 5""",
                        (shop_id, auth.clean_email(email)))

    # --- accounts ---

    @app.post("/api/login")
    def login(request: Request, response: Response, data: Login):
        account, token, seconds = auth.login(data.email, data.password, data.code, client_ip(request),
                                              request.cookies.get("rk_known", ""))
        give_cookie(response, "rk_account", token, seconds)
        see_browser(response, account["email"])
        return {"role": account["role"]}

    @app.post("/api/logout")
    def logout(request: Request, response: Response, _data: Empty):
        with tx() as db:
            auth.end_session(db, request.cookies.get("rk_account"))
        drop_cookie(response, "rk_account")
        return {"ok": True}

    @app.post("/api/welcome")
    def welcome(request: Request, data: Token):
        auth.throttle(f"welcome:{client_ip(request)}", 30, 10)
        with tx() as db:
            result = auth.welcome(db, data.token)
        if "uri" in result:
            result["qr"] = sign.qr_svg(result["uri"])
        return result

    @app.post("/api/welcome/finish")
    def finish(request: Request, response: Response, data: Finish):
        auth.throttle(f"welcome:{client_ip(request)}", 30, 10)
        with tx() as db:
            person = auth.finish_welcome(db, data.token, data.password, data.code)
        see_browser(response, person["email"])
        return {"role": person["role"]}

    # --- owners and operators ---

    def token_of(request):
        return request.cookies.get("rk_account")

    def link_for(request, page_name, token):
        # The fragment never reaches a server, so tokens stay out of access logs.
        return f"{base_url(request)}/{page_name}#{token}"

    @app.get("/api/home")
    def home(request: Request):
        with tx() as db:
            account = auth.account_for(db, token_of(request))
            result = {"account": account, "shops": reports.all_shops(db, account)}
            if account["role"] == "operator":
                result["wallet"] = wallet_web.for_operator(db)
                result["leads"] = leads.waiting(db)
                result["accounts"] = rows(db, """
                    SELECT a.id, a.email, a.name, a.role, a.password_hash IS NOT NULL AS ready,
                           a.disabled_at IS NOT NULL AS disabled,
                           coalesce(json_agg(json_build_object('slug', s.slug, 'name', s.name) ORDER BY s.name)
                                    FILTER (WHERE s.id IS NOT NULL), '[]') AS shops
                    FROM accounts a LEFT JOIN account_shops g ON g.account_id = a.id
                    LEFT JOIN shops s ON s.id = g.shop_id GROUP BY a.id ORDER BY a.role DESC, lower(a.email)""")
            return result

    @app.post("/api/admin/shops")
    def create_shop(request: Request, data: NewShop):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            shop = shops.create(db, data.slug.strip().lower(), data.given())
            auth.audit(db, "shop created", shop["name"], shop["id"], account["id"])
            return {"slug": shop["slug"]}

    @app.post("/api/admin/leads/{lead_id}/close")
    def close_lead(request: Request, lead_id: int, _data: Empty):
        with tx() as db:
            auth.require_operator(db, token_of(request))
            leads.close(db, lead_id)
        return {"ok": True}

    @app.post("/api/admin/shops/{slug}/status")
    def set_status(request: Request, slug: str, data: Status):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            shop = shops.by_slug(db, slug)
            db.execute("UPDATE shops SET status=%s WHERE id=%s", (data.status, shop["id"]))
            if data.status != shop["status"]:
                outbox.shop_changed(db, shop["id"])
            auth.audit(db, f"shop {data.status}", "", shop["id"], account["id"])
            return {"status": data.status}

    @app.post("/api/admin/shops/{slug}/owners")
    def add_owner(request: Request, slug: str, data: Owner):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            shop, email = shops.by_slug(db, slug), auth.clean_email(data.email)
            owner = one(db, "SELECT * FROM accounts WHERE lower(email)=%s FOR UPDATE", (email,))
            if owner and (owner["role"] != "owner" or owner["disabled_at"]):
                raise Refused(409, "email_used", "That email belongs to an operator or a disabled account.")
            if owner and not data.confirmed:
                raise Refused(409, "confirm_owner", f"{email} already has an account"
                              + (f" ({owner['name']})" if owner["name"] else "")
                              + f". They will see {shop['name']}’s members and sales as soon as you add them.")
            owner = owner or auth.create_account(db, email, data.name, "owner")
            db.execute("INSERT INTO account_shops VALUES (%s,%s) ON CONFLICT DO NOTHING", (owner["id"], shop["id"]))
            auth.audit(db, "owner added", email, shop["id"], account["id"])
            # Someone who already signs in keeps their password and just gains the shop.
            token = None if owner["password_hash"] else auth.welcome_link(db, owner["id"])
        return {"link": token and link_for(request, "welcome", token)}

    @app.post("/api/admin/shops/{slug}/owners/{account_id}/remove")
    def remove_owner(request: Request, slug: str, account_id: int, _data: Empty):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            shop = shops.by_slug(db, slug)
            auth.cancel_pair_links(db, account_id, shop["id"])
            if not one(db, "DELETE FROM account_shops WHERE account_id=%s AND shop_id=%s RETURNING shop_id",
                       (account_id, shop["id"])):
                raise Refused(404, "no_account", "They don’t have access to this shop.")
            auth.audit(db, "owner removed", f"account {account_id}", shop["id"], account["id"])
        return {"ok": True}

    @app.post("/api/admin/operators")
    def add_operator(request: Request, data: Person):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            person = auth.create_account(db, data.email, data.name, "operator")
            auth.audit(db, "operator added", person["email"], None, account["id"])
            token = auth.welcome_link(db, person["id"])
        return {"link": link_for(request, "welcome", token)}

    @app.post("/api/admin/accounts/{account_id}/reset")
    def reset_account(request: Request, account_id: int, _data: Empty):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            person = one(db, "SELECT * FROM accounts WHERE id=%s AND disabled_at IS NULL", (account_id,))
            if not person:
                raise Refused(404, "no_account", "Account not found.")
            auth.audit(db, "reset link made", person["email"], None, account["id"])
            token = auth.welcome_link(db, person["id"])
        return {"link": link_for(request, "welcome", token)}

    @app.post("/api/admin/accounts/{account_id}/access")
    def set_access(request: Request, account_id: int, data: Access):
        with tx() as db:
            account = auth.require_operator(db, token_of(request))
            if account["id"] == account_id:
                raise Refused(409, "own_account", "You can’t change access for your own account.")
            person = one(db, """UPDATE accounts SET disabled_at = CASE WHEN %s THEN NULL ELSE now() END
                                WHERE id=%s RETURNING email""", (data.allowed, account_id))
            if not person:
                raise Refused(404, "no_account", "Account not found.")
            db.execute("DELETE FROM sessions WHERE account_id=%s", (account_id,))
            db.execute("DELETE FROM links WHERE account_id=%s", (account_id,))
            if not data.allowed:
                auth.cancel_pair_links(db, account_id)
            auth.audit(db, "account enabled" if data.allowed else "account disabled", person["email"],
                       None, account["id"])
        return {"ok": True}

    @app.get("/api/manage/{slug}")
    def manage(request: Request, slug: str):
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            details = shops.settings(db, shop)
            return {"account": account, "shop": details, "sign_problem": sign.problem(details), "url": f"{base_url(request)}/s/{slug}",
                    "wallet": wallet_web.for_shop(db, account, shop),
                    "totals": reports.totals(db, shop["id"]), "month": reports.month(db, shop["id"]),
                    "join_qr": sign.qr_svg(f"{base_url(request)}/s/{slug}"),
                    "daily": reports.daily(db, shop["id"], shop["timezone"]),
                    "recent": reports.recent(db, shop["id"]), "groups": reports.groups(db, shop["id"]),
                    "busy": reports.busy(db, shop["id"], shop["timezone"]),
                    "staff": auth.staff_list(db, shop["id"]),
                    "devices": rows(db, """SELECT id, label, created_at FROM devices
                        WHERE shop_id=%s AND revoked_at IS NULL ORDER BY id DESC""", (shop["id"],))}

    @app.post("/api/manage/{slug}/settings")
    def save_settings(request: Request, slug: str, data: Settings):
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            given = data.given()
            if not given:
                raise Refused(422, "missing", "Nothing to save.")
            shop = shops.update(db, shop["id"], given)
            auth.audit(db, "settings changed", ", ".join(sorted(given)), shop["id"], account["id"])
            return {"shop": shops.settings(db, shop)}

    @app.post("/api/manage/{slug}/logo")
    async def upload_logo(request: Request, slug: str):
        def allowed():
            with tx() as db:
                return auth.require_shop(db, token_of(request), slug)

        account, shop = await run_in_threadpool(allowed)
        raw = await request.body()

        def save():
            with tx() as db:
                tag = shops.set_logo(db, shop["id"], raw or None)
                auth.audit(db, "logo changed", "", shop["id"], account["id"])
                return {"logo_tag": tag}

        return await run_in_threadpool(save)

    @app.get("/api/manage/{slug}/sign.pdf")
    def sign_file(request: Request, slug: str, size: Literal["letter", "a5"] = "letter"):
        with tx() as db:
            _, shop = auth.require_shop(db, token_of(request), slug)
            shop["prizes"] = ledger.prizes(db, shop["id"])
        return Response(sign.sign_pdf(shop, f"{base_url(request)}/s/{slug}", size), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{slug}-sign-{size}.pdf"'})

    @app.post("/api/manage/{slug}/staff")
    def add_staff(request: Request, slug: str, data: NewStaff):
        name = " ".join(data.name.split())
        if not name or not name.isprintable():
            raise Refused(422, "missing", "Enter a name.")
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            db.execute("INSERT INTO staff(shop_id, name, pin_hash) VALUES (%s,%s,%s)",
                       (shop["id"], name, auth.check_pin(data.pin)))
            auth.audit(db, "staff added", name, shop["id"], account["id"])
            return {"staff": auth.staff_list(db, shop["id"])}

    @app.post("/api/manage/{slug}/staff/{staff_id}")
    def edit_staff(request: Request, slug: str, staff_id: int, data: EditStaff):
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            person = one(db, "SELECT * FROM staff WHERE id=%s AND shop_id=%s FOR UPDATE", (staff_id, shop["id"]))
            if not person:
                raise Refused(404, "no_staff", "Staff member not found.")
            if data.pin is not None:
                db.execute("UPDATE staff SET pin_hash=%s WHERE id=%s", (auth.check_pin(data.pin), staff_id))
                auth.forgive(db, f"pin-day:{staff_id}")
            if data.active is not None:
                db.execute("UPDATE staff SET active=%s WHERE id=%s", (data.active, staff_id))
            db.execute("DELETE FROM sessions WHERE staff_id=%s", (staff_id,))
            auth.audit(db, "staff changed", person["name"], shop["id"], account["id"])
            return {"staff": auth.staff_list(db, shop["id"])}

    @app.post("/api/manage/{slug}/devices")
    def make_pair_link(request: Request, slug: str, data: Label):
        label = " ".join(data.label.split())
        if not label or not label.isprintable():
            raise Refused(422, "missing", "Name this device, such as Front counter.")
        with tx() as db:
            _, shop = auth.require_shop(db, token_of(request), slug)
            link = link_for(request, "pair", auth.pair_link(db, shop["id"], label))
        return {"link": link, "qr": sign.qr_svg(link), "minutes": auth.PAIR_MINUTES}

    @app.post("/api/manage/{slug}/devices/{device_id}/revoke")
    def revoke_device(request: Request, slug: str, device_id: int, _data: Empty):
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            device = one(db, """UPDATE devices SET revoked_at=now() WHERE id=%s AND shop_id=%s
                                AND revoked_at IS NULL RETURNING label""", (device_id, shop["id"]))
            if not device:
                raise Refused(404, "no_device", "Device not found.")
            db.execute("DELETE FROM sessions WHERE device_id=%s", (device_id,))
            auth.audit(db, "counter removed", device["label"], shop["id"], account["id"])
        return {"ok": True}

    @app.post("/api/manage/{slug}/members/find")
    def manage_find(request: Request, slug: str, data: Find):
        with tx() as db:
            _, shop = auth.require_shop(db, token_of(request), slug)
            return reports.members(db, shop, data.who, data.group, data.page)

    @app.get("/api/manage/{slug}/members/{member_id}")
    def manage_member(request: Request, slug: str, member_id: int):
        with tx() as db:
            _, shop = auth.require_shop(db, token_of(request), slug)
            return reports.member(db, shop, member_id)

    @app.post("/api/manage/{slug}/members/{member_id}/erase")
    def erase_member(request: Request, slug: str, member_id: int, _data: Empty):
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            if not one(db, """UPDATE members SET name='', email='', marketing_at=NULL
                              WHERE id=%s AND shop_id=%s RETURNING id""", (member_id, shop["id"])):
                raise Refused(404, "no_card", "That member wasn’t found.")
            auth.audit(db, "member details erased", f"member {member_id}", shop["id"], account["id"])
        return {"ok": True}

    @app.get("/api/manage/{slug}/consent.csv")
    def consent(request: Request, slug: str):
        with tx() as db:
            account, shop = auth.require_shop(db, token_of(request), slug)
            text = reports.consent_csv(db, shop["id"])
            auth.audit(db, "consent list exported", "", shop["id"], account["id"])
        return Response("\ufeff" + text, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{slug}-marketing.csv"'})

    wallet_web.add_routes(app, base_url, client_ip)
    return app
