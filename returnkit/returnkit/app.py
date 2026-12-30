"""ReturnKit local pilot. Use synthetic receipts only. Run with python3 app.py."""
from __future__ import annotations

import os
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from reportlab.graphics.barcode.qr import QrCodeWidget

try:
    import wallet
except ModuleNotFoundError as error:
    if error.name != "wallet":
        raise
    wallet = None

ROOT = Path(__file__).resolve().parent
STORES = {
    "juniper": {"name": "Juniper Coffee", "goal": 8, "reward": "Free coffee"},
    "forma": {"name": "Forma Studio", "goal": 4, "reward": "Guest pass"},
}
CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SESSION_SECONDS = 8 * 3600
SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    store TEXT NOT NULL,
    member TEXT NOT NULL,
    stamps INTEGER NOT NULL DEFAULT 0 CHECK (stamps >= 0),
    rewards INTEGER NOT NULL DEFAULT 0 CHECK (rewards >= 0),
    visits INTEGER NOT NULL DEFAULT 0 CHECK (visits >= 0),
    joined TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (store, member)
);
CREATE TABLE IF NOT EXISTS events (
    store TEXT NOT NULL,
    member TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('visit', 'redeem')),
    receipt TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (store, receipt),
    FOREIGN KEY (store, member) REFERENCES members(store, member)
);
"""


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Payload):
    pin: str = Field(max_length=24)


class Event(Payload):
    member: str = Field(max_length=24)
    action: Literal["visit", "redeem"]
    receipt: str = Field(max_length=64)


def qr_svg(value: str) -> Response:
    """Render the ReportLab QR matrix with a four-module white quiet zone."""
    qr = QrCodeWidget(value, barLevel="M").qr
    qr.make()
    size = qr.getModuleCount() + 8
    path = "".join(
        f"M{x} {y}h1v1h-1z" for y, row in enumerate(qr.modules, 4)
        for x, dark in enumerate(row, 4) if dark
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size*10}" '
        f'height="{size*10}" viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
        '<rect width="100%" height="100%" fill="white"/>'
        f'<path d="{path}" fill="black"/></svg>'
    )
    return Response(svg, media_type="image/svg+xml")


def pin_config() -> dict[str, str]:
    pins = {}
    for slug in STORES:
        var = f"{slug.upper()}_PIN"
        value = os.environ.get(var)
        if value is None:
            value = f"{secrets.randbelow(1_000_000):06d}"
            while value in pins.values():
                value = f"{secrets.randbelow(1_000_000):06d}"
        if not re.fullmatch(r"[0-9]{6}", value) or value in pins.values():
            raise ValueError("JUNIPER_PIN and FORMA_PIN must be distinct six-digit strings.")
        pins[slug] = value
    return pins


def store(slug: str) -> dict:
    if slug not in STORES:
        raise HTTPException(404, "Store not found.")
    return STORES[slug]


def wallet_options(slug: str) -> dict:
    if wallet is not None:
        try:
            return wallet.available(slug)
        except wallet.WalletError:
            pass
    return {"apple": False, "google": False}


def read_member(db: sqlite3.Connection, slug: str, code: str) -> dict:
    goal = store(slug)["goal"]
    code = code.strip().upper()
    row = db.execute(
        "SELECT member, stamps, rewards, visits FROM members WHERE store=? AND member=?",
        (slug, code),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Card not found at this store.")
    return {**dict(row), "goal": goal}


def create_app(db_path: str | Path | None = None, pins: dict | None = None) -> FastAPI:
    db_path = db_path or os.getenv("RETURNKIT_DB") or ROOT / "returnkit.sqlite3"
    pins = pins or pin_config()
    lock = threading.Lock()
    sessions: dict[str, tuple[str, float]] = {}
    failed = {slug: deque() for slug in STORES}

    def connect():
        db = sqlite3.connect(db_path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @asynccontextmanager
    async def lifespan(_):
        with closing(connect()) as db:
            db.executescript(SCHEMA)
        yield
        sessions.clear()

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware("http")
    async def local_only(request: Request, call_next):
        # Only the loopback browser may access this demo. In particular, reject a
        # foreign Host header (DNS rebinding) and off-site form or script writes.
        host = request.headers.get("host", "").lower()
        if (not re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host)
                or not request.client or request.client.host not in {"127.0.0.1", "::1"}):
            return JSONResponse({"detail": "Local access only."}, 403)
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("origin")
            if ((origin and origin.lower() != f"http://{host}")
                    or request.headers.get("sec-fetch-site") not in (None, "same-origin")):
                return JSONResponse({"detail": "Use the local demo page."}, 403)
            if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return JSONResponse({"detail": "Send a JSON object."}, 415)
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        })
        return response

    @api.exception_handler(RequestValidationError)
    async def validation_error(_request, _error):
        return JSONResponse({"detail": "Check the submitted fields and try again."}, 422)

    @api.exception_handler(sqlite3.OperationalError)
    async def database_error(_request, _error):
        return JSONResponse({"detail": "Database unavailable. Retry with the same receipt."}, 503)

    def session_remaining(request: Request, slug: str) -> float:
        store(slug)
        token = request.cookies.get(f"staff_{slug}")
        with lock:
            owner, expiry = sessions.get(token, (None, 0))
            return max(0, expiry - time.monotonic()) if owner == slug else 0

    def require_staff(request: Request, slug: str):
        if not session_remaining(request, slug):
            raise HTTPException(401, "Sign in to this store first.")

    @api.get("/")
    def index():
        return FileResponse(ROOT / "index.html")

    # Serve only the UI assets. The project directory also contains local data.
    @api.get("/styles.css")
    def stylesheet():
        return FileResponse(ROOT / "styles.css", media_type="text/css")

    @api.get("/app.js")
    def script():
        return FileResponse(ROOT / "app.js", media_type="text/javascript")

    @api.get("/juniper.png")
    def coffee_art():
        return FileResponse(ROOT / "juniper.png", media_type="image/png")

    @api.get("/join/{slug}")
    def join_page(slug: str):
        store(slug)
        return index()

    @api.get("/api/{slug}")
    def info(request: Request, slug: str):
        remaining = session_remaining(request, slug)
        return {**store(slug), "staff": remaining > 0, "staff_seconds": remaining,
                "wallet": wallet_options(slug)}

    @api.get("/api/{slug}/join.svg")
    def join_qr(request: Request, slug: str):
        store(slug)
        return qr_svg(str(request.url_for("join_page", slug=slug)))

    @api.post("/api/{slug}/join")
    def join(slug: str, payload: Payload):
        store(slug)
        with closing(connect()) as db, db:
            while True:
                code = "".join(secrets.choice(CHARS) for _ in range(12))
                if db.execute(
                    "INSERT OR IGNORE INTO members(store, member) VALUES (?, ?)", (slug, code)
                ).rowcount:
                    return read_member(db, slug, code)

    @api.get("/api/{slug}/members/{code}")
    def member(slug: str, code: str):
        with closing(connect()) as db:
            return read_member(db, slug, code)

    @api.get("/api/{slug}/members/{code}/qr.svg")
    def member_qr(slug: str, code: str):
        return qr_svg(member(slug, code)["member"])

    def issue(slug, code, platform):
        card = {"slug": slug, **store(slug), **member(slug, code)}
        if wallet is None or not wallet_options(slug).get(platform):
            raise HTTPException(503, "Wallet issuing is not enabled for this store.")
        try:
            if platform == "apple":
                return Response(wallet.issue_apple(card), media_type="application/vnd.apple.pkpass",
                                headers={"Content-Disposition": 'attachment; filename="card.pkpass"'})
            return RedirectResponse(wallet.issue_google(card), status_code=303)
        except wallet.WalletError:
            raise HTTPException(503, "Wallet card unavailable. Check the issuer configuration.") from None

    @api.get("/api/{slug}/members/{code}/apple.pkpass")
    def apple_pass(slug: str, code: str):
        return issue(slug, code, "apple")

    @api.get("/api/{slug}/members/{code}/google")
    def google_pass(slug: str, code: str):
        return issue(slug, code, "google")

    @api.post("/api/{slug}/login")
    def login(request: Request, response: Response, slug: str, data: Login):
        store(slug)
        now = time.monotonic()
        key = f"staff_{slug}"
        with lock:
            attempts = failed[slug]
            while attempts and now - attempts[0] >= 60:
                attempts.popleft()
            if len(attempts) >= 5:
                raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
            if not secrets.compare_digest(data.pin.encode(), pins[slug].encode()):
                attempts.append(now)
                raise HTTPException(401, "Incorrect staff PIN.")
            attempts.clear()
            for old in [k for k, (_, expires) in sessions.items() if expires <= now]:
                sessions.pop(old)
            sessions.pop(request.cookies.get(key), None)
            token = secrets.token_urlsafe(32)
            sessions[token] = (slug, now + SESSION_SECONDS)
        response.set_cookie(key, token, max_age=SESSION_SECONDS, httponly=True,
                            samesite="strict", path=f"/api/{slug}")
        return {"staff": True}

    @api.post("/api/{slug}/logout")
    def logout(request: Request, response: Response, slug: str, payload: Payload):
        store(slug)
        key = f"staff_{slug}"
        with lock:
            sessions.pop(request.cookies.get(key), None)
        response.delete_cookie(key, path=f"/api/{slug}")
        return {"staff": False}

    @api.get("/api/{slug}/stats")
    def stats(request: Request, slug: str):
        require_staff(request, slug)
        with closing(connect()) as db:
            return dict(db.execute("""
                SELECT COUNT(*) AS members, COALESCE(SUM(visits), 0) AS visits,
                       COALESCE(SUM(visits >= 2), 0) AS repeaters,
                       (SELECT COUNT(*) FROM events WHERE store=? AND action='redeem')
                       AS redemptions
                FROM members WHERE store=?
            """, (slug, slug)).fetchone())

    @api.post("/api/{slug}/event")
    def event(request: Request, slug: str, data: Event):
        require_staff(request, slug)
        receipt = data.receipt.strip().upper()
        if not receipt or not receipt.isprintable():
            raise HTTPException(422, "Enter a receipt ID.")
        with closing(connect()) as db, db:
            # Lock before checking a balance. The receipt and the corresponding
            # movement either both commit or both roll back, including on retries.
            db.execute("BEGIN IMMEDIATE")
            card = read_member(db, slug, data.member)
            code = card["member"]
            try:
                db.execute("INSERT INTO events(store,member,action,receipt) VALUES (?,?,?,?)",
                           (slug, code, data.action, receipt))
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Receipt already used at this store.") from None
            if data.action == "visit":
                earned, stamps = divmod(card["stamps"] + 1, card["goal"])
                db.execute("""UPDATE members SET stamps=?, visits=visits+1, rewards=rewards+?
                              WHERE store=? AND member=?""", (stamps, earned, slug, code))
            else:
                if card["rewards"] < 1:
                    raise HTTPException(409, "No reward available to redeem.")
                db.execute("UPDATE members SET rewards=rewards-1 WHERE store=? AND member=?",
                           (slug, code))
            return read_member(db, slug, code)

    return api


if __name__ == "__main__":
    config = pin_config()
    port = int(os.getenv("PORT", "8000"))
    print(f"Local demo: http://127.0.0.1:{port}/")
    for slug, pin in config.items():
        print(f"{store(slug)['name']} staff PIN: {pin}", flush=True)
    uvicorn.run(create_app(pins=config), host="127.0.0.1", port=port,
                proxy_headers=False, access_log=False)
