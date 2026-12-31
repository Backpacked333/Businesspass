"""Who can reach what: isolation between shops, sign-in, devices and browser rules."""
import os
import re
from unittest.mock import patch

from fastapi.routing import APIRoute

from service import auth, config, db
from tests.base import PASSWORD, Case

PAGES = {"/", "/login", "/welcome", "/counter", "/pair", "/admin", "/manage", "/manage/{slug}",
         "/s/{slug}", "/privacy", "/healthz", "/counter.webmanifest"}
PUBLIC = {"/api/leads", "/api/shops/{slug}", "/api/shops/{slug}/join", "/api/shops/{slug}/open", "/api/shops/{slug}/logo",
          "/api/login", "/api/logout", "/api/welcome", "/api/welcome/finish", "/api/counter/pair",
          "/api/counter/logout", "/api/shops/{slug}/wallet/apple", "/api/shops/{slug}/wallet/google",
          "/wallet/logo/{slug}/{tag}.png", "/wallet/art/{slug}/{tag}/{filled}-{reached}.png", "/wallet/apple/v1/log",
          # Apple gives this one no token. It answers only with serials, to a phone that names itself.
          "/wallet/apple/v1/devices/{device}/registrations/{pass_type}"}
PHONE = "/wallet/apple/v1/devices/{device}/registrations/{pass_type}/{serial}"
# A valid body for each write, so a refusal can only come from the access check.
BODIES = {
    "/api/counter/login": {"staff_id": 1, "pin": "4826"},
    "/api/counter/stamp": {"code": "ABCDEFGHJKLM", "key": "k" * 16},
    "/api/counter/redeem": {"code": "ABCDEFGHJKLM", "key": "k" * 16},
    "/api/counter/undo": {"event_id": 1, "key": "k" * 16},
    "/api/counter/find": {"email": "a@example.com"},
    "/api/counter/replace": {"member_id": 1, "key": "k" * 16},
    "/api/admin/shops": {"slug": "new-shop", "name": "New", "goal": 5, "reward": "Tea"},
    "/api/admin/shops/{slug}/status": {"status": "paused"},
    "/api/admin/shops/{slug}/owners": {"email": "x@example.com"},
    "/api/admin/shops/{slug}/owners/{account_id}/remove": {},
    "/api/admin/leads/{lead_id}/close": {},
    "/api/admin/operators": {"email": "x@example.com"},
    "/api/admin/accounts/{account_id}/reset": {},
    "/api/admin/accounts/{account_id}/access": {"allowed": False},
    "/api/manage/{slug}/settings": {"name": "Taken over"},
    "/api/manage/{slug}/logo": {},
    "/api/manage/{slug}/staff": {"name": "Mallory", "pin": "4826"},
    "/api/manage/{slug}/staff/{staff_id}": {"active": False},
    "/api/manage/{slug}/devices": {"label": "Till"},
    "/api/manage/{slug}/devices/{device_id}/revoke": {},
    "/api/manage/{slug}/members/find": {"who": "ana@example.com"},
    "/api/manage/{slug}/members/{member_id}/erase": {},
    "/api/manage/{slug}/send": {},
    "/api/counter/send": {},
    "/api/admin/shops/{slug}/wallet": {"on": True},
    "/api/admin/wallet/apple/request": {},
    "/api/admin/wallet/apple/certificate": {"file": "AAAA"},
    "/api/admin/wallet/google": {"issuer": "1234567", "file": "{}"},
    PHONE: {"pushToken": "ab" * 32},
}


class Access(Case):
    def routes(self):
        for route in self.app.routes:
            if isinstance(route, APIRoute) and route.path not in PAGES | PUBLIC:
                yield route.path, next(iter(route.methods - {"HEAD"}))

    def call(self, web, path, method, status):
        url = path.replace("{slug}", "juniper")
        url = re.sub(r"\{\w+_id\}", "1", url)
        if method == "GET":
            return web.get(url, status)
        if method == "DELETE":
            return web._check(web.http.delete(url), status)
        return web.post(url, BODIES[path], status)

    def snapshot(self):
        tables = ("shops", "members", "events", "staff", "devices", "account_shops", "links", "accounts", "leads")
        return {t: self.sql(f"SELECT to_jsonb(x) AS row FROM {t} x ORDER BY 1") for t in tables}

    def test_every_protected_route_refuses_outsiders(self):
        juniper, forma = self.shop(), self.shop("forma")
        self.member(juniper, name="Ana", email="ana@example.com")
        self.counter(juniper)
        rival, rival_till, nobody = self.owner(forma), self.counter(forma), self.client()
        before, seen = self.snapshot(), 0
        for path, method in self.routes():
            seen += 1
            with self.subTest(path=path):
                self.call(nobody, path, method, 401)
                self.call(rival_till, path, method,
                          401 if not path.startswith("/api/counter") else (200, 401, 404))
                if path != "/api/home":
                    self.call(rival, path, method, (401, 403, 404))
        self.assertGreaterEqual(seen, 24)
        self.assertEqual([s["slug"] for s in rival.get("/api/home")["shops"]], ["forma"])
        self.assertNotIn("accounts", rival.get("/api/home"))
        self.assertEqual(self.snapshot(), before)

    def test_ids_from_another_shop_are_refused(self):
        juniper, forma = self.shop(), self.shop("forma")
        ana = self.member(juniper, name="Ana", email="ana@example.com")
        till = self.counter(juniper)
        event = till.stamp(ana["code"])["event_id"]
        rival, rival_till = self.owner(forma), self.counter(forma)
        staff, = self.sql("SELECT id FROM staff WHERE shop_id=%s", (juniper["id"],))
        device, = self.sql("SELECT id FROM devices WHERE shop_id=%s", (juniper["id"],))
        rival.post(f"/api/manage/forma/staff/{staff['id']}", {"active": False}, 404)
        rival.post(f"/api/manage/forma/devices/{device['id']}/revoke", {}, 404)
        rival.post(f"/api/manage/forma/members/{ana['id']}/erase", {}, 404)
        self.assertEqual(rival.post("/api/manage/forma/members/find", {"who": "ana@example.com"})["members"], [])
        rival_till.stamp(ana["code"], 404)
        rival_till.redeem(ana["code"], 404)
        rival_till.undo(event, 404)
        rival_till.post("/api/counter/replace", {"member_id": ana["id"], "key": "k" * 16}, 404)
        rival_till.post("/api/counter/login", {"staff_id": staff["id"], "pin": "4826"}, 401)
        self.assertEqual(self.client().post("/api/shops/forma/open", {"code": ana["code"]}, 404)["code"], "no_card")
        self.assertTrue(till.get("/api/counter")["staff"])

    def test_database_itself_rejects_cross_shop_rows(self):
        juniper, forma = self.shop(), self.shop("forma")
        ana = self.member(juniper)
        with self.assertRaises(db.psycopg.errors.ForeignKeyViolation):
            self.sql("""INSERT INTO events(shop_id, member_id, action, key, stamps_after, rewards_after, visits_after)
                        VALUES (%s,%s,'visit','kkkkkkkk',1,0,1)""", (forma["id"], ana["id"]))
        locked = self.sql("SELECT relname FROM pg_class WHERE relkind='r' AND NOT relrowsecurity "
                          "AND relnamespace = 'public'::regnamespace")
        self.assertEqual(locked, [])

    def test_operator_sign_in_needs_a_fresh_code(self):
        web = self.operator()
        self.assertEqual(web.get("/api/home")["account"]["role"], "operator")
        login = {"email": "operator@example.com", "password": PASSWORD}
        other = self.client()
        self.assertEqual(other.post("/api/login", login, 401)["code"], "need_code")
        self.assertEqual(other.post("/api/login", {**login, "code": "000000"}, 401)["code"], "bad_code")
        # The code used above is spent, even though it is still inside its 30 seconds.
        self.assertEqual(other.post("/api/login", {**login, "code": self.code(self.secret)}, 401)["code"], "bad_code")
        self.assertEqual(other.post("/api/login", {**login, "password": "wrong"}, 401)["code"], "bad_login")
        web.post("/api/logout")
        web.get("/api/home", 401)

    def test_authenticator_matches_the_standard(self):
        # RFC 6238 test vectors, last six digits.
        secret = auth.base64.b32encode(b"12345678901234567890").decode()
        for at, code in ((59, "287082"), (1111111109, "081804"), (20000000000, "353130")):
            self.assertEqual(auth.totp(secret, at // 30), code)

    def test_welcome_links(self):
        shop, boss = self.shop(), self.operator()
        link = boss.post("/api/admin/shops/juniper/owners", {"email": "New@Example.com"})["link"]
        token, web = link.split("#")[1], self.client()
        self.assertTrue(link.startswith("http://testserver/welcome#"))
        self.assertEqual(web.post("/api/welcome", {"token": token}), {"email": "new@example.com", "role": "owner"})
        self.assertEqual(web.post("/api/welcome/finish", {"token": token, "password": "short"}, 422)["code"],
                         "weak_password")
        web.post("/api/welcome/finish", {"token": token, "password": PASSWORD})
        web.post("/api/welcome/finish", {"token": token, "password": PASSWORD}, 410)
        web.post("/api/login", {"email": "NEW@example.com", "password": PASSWORD})
        self.assertEqual(web.get("/api/manage/juniper")["shop"]["slug"], shop["slug"])
        # A second shop needs no new password.
        self.shop("forma")
        again = {"email": "new@example.com"}
        asked = boss.post("/api/admin/shops/forma/owners", again, 409)
        self.assertEqual(asked["code"], "confirm_owner")
        self.assertEqual(len(web.get("/api/home")["shops"]), 1)
        self.assertIsNone(boss.post("/api/admin/shops/forma/owners", {**again, "confirmed": True})["link"])
        self.assertEqual(len(web.get("/api/home")["shops"]), 2)
        boss.post("/api/admin/shops/forma/owners", {"email": "operator@example.com"}, 409)
        # Finishing a reset signs out everyone who knew the old password.
        person = next(a for a in boss.get("/api/home")["accounts"] if a["email"] == "new@example.com")
        link = boss.post(f"/api/admin/accounts/{person['id']}/reset")["link"]
        self.client().post("/api/welcome/finish", {"token": link.split("#")[1], "password": PASSWORD + "2"})
        web.get("/api/home", 401)
        web.post("/api/login", {"email": "new@example.com", "password": PASSWORD}, 401)
        web.post("/api/login", {"email": "new@example.com", "password": PASSWORD + "2"})
        boss.post(f"/api/admin/accounts/{person['id']}/access", {"allowed": False})
        web.get("/api/home", 401)
        web.post("/api/login", {"email": "new@example.com", "password": PASSWORD + "2"}, 401)
        boss.post(f"/api/admin/accounts/{person['id']}/access", {"allowed": True})
        web.post("/api/login", {"email": "new@example.com", "password": PASSWORD + "2"})
        me = boss.get("/api/home")["account"]["id"]
        boss.post(f"/api/admin/accounts/{me}/access", {"allowed": False}, 409)
        self.sql("UPDATE links SET expires_at = now()")
        web.post("/api/welcome", {"token": token}, 410)

    def test_counter_pairing_and_revocation(self):
        shop = self.shop()
        web, code = self.owner(shop), self.member(shop)["code"]
        link = web.post("/api/manage/juniper/devices", {"label": "Front"})["link"]
        token = link.split("/pair#")[1]
        till = self.client()
        self.assertEqual(till.get("/api/counter", 401)["code"], "not_paired")
        till.post("/api/counter/pair", {"token": token})
        self.client().post("/api/counter/pair", {"token": token}, 410)
        web.post("/api/manage/juniper/staff", {"name": "Sam", "pin": "1234"}, 422)
        web.post("/api/manage/juniper/staff", {"name": "Sam", "pin": "777777"}, 422)
        sam, = web.post("/api/manage/juniper/staff", {"name": "Sam", "pin": "4826"})["staff"]
        till.stamp(code, 401)
        till.post("/api/counter/login", {"staff_id": sam["id"], "pin": "4827"}, 401)
        till.post("/api/counter/login", {"staff_id": sam["id"], "pin": "4826"})
        till.stamp(code)
        # A PIN alone is useless on a device that was never paired.
        self.assertEqual(self.client().post("/api/counter/login", {"staff_id": sam["id"], "pin": "4826"}, 401)["code"],
                         "not_paired")
        web.post(f"/api/manage/juniper/staff/{sam['id']}", {"active": False})
        till.stamp(code, 401)
        self.assertEqual(till.get("/api/counter")["people"], [])
        web.post(f"/api/manage/juniper/staff/{sam['id']}", {"active": True, "pin": "9053"})
        till.post("/api/counter/login", {"staff_id": sam["id"], "pin": "9053"})
        device, = web.get("/api/manage/juniper")["devices"]
        web.post(f"/api/manage/juniper/devices/{device['id']}/revoke")
        self.assertEqual(till.stamp(code, 401)["code"], "not_paired")

    def test_guessing_is_limited(self):
        shop = self.shop()
        till = self.counter(shop)
        guess = {"staff_id": till.staff_id, "pin": "0000"}
        for _ in range(5):
            till.post("/api/counter/login", guess, 401)
        till.post("/api/counter/login", {**guess, "pin": "4826"}, 429)
        self.sql("UPDATE throttles SET started_at = now() - interval '6 minutes'")
        till.post("/api/counter/login", {**guess, "pin": "4826"})
        self.owner(shop)
        web, login = self.client(), {"email": "owner@example.com", "password": "nope"}
        for _ in range(8):
            web.post("/api/login", login, 401)
        web.post("/api/login", {**login, "password": PASSWORD}, 429)

    def test_browser_rules(self):
        self.shop()
        web = self.client()
        for headers, status in (({"Origin": "https://evil.example"}, 403), ({"Origin": "null"}, 403),
                                ({"Content-Type": "text/plain"}, 415)):
            web.post("/api/shops/juniper/join", {}, status, headers)
        self.assertEqual(web.http.post("/api/shops/juniper/join", json={}).status_code, 403)
        big = web.http.post("/api/shops/juniper/join", content=b"{" + b" " * 40000 + b"}",
                            headers={"Origin": "http://testserver", "Content-Type": "application/json"})
        self.assertEqual(big.status_code, 413)
        web.post("/api/shops/juniper/join", {"stamps": 9}, 422)
        for path in ("/login", "/s/juniper", "/counter", "/manage/juniper", "/admin", "/welcome", "/privacy"):
            page = web.get(path)
            self.assertIn("script-src 'self'", page.headers["content-security-policy"])
            self.assertEqual(page.headers["cache-control"], "no-store")
            self.assertNotRegex(page.text, r"<script(?![^>]*\bsrc=)|\bon\w+=|style=")
        for path in ("/app.py", "/.env", "/static/../app.py", "/static/%2e%2e/app.py", "/docs", "/openapi.json"):
            web.get(path, 404)
        self.assertEqual(web.get("/healthz"), {"ok": True})

    def test_production_settings_are_strict(self):
        with patch.dict(os.environ, {"TAPT_DEV": "1", "VERCEL": "1", "PGSSLMODE": "disable"}):
            self.assertFalse(config.dev())
            with self.assertRaises(RuntimeError):
                config.secret()
            with self.assertRaises(RuntimeError):
                config.public_url()
            os.environ.update(TAPT_SECRET="s" * 40, TAPT_URL="https://cards.example/")
            try:
                self.shop()
                web = self.client()
                web.post("/api/shops/juniper/join", {}, 403)  # A plain http origin.
                response = web.http.post("/api/shops/juniper/join", json={}, headers={"Origin": "https://testserver"})
                cookie = response.headers["set-cookie"]
                for part in ("HttpOnly", "Secure", "Path=/api/shops/juniper"):
                    self.assertIn(part, cookie)
                self.assertIn("strict-transport-security", response.headers)
                self.assertEqual(config.public_url(), "https://cards.example")
                with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@db.example/x"}):
                    self.assertIn("sslmode=require", config.database_url())
            finally:
                os.environ.pop("TAPT_SECRET"), os.environ.pop("TAPT_URL")

    def test_database_outage_is_reported_plainly(self):
        self.shop()
        with patch.object(db, "pool", side_effect=db.Unavailable("secret-host refused")):
            answer = self.client().get("/api/shops/juniper", 503)
        self.assertNotIn("secret-host", answer["detail"])

    def test_expired_sessions(self):
        shop = self.shop()
        web, till = self.owner(shop), self.counter(shop)
        self.sql("UPDATE sessions SET expires_at = now() - interval '1 second'")
        web.get("/api/home", 401)
        till.stamp("ABCDEFGHJKLM", 401)
        self.assertIsNone(till.get("/api/counter")["staff"])
