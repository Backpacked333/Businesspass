"""Shared setup. Each test process gets its own database on a real Postgres server."""
import atexit
import os
import re
import unittest
import uuid

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from service import auth, db, ledger, shops
from service.web import create_app

ADMIN = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/postgres")
PASSWORD = "correct horse battery"
_ready = False


def prepare():
    """Create and migrate a throwaway database once, then drop it at exit."""
    global _ready
    if _ready:
        return
    name = f"returnkit_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    os.environ["DATABASE_URL"] = make_conninfo(ADMIN, dbname=name)
    os.environ["RETURNKIT_DEV"] = "1"
    for key in ("VERCEL", "VERCEL_ENV", "VERCEL_URL", "RETURNKIT_URL", "RETURNKIT_SECRET"):
        os.environ.pop(key, None)
    db.migrate()

    def drop():
        db.close()
        with psycopg.connect(ADMIN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE "{name}" WITH (FORCE)')

    atexit.register(drop)
    _ready = True


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prepare()
        cls.app = create_app()

    def setUp(self):
        with db.tx() as conn:
            conn.execute("TRUNCATE shops, accounts, throttles RESTART IDENTITY CASCADE")

    # --- data ---

    def shop(self, slug="juniper", **data):
        data = {"name": slug.title(), "goal": 8, "reward": "Free coffee", "wait_minutes": 0, **data}
        with db.tx() as conn:
            return shops.create(conn, slug, data)

    def member(self, shop, **data):
        with db.tx() as conn:
            return ledger.join(conn, shop, **data)

    def sql(self, text, args=()):
        with db.tx() as conn:
            cursor = conn.execute(text, args)
            return cursor.fetchall() if cursor.description else None

    # --- browser sessions ---

    def client(self):
        return Client(self)

    def owner(self, *owned, email="owner@example.com"):
        with db.tx() as conn:
            person = auth.create_account(conn, email, "Olive", "owner")
            for shop in owned:
                conn.execute("INSERT INTO account_shops VALUES (%s,%s)", (person["id"], shop["id"]))
            token = auth.welcome_link(conn, person["id"])
        web = self.client()
        web.post("/api/welcome/finish", {"token": token, "password": PASSWORD})
        web.post("/api/login", {"email": email, "password": PASSWORD})
        return web

    def operator(self, email="operator@example.com"):
        with db.tx() as conn:
            person = auth.create_account(conn, email, "Pat", "operator")
            token = auth.welcome_link(conn, person["id"])
        web = self.client()
        secret = web.post("/api/welcome", {"token": token})["secret"]
        self.secret = secret
        web.post("/api/welcome/finish", {"token": token, "password": PASSWORD, "code": self.code(secret)})
        self.sql("UPDATE accounts SET totp_step=0")
        web.post("/api/login", {"email": email, "password": PASSWORD, "code": self.code(secret)})
        return web

    @staticmethod
    def code(secret):
        import time
        return auth.totp(secret, int(time.time()) // 30)

    def counter(self, shop, name="Sam", pin="4826"):
        with db.tx() as conn:
            staff = db.one(conn, "INSERT INTO staff(shop_id, name, pin_hash) VALUES (%s,%s,%s) RETURNING id",
                           (shop["id"], name, auth.check_pin(pin)))
            token = auth.pair_link(conn, shop["id"], "Till")
        web = self.client()
        web.post("/api/counter/pair", {"token": token})
        web.post("/api/counter/login", {"staff_id": staff["id"], "pin": pin})
        web.staff_id = staff["id"]
        return web


class Client:
    """A separate browser: its own cookies, and an Origin header on writes."""

    def __init__(self, case):
        self.case = case
        self.http = TestClient(case.app, base_url="http://testserver", follow_redirects=False,
                               raise_server_exceptions=False)

    def get(self, path, status=200):
        return self._check(self.http.get(path), status)

    def post(self, path, body=None, status=200, headers=None):
        return self._check(self.http.post(path, json=body or {}, headers={
            "Origin": "http://testserver", **(headers or {})}), status)

    def upload(self, path, raw, status=200):
        return self._check(self.http.post(path, content=raw, headers={
            "Origin": "http://testserver", "Content-Type": "application/octet-stream"}), status)

    def _check(self, response, status):
        allowed = status if isinstance(status, tuple) else (status,)
        self.case.assertIn(response.status_code, allowed, (response.request.url, response.text[:300]))
        if "json" in response.headers.get("content-type", ""):
            data = response.json()
            if response.status_code >= 400:
                self.case.assertIsInstance(data["detail"], str)
            return data
        return response

    # --- counter shortcuts ---

    def stamp(self, code, status=200, **extra):
        return self.post("/api/counter/stamp", {"code": code, "key": uuid.uuid4().hex, **extra}, status)

    def redeem(self, code, status=200, **extra):
        return self.post("/api/counter/redeem", {"code": code, "key": uuid.uuid4().hex, **extra}, status)

    def undo(self, event_id, status=200, **extra):
        return self.post("/api/counter/undo", {"event_id": event_id, "key": uuid.uuid4().hex, **extra}, status)


CODE = re.compile("^[A-HJ-NP-Z2-9]{12}$")
