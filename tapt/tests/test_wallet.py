"""Wallet cards from joining to the phone, against stand-in Apple and Google services."""
import base64
import datetime as dt
import io
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import jwt
from PIL import Image

from service import art, courier, db, issuers, ledger, outbox, shops, wallet
from service.config import ROOT
from tests.base import Case
from tests.stand_ins import DAY, Authority, Phone, World

APPLE, GOOGLE = "/api/shops/juniper/wallet/apple", "/api/shops/juniper/wallet/google"
CONTACT = {"address": "1 Main St, Leonia, NJ", "phone": "(201) 555-0123"}


class WalletCase(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.world = World().start()
        cls.addClassCleanup(cls.world.stop)

    def setUp(self):
        super().setUp()
        self.world.reset()

    def ready(self, slug="juniper", apple=True, google=False, **data):
        """A shop with Wallet on, a connection, a counter and a customer who has joined."""
        self.boss = self.operator()
        if apple:
            self.world.connect_apple(self.boss)
        if google:
            self.world.connect_google(self.boss)
        shop = self.shop(slug, **{**CONTACT, **data})
        self.boss.post(f"/api/admin/shops/{slug}/wallet", {"on": True})
        self.till, self.web = self.counter(shop), self.client()
        self.held = self.web.post(f"/api/shops/{slug}/join", {"name": "Ana Diaz", "email": "ana@example.com"})["card"]["code"]
        return shop

    def phone(self, web=None, token="ab" * 32, path=APPLE, device="d1e2v3"):
        phone = Phone(web or self.web, self.world.authority, token, device).add(path)
        self.assertEqual(phone.register(), 201)
        return phone

    def send(self):
        """What the counter page does after each action."""
        return self.till.post("/api/counter/send", {})["sent"]

    def passes(self):
        return self.sql("SELECT * FROM wallet_passes ORDER BY id")

    def later(self, seconds):
        self.sql("UPDATE wallet_passes SET due_at = due_at - make_interval(secs => %s)", (seconds,))


class Connecting(WalletCase):
    def test_apple_from_request_to_ready(self):
        boss = self.operator()
        self.assertEqual(boss.get("/api/home")["wallet"]["shared"]["apple"]["state"], "none")
        first = boss.post("/api/admin/wallet/apple/request", {})
        self.assertEqual(first["name"], "wallet.certSigningRequest")
        # Losing the file is harmless: the next one is for the same key.
        made = self.world.authority.pass_certificate(boss.post("/api/admin/wallet/apple/request", {})["file"])
        self.assertEqual(boss.get("/api/home")["wallet"]["shared"]["apple"]["state"], "waiting")
        done = boss.post("/api/admin/wallet/apple/certificate", {"file": base64.b64encode(made).decode()})
        self.assertEqual((done["state"], done["identifier"], done["renew"]), ("ready", "pass.com.example.cards", False))
        stored, = self.sql("SELECT * FROM wallet_issuers")
        self.assertNotIn("PRIVATE KEY", str(stored))
        self.assertNotIn("PRIVATE", json.dumps(boss.get("/api/home")))

    def test_unusable_certificates(self):
        boss = self.operator()
        request = boss.post("/api/admin/wallet/apple/request", {})["file"]
        make = self.world.authority.pass_certificate

        def refused(raw, code, status=422):
            answer = boss.post("/api/admin/wallet/apple/certificate", {"file": base64.b64encode(raw).decode()}, status)
            self.assertEqual(answer["code"], code)

        refused(b"not a certificate", "bad_certificate")
        refused(b"", "bad_certificate")
        refused(make(request, identifier="com.example.app"), "bad_certificate")
        refused(make(request, team="lower"), "bad_certificate")
        refused(make(request, life=-DAY), "bad_certificate")
        refused(Authority().pass_certificate(request), "bad_certificate")
        other = boss.post("/api/admin/wallet/apple/request", {"shop": self.shop()["slug"]})["file"]
        refused(make(other), "wrong_request", 409)
        boss.post("/api/admin/wallet/apple/certificate", {"file": "%%%"}, 422)
        self.assertEqual(boss.get("/api/home")["wallet"]["shared"]["apple"]["state"], "waiting")

    def test_real_apple_authorities_are_included(self):
        with patch.object(issuers, "authorities", self.world.patches[0].temp_original):
            names = [c.subject.rfc4514_string() for c in issuers.authorities()]
        self.assertGreaterEqual(len(names), 3)
        self.assertTrue(all("Apple Worldwide Developer Relations" in name for name in names))

    def test_renewing(self):
        self.ready()
        phone = self.phone()
        self.sql("UPDATE wallet_issuers SET expires_at = now() + interval '9 days'")
        home = self.boss.get("/api/home")["wallet"]
        self.assertTrue(home["shared"]["apple"]["renew"])
        self.assertEqual(len(home["attention"]), 1)
        self.sql("UPDATE wallet_issuers SET expires_at = now() - interval '1 day'")
        self.assertEqual(self.boss.get("/api/home")["wallet"]["shared"]["apple"]["state"], "expired")
        self.assertFalse(self.web.get("/api/shops/juniper")["wallet"]["apple"])
        self.till.stamp(self.held)
        self.assertEqual(self.send(), 0)
        waiting, = self.passes()
        self.assertEqual((waiting["attempts"], waiting["due_at"] is None), (0, False))  # Kept, and no tries wasted.
        request = self.boss.post("/api/admin/wallet/apple/request", {})["file"]
        wrong = self.world.authority.pass_certificate(request, identifier="pass.com.example.other")
        self.assertEqual(self.boss.post("/api/admin/wallet/apple/certificate", {"file": base64.b64encode(wrong).decode()},
                                        409)["code"], "identity_locked")
        self.world.connect_apple(self.boss)
        self.assertEqual(self.send(), 1)
        self.assertTrue(phone.pushed())
        self.assertEqual(phone.says("balance"), "1/8")

    def test_new_secret_can_reconnect(self):
        self.ready()
        phone = self.phone()
        with patch.dict("os.environ", {"TAPT_SECRET": "a different secret, long enough to be used"}):
            issuers._apple.cache_clear()
            self.assertFalse(self.web.get("/api/shops/juniper")["wallet"]["apple"])
            self.assertEqual(self.web.get(APPLE, 303).headers["location"], "/s/juniper?wallet=sorry")
            with db.tx() as conn:
                self.assertIn("TAPT_SECRET", issuers.attention(conn)[0]["problem"])
                self.assertIn("TAPT_SECRET", issuers.overview(conn, None)["apple"]["problem"])
            self.boss.post("/api/logout")
            self.sql("TRUNCATE accounts CASCADE")
            self.world.connect_apple(self.operator())
            phone.modified = None
            self.assertTrue(phone.fetch())  # The pass's own token didn't depend on the old secret.

    def test_google(self):
        boss = self.operator()
        self.assertEqual(self.world.connect_google(boss)["state"], "ready")
        google = self.world.google
        body = {"issuer": google.issuer, "file": google.file}
        for change in ({"file": "{}"}, {"file": "no"}, {"file": "[]"}, {"issuer": "9999999"},
                       {"file": json.dumps({**json.loads(google.file), "private_key": "x"})}):
            boss.post("/api/admin/wallet/google", {**body, **change}, 422)
        google.fail["token"] = 400
        self.assertEqual(self.world.connect_google(boss, status=422)["code"], "bad_account")
        self.assertNotIn("PRIVATE KEY", str(self.sql("SELECT * FROM wallet_issuers")))


class Offering(WalletCase):
    def offered(self):
        return {name: on for name, on in self.web.get("/api/shops/juniper")["wallet"].items() if name != "badges"}

    def test_buttons_need_everything_in_place(self):
        shop = self.ready(google=True)
        self.assertEqual(self.offered(), {"apple": True, "google": True})
        for undo, change in (("wallet=true", "wallet=false"), ("status='active'", "status='paused'"),
                             ("address='1 Main St'", "address=''"), ("phone='2015550123'", "phone=''")):
            self.sql(f"UPDATE shops SET {change}")
            self.assertEqual(self.offered(), {"apple": False, "google": False}, change)
            for path in (APPLE, GOOGLE):
                self.assertEqual(self.web.get(path, 303).headers["location"], "/s/juniper?wallet=sorry")
            self.sql(f"UPDATE shops SET {undo}")
        self.assertEqual(self.passes(), [])
        self.assertEqual(self.client().get(APPLE, 303).headers["location"], "/s/juniper?wallet=sorry")
        self.assertEqual(self.offered(), {"apple": True, "google": True})

    def test_own_connection_comes_first(self):
        self.ready()
        before = self.phone()
        self.world.connect_apple(self.boss, "juniper", identifier="pass.com.juniper.card")
        # A saved card keeps the identity it was made with. A new one uses the shop's own.
        self.assertEqual(Phone(self.web, self.world.authority, "cd" * 32).add(APPLE).data["passTypeIdentifier"],
                         before.data["passTypeIdentifier"])
        bo = self.client()
        bo.post("/api/shops/juniper/join")
        self.assertEqual(self.phone(bo, "ef" * 32, device="bo").data["passTypeIdentifier"], "pass.com.juniper.card")
        self.till.stamp(self.held)
        self.assertEqual(self.send(), 1)
        self.assertEqual(self.world.apns.pushes[-1]["apns-topic"], "pass.com.example.cards")

    def test_shop_details(self):
        self.ready()
        path = "/api/manage/juniper/settings"
        saved = self.boss.post(path, {"location": "(40.8126, -73.9626)", "contact_email": "Hi@Juniper.example"})["shop"]
        self.assertEqual((saved["location"], saved["contact_email"]), ("40.8126, -73.9626", "hi@juniper.example"))
        for bad in ({"location": "Main St"}, {"location": "91, 0"}, {"location": "0, 0"}, {"phone": "call us"},
                    {"contact_email": "nope"}, {"address": "x" * 201}):
            self.boss.post(path, bad, 422)
        self.assertEqual(self.boss.post(path, {"location": ""})["shop"]["location"], "")
        self.assertNotIn("contact_email", self.web.get("/api/shops/juniper")["shop"])


class ApplePass(WalletCase):
    def test_punch_card(self):
        self.ready(location="40.8126, -73.9626", menu_url="https://example.com/?a=1&b=2")
        self.till.stamp(self.held)
        phone = self.phone()
        data, card = phone.data, phone.data["storeCard"]
        self.assertEqual(data["barcodes"][0]["message"], self.held)
        self.assertEqual(data["webServiceURL"], "http://testserver/wallet/apple")
        self.assertEqual((data["organizationName"], data["backgroundColor"]), ("Juniper", "rgb(21, 56, 33)"))
        self.assertEqual(card["headerFields"], [{"key": "balance", "label": "STAMPS", "value": "1/8"}])
        self.assertEqual((card["secondaryFields"][0]["label"], phone.says()), ("FREE COFFEE", "7 stamps to go"))
        self.assertEqual(data["locations"][0]["longitude"], -73.9626)
        self.assertTrue(data["sharingProhibited"])
        self.assertIn(f"/s/juniper#{self.held}", phone.says("web"))
        self.assertIn("a=1&amp;b=2", phone.files["pass.json"].decode())
        for private in ("Ana", "Diaz", "ana@example.com"):
            self.assertNotIn(private, phone.files["pass.json"].decode())
        self.assertNotIn(self.held, data["serialNumber"].upper())
        for name, size in (("icon@3x.png", (87, 87)), ("strip.png", (375, 144)), ("strip@2x.png", (750, 288)), ("strip@3x.png", (1125, 432))):
            self.assertEqual(Image.open(io.BytesIO(phone.files[name])).size, size)
        lettered = Image.open(io.BytesIO(phone.files["logo.png"]))  # The name in the shop's lettering stands in until there's a logo.
        self.assertTrue(60 < lettered.width <= 160 and lettered.height == 50, lettered.size)
        self.assertNotIn("logoText", data)
        with db.tx() as conn:
            shops.set_logo(conn, 1, (ROOT / "tools" / "juniper.png").read_bytes())
        phone.fetch()
        self.assertLessEqual(Image.open(io.BytesIO(phone.files["logo@2x.png"])).height, 100)

    def test_reward_ready(self):
        self.ready(goal=2, wait_minutes=0)
        phone = self.phone()
        for stamps, line in ((1, "1 stamp to go"), (2, "Free coffee ready"), (3, "Free coffee ready"), (4, "2 rewards ready")):
            self.till.stamp(self.held)
            self.send()
            self.assertTrue(phone.pushed())
            self.assertEqual(phone.says(), line)
        self.till.redeem(self.held)
        self.till.redeem(self.held)
        phone.pushed()
        self.assertEqual((phone.says(), phone.says("balance")), ("2 stamps to go", "0/2"))

    def test_points_card(self):
        self.ready(kind="points", prizes=[{"name": "Free coffee", "cost": 50}, {"name": "Free lunch", "cost": 1200}])
        phone = self.phone()
        self.assertEqual((phone.says("balance"), phone.says()), ("0", "50 points to go"))
        for amount, balance, line in (("49.99", "49", "1 point to go"), ("1", "50", "Free coffee ready"),
                                      ("1,200".replace(",", ""), "1,250", "Free lunch ready")):
            self.till.stamp(self.held, amount=amount)
            phone.fetch()
            self.assertEqual((phone.says("balance"), phone.says()), (balance, line))
        self.assertIn("Free lunch: 1,200 points", phone.says("how"))

    def test_awkward_names(self):
        self.ready(name="Ω <b>\"Café\" & 100% %@", reward="50% off %@")
        phone = self.phone()
        self.till.stamp(self.held)
        phone.fetch()
        self.assertEqual(phone.data["organizationName"], "Ω <b>\"Café\" & 100% %@")
        field, = phone.data["storeCard"]["secondaryFields"]
        self.assertEqual((field["changeMessage"], field["value"]), ("%@", "7 stamps to go"))

    def test_pictures_are_bounded(self):
        shop = self.ready(google=True)
        with db.tx() as conn:
            shop = shops.by_slug(conn, "juniper")
            tag = art.tag(shop, [])
        web = self.client()
        kept = web.get(f"/wallet/art/juniper/{tag}/8-0.png")
        self.assertIn("immutable", kept.headers["cache-control"])
        self.assertEqual(Image.open(io.BytesIO(kept.content)).size, art.HERO)
        old = web.get("/wallet/art/juniper/old/0-0.png", 302).headers
        self.assertEqual(old["location"], f"/wallet/art/juniper/{tag}/0-0.png")
        self.assertNotIn("immutable", old["cache-control"])
        web.get("/wallet/art/juniper/old/9-9.png", 404)
        self.shop("plain")
        web.get("/wallet/logo/plain/x.png", 404)  # A shop that never had wallet cards has no pictures.
        for bad in ("9-0", "-1-0", "0-1"):
            web.get(f"/wallet/art/juniper/{tag}/{bad}.png", 404)
        self.assertEqual(Image.open(io.BytesIO(web.get(f"/wallet/logo/juniper/{tag}.png").content)).size, (660, 660))
        looks = [{"style": style, "fill": "gradient", "color2": "#ffffff", "shape": shape} for style in ("icons", "dots", "number") for shape in ("round", "square")]
        for kind, goals in (("punch", range(2, 21)), ("points", (1, 10))):
            for n in goals:
                self.assertLess(len(art.pairs({**shop, "kind": kind, "goal": n}, [{"cost": 7 * (i + 1)} for i in range(n)])), 60)
                sample = {**shop, "kind": kind, "goal": n, **looks[n % 6]}
                prizes = [{"cost": 5 * (i + 1)} for i in range(n)]
                for card in ({"stamps": n, "points": 0}, {"stamps": 0, "points": 10**6}):
                    self.assertIn(art.progress(sample, prizes, card), art.pairs(sample, prizes))
                    art.strip(art.look(sample, prizes), *art.progress(sample, prizes, card), scale=.1)
        prizes = [{"cost": 7}, {"cost": 50}, {"cost": 93}]
        every = {art.progress({"kind": "points"}, prizes, {"points": n}) for n in range(200)}
        self.assertEqual(art.pairs({"kind": "points"}, prizes), every)


class Updating(WalletCase):
    def test_a_stamp_reaches_the_phone(self):
        self.ready()
        phone = self.phone()
        self.assertFalse(self.till.get("/api/counter").get("send"))
        self.assertTrue(self.till.stamp(self.held)["send"])
        self.assertEqual(self.send(), 1)
        push, = self.world.apns.pushes
        self.assertEqual((push["token"], json.loads(push["body"])), (phone.push_token, {}))
        self.assertEqual((push["apns-topic"], push["apns-push-type"], push["apns-priority"]),
                         ("pass.com.example.cards", "background", "5"))
        self.assertTrue(phone.pushed())
        self.assertEqual(phone.says(), "7 stamps to go")
        self.assertEqual(phone.data["storeCard"]["secondaryFields"][0]["changeMessage"], "%@")
        self.assertEqual(self.send(), 0)
        self.assertFalse(phone.fetch())  # Nothing new, so nothing is downloaded.
        self.assertEqual(self.boss.get("/api/manage/juniper")["wallet"]["saved"], 1)

    def test_two_changes_in_one_second_are_both_seen(self):
        self.ready()
        phone = self.phone()
        for count in range(1, 6):
            self.till.stamp(self.held)
            self.assertTrue(phone.pushed())
            self.assertEqual(phone.says("balance"), f"{count}/8")
        self.assertEqual(self.send(), 1)  # Five changes, one push.
        self.assertEqual(len(self.world.apns.pushes), 1)

    def test_a_stamp_between_download_and_registration(self):
        self.ready()
        phone = Phone(self.web, self.world.authority, "ab" * 32).add(APPLE)
        self.till.stamp(self.held)
        self.send()  # Nobody is registered yet.
        self.assertEqual(self.world.apns.pushes, [])
        self.assertEqual(phone.register(), 201)
        self.assertEqual(self.send(), 1)
        self.assertTrue(phone.pushed())
        self.assertEqual(phone.says("balance"), "1/8")

    def test_undo_and_shop_changes(self):
        shop = self.ready()
        phone = self.phone()
        event = self.till.stamp(self.held)["event_id"]
        self.till.undo(event)
        phone.pushed()
        self.assertEqual(phone.says("balance"), "0/8")
        self.send()
        settings = {"color": "#39234e", "reward": "Free tea", "location": "40.1, -73.2"}
        self.boss.post("/api/manage/juniper/settings", settings)
        self.assertEqual(self.boss.post("/api/manage/juniper/send", {})["sent"], 1)
        phone.pushed()
        self.assertEqual((phone.data["backgroundColor"], phone.data["storeCard"]["secondaryFields"][0]["label"]),
                         ("rgb(57, 35, 78)", "FREE TEA"))
        # A change to the whole shop never buzzes anyone's phone.
        self.assertNotIn("changeMessage", phone.data["storeCard"]["secondaryFields"][0])
        self.boss.post("/api/manage/juniper/settings", {**settings, "wait_minutes": 5})
        self.assertEqual(self.boss.post("/api/manage/juniper/send", {})["sent"], 0)
        self.boss.post("/api/admin/shops/juniper/status", {"status": "paused"})
        phone.pushed()
        self.assertEqual(phone.says(), "Paused right now")

    def test_replaced_card(self):
        self.ready()
        phone = self.phone()
        self.till.stamp(self.held)
        phone.pushed()
        member = self.sql("SELECT id FROM members")[0]["id"]
        new = self.till.post("/api/counter/replace", {"member_id": member, "key": uuid.uuid4().hex})
        self.assertTrue(new["send"])
        self.assertEqual(self.send(), 1)
        self.assertTrue(phone.pushed())
        self.assertTrue(phone.data["voided"])
        self.assertNotIn("barcodes", phone.data)
        whole = phone.files["pass.json"].decode()
        self.assertNotIn(new["card"]["code"], whole)
        self.assertNotIn(self.held, whole)
        # The finder's browser can't make another one, and later stamps don't reach the old pass.
        self.assertEqual(self.web.get(APPLE, 303).headers["location"], "/s/juniper?wallet=sorry")
        fresh = self.client()
        fresh.post("/api/shops/juniper/open", {"code": new["card"]["code"]})
        other = self.phone(fresh, "cd" * 32, device="new")
        self.assertNotEqual(other.data["serialNumber"], phone.data["serialNumber"])
        self.assertEqual((other.says("balance"), other.data["barcodes"][0]["message"]), ("1/8", new["card"]["code"]))
        self.till.stamp(new["card"]["code"])
        self.assertEqual(self.send(), 1)
        self.assertEqual(self.world.apns.pushes[-1]["token"], "cd" * 32)
        self.assertFalse(phone.fetch())
        self.assertEqual(self.boss.get("/api/manage/juniper")["wallet"]["saved"], 1)

    def test_a_replaced_card_cannot_slip_out_in_the_gap(self):
        """Replace the card at the worst moments: as the old phone asks for a pass, and as it downloads one."""
        for path in (APPLE, GOOGLE):
            shop = self.ready(google=True) if path == APPLE else self.sql("SELECT * FROM shops")[0]
            member, = self.sql("SELECT * FROM members")
            find = ledger.find

            def replaced_after_finding(conn, *args):
                found = find(conn, *args)
                with db.tx() as other:
                    self.new = ledger.replace(other, ledger.Actor(shop["id"]), member["id"], uuid.uuid4().hex)["card"]["code"]
                return found

            with patch.object(ledger, "find", replaced_after_finding):
                self.assertEqual(self.web.get(path, 303).headers["location"], "/s/juniper?wallet=sorry")
            self.assertEqual(self.passes(), [])
            self.web.post("/api/shops/juniper/open", {"code": self.new})
        phone = self.phone()
        real, codes = wallet.rows, []

        def replaced_while_loading(conn, query, args=()):
            found = real(conn, query, args)
            if "FROM wallet_passes" in query and not codes:
                codes.append(None)
                slow = threading.Thread(target=lambda: codes.append(self.till.post(
                    "/api/counter/replace", {"member_id": member["id"], "key": uuid.uuid4().hex})["card"]["code"]))
                slow.start()
                slow.join(.5)
                self.assertTrue(slow.is_alive())  # It has to wait for the pass being drawn.
                codes.append(slow)
            return found

        with patch.object(wallet, "rows", replaced_while_loading):
            phone.fetch()
        codes[1].join()
        self.assertEqual(phone.data["barcodes"][0]["message"], self.new)
        phone.fetch()
        self.assertTrue(phone.data["voided"])
        self.assertNotIn(codes[2], phone.files["pass.json"].decode())

    def test_lowered_goal(self):
        self.ready()
        phone = self.phone()
        for _ in range(6):
            self.till.stamp(self.held)
        self.boss.post("/api/manage/juniper/settings", {"goal": 5})
        phone.fetch()
        self.assertEqual((phone.says(), phone.says("balance")), ("Yours with your next stamp", "5/5"))

    def test_phones_come_and_go(self):
        self.ready()
        phone = self.phone()
        self.assertEqual(phone.register(), 200)
        phone.push_token = "cd" * 32  # Apple gave the phone a new address.
        self.assertEqual(phone.register(), 200)
        watch = self.phone(token="ef" * 32, device="watch")
        self.assertEqual(watch.data["serialNumber"], phone.data["serialNumber"])
        self.world.apns.answers["ef" * 32] = (410, "Unregistered")
        self.till.stamp(self.held)
        self.assertEqual(self.send(), 1)
        self.assertEqual({push["token"] for push in self.world.apns.pushes}, {"cd" * 32, "ef" * 32})
        self.assertEqual([row["device"] for row in self.sql("SELECT device FROM wallet_devices")], ["d1e2v3"])
        self.assertEqual(phone.unregister(), 200)
        self.assertEqual(self.boss.get("/api/manage/juniper")["wallet"]["saved"], 0)
        for n in range(25):
            self.phone(token=f"{n:064x}", device=f"many-{n}")
        self.assertEqual(self.sql("SELECT count(*) AS n FROM wallet_devices")[0]["n"], 20)

    def test_strangers_learn_nothing(self):
        self.ready()
        phone = self.phone()
        self.assertEqual(phone.register(Authorization="ApplePass wrong"), 401)
        self.assertEqual(phone.register(Authorization="ApplePass é".encode()), 401)
        web, base = self.client(), phone.base
        serial, kind = phone.data["serialNumber"], phone.data["passTypeIdentifier"]
        for path in (f"{base}/passes/{kind}/{serial}", f"{base}/passes/{kind}/{'0' * 32}"):
            self.assertEqual(web.get(path, 401)["code"], "unauthorized")
        answer = web.http.get(f"{base}/passes/pass.other/{serial}", headers=phone.headers)
        self.assertEqual(answer.status_code, 401)
        web.get(f"{base}/devices/someone/registrations/{kind}", 204)
        for tag in ("abc", "-1", "9" * 17, "9" * 40):
            self.assertIn(web.http.get(phone.place, params={"passesUpdatedSince": tag}).status_code, (200, 204))
        for body in ({"pushToken": "../../x"}, {"pushToken": ""}, {}):
            self.assertIn(web.http.post(f"{phone.place}/{serial}", json=body, headers=phone.headers).status_code, (400, 422))
        with self.assertLogs("tapt.wallet", "WARNING") as seen:
            self.assertEqual(web.http.post(f"{base}/log", json={"logs": ["bad\nthing" * 200] * 12}).status_code, 200)
        self.assertEqual(len(seen.output), 5)
        self.assertNotIn("\n", seen.output[0])
        self.assertLess(len(seen.output[0]), 400)

    def test_schedule_needs_its_secret(self):
        self.ready()
        self.phone()
        self.till.stamp(self.held)
        path, secret = "/api/cron/wallet", "s" * 32
        get = lambda value: self.client().http.get(path, headers={"Authorization": value})
        self.assertEqual(get("Bearer ").status_code, 401)
        with patch.dict("os.environ", {"CRON_SECRET": secret}):
            self.assertEqual(get("Bearer wrong").status_code, 401)
            self.assertEqual(get(f"Bearer {secret}").json(), {"sent": 1})
        self.assertEqual(len(self.world.apns.pushes), 1)


class Failing(WalletCase):
    def test_the_counter_never_touches_the_network(self):
        self.ready(google=True)
        self.phone()
        self.web.get(GOOGLE, 303)
        with patch("httpx.AsyncClient", side_effect=AssertionError("the counter went to the network")):
            event = self.till.stamp(self.held)["event_id"]
            self.till.undo(event)
            self.boss.post("/api/manage/juniper/settings", {"color": "#112233"})
        self.assertEqual(self.send(), 2)

    def test_retries_slow_down_then_stop(self):
        self.ready()
        phone = self.phone()
        self.world.apns.answers[phone.push_token] = (503, "ServiceUnavailable")
        self.till.stamp(self.held)
        with self.assertLogs("tapt.wallet", "WARNING"):
            waits = []
            for _ in range(courier.TRIES):
                self.assertEqual(self.send(), 0)
                row = self.sql("SELECT attempts, extract(epoch FROM due_at - now())::int AS wait FROM wallet_passes")[0]
                waits.append(row["wait"])
                self.later(10**6)
        self.assertEqual([round(w / 10) * 10 for w in waits[:4]], [30, 60, 120, 240])
        self.assertIsNone(waits[-1])
        self.world.apns.answers.clear()
        self.assertEqual(self.send(), 0)
        self.till.stamp(self.held)  # The next visit starts afresh, with the newest balance.
        self.assertEqual(self.send(), 1)
        phone.pushed()
        self.assertEqual(phone.says("balance"), "2/8")

    def test_refused_certificate_is_shown_to_the_operator(self):
        self.ready()
        phone = self.phone()
        self.world.apns.answers[phone.push_token] = (403, "BadCertificate")
        self.till.stamp(self.held)
        with self.assertLogs("tapt.wallet", "WARNING"):
            self.send()
        self.assertIn("BadCertificate", self.boss.get("/api/home")["wallet"]["attention"][0]["problem"])
        # A card nobody has on a phone proves nothing about the certificate.
        bo = self.client()
        code = bo.post("/api/shops/juniper/join")["card"]["code"]
        bo.http.get(APPLE)
        self.till.stamp(code)
        self.assertEqual(self.send(), 1)
        self.assertEqual(len(self.boss.get("/api/home")["wallet"]["attention"]), 1)
        self.world.apns.answers.clear()
        self.later(60)
        self.assertEqual(self.send(), 1)
        self.assertEqual(self.boss.get("/api/home")["wallet"]["attention"], [])

    def test_apple_unreachable(self):
        self.ready(google=True)
        self.phone()
        self.web.get(GOOGLE, 303)
        self.till.stamp(self.held)
        with patch.object(courier, "APNS", "https://127.0.0.1:1"), self.assertLogs("tapt.wallet", "WARNING"):
            self.assertEqual(self.send(), 1)  # Google's card still updates.

    def test_change_during_a_send_stays_due(self):
        self.ready()
        phone = self.phone()
        self.world.apns.hook = lambda token: (setattr(self.world.apns, "hook", None), self.till.stamp(self.held))
        self.till.stamp(self.held)
        with db.tx() as conn:
            claimed = courier._claim(conn)
        self.assertEqual(self.send(), 0)  # Someone else holds it.
        self.till.stamp(self.held)
        self.assertEqual(self.send(), 0)  # Still theirs, and still due.
        courier._finish(claimed, {claimed[0]["id"]: {}})
        self.assertTrue(self.passes()[0]["due_at"])
        self.assertEqual(self.send(), 2)  # The hook stamps once more during this send, so it goes twice.
        self.assertEqual(len(self.world.apns.pushes), 2)
        self.assertIsNone(self.passes()[0]["due_at"])
        phone.pushed()
        self.assertEqual(phone.says("balance"), "3/8")

    def test_a_slow_old_send_cannot_have_the_last_word(self):
        self.ready(apple=False, google=True)
        self.web.get(GOOGLE, 303)
        for results in ([{}, {}], [courier.Trouble("timed out"), {}]):
            for old_first in (True, False):
                claims = []
                for _ in range(2):  # The first is so slow that its hold runs out and a second sender starts.
                    self.till.stamp(self.held)
                    self.freed()
                    with db.tx() as conn:
                        claims += courier._claim(conn)
                pairs = list(zip(claims, results))
                with patch.object(courier.log, "warning"):
                    for entry, result in pairs if old_first else reversed(pairs):
                        courier._finish([entry], {entry["id"]: result})
                row, = self.sql("SELECT due_at <= now() AS due FROM wallet_passes")
                self.assertTrue(row["due"], (results, old_first))
                self.assertEqual(self.send(), 1)
                self.assertIsNone(self.passes()[0]["due_at"])
        self.assertEqual(self.card_balance(), "0/8")

    def freed(self):
        self.sql("UPDATE wallet_passes SET busy_until = now() - interval '1 second' WHERE busy_until IS NOT NULL")

    def test_two_senders_push_once_per_change(self):
        self.ready()
        self.phone()
        self.world.apns.hook = lambda token: time.sleep(.2)
        self.till.stamp(self.held)
        with ThreadPoolExecutor(3) as crowd:
            senders = [crowd.submit(courier.send_due, "http://testserver", 3) for _ in range(2)]
            time.sleep(.1)
            self.till.stamp(self.held)
            crowd.submit(courier.send_due, "http://testserver", 3)
            for sender in senders:
                sender.result()
        self.assertLessEqual(len(self.world.apns.pushes), 2)
        self.assertIsNone(self.passes()[0]["due_at"])

    def test_slow_google_neither_blocks_apple_nor_runs_over(self):
        self.ready(google=True)
        self.phone()
        self.web.get(GOOGLE, 303)
        self.till.stamp(self.held)
        self.google_slow = lambda method, kind: time.sleep(1.5)
        self.world.google.hook = self.google_slow
        with patch.object(courier, "LIMIT", .6), self.assertLogs("tapt.wallet", "WARNING") as seen:
            began = time.monotonic()
            self.assertEqual(self.send(), 1)
            self.assertLess(time.monotonic() - began, 1.4)
        self.assertIn("ran out of time", seen.output[0])
        due = {row["platform"]: row["due_at"] for row in self.passes()}
        self.assertIsNone(due["apple"])
        self.assertTrue(due["google"])

    def test_one_bad_phone_does_not_stop_the_others(self):
        self.ready()
        self.phone(token="aa" * 32, device="a")
        self.phone(token="bb" * 32, device="b")
        self.phone(token="cc" * 32, device="c")
        self.world.apns.answers.update({"aa" * 32: (500, "InternalServerError"), "bb" * 32: (410, "Unregistered")})
        self.till.stamp(self.held)
        with self.assertLogs("tapt.wallet", "WARNING"):
            self.send()
        self.assertEqual({push["token"][:2] for push in self.world.apns.pushes}, {"aa", "bb", "cc"})
        self.assertEqual({row["device"] for row in self.sql("SELECT device FROM wallet_devices")}, {"a", "c"})

    def test_reconnecting_during_a_failing_send(self):
        self.ready()
        phone = self.phone()
        self.world.apns.answers[phone.push_token] = (403, "BadCertificate")
        failures = []

        def reconnect():
            try:
                for _ in range(6):
                    self.world.connect_apple(self.boss)
            except Exception as error:
                failures.append(error)

        other = threading.Thread(target=reconnect)
        other.start()
        with patch.object(courier.log, "warning"):
            while other.is_alive():
                self.till.stamp(self.held)
                self.till.post("/api/counter/send", {})
        other.join()
        self.assertEqual(failures, [])

    def card_balance(self):
        found, = self.world.google.objects.values()
        return found["loyaltyPoints"]["balance"]["string"]

    def test_sender_that_dies(self):
        self.ready()
        self.phone()
        self.till.stamp(self.held)
        with db.tx() as conn:
            self.assertEqual(len(courier._claim(conn)), 1)
        self.assertEqual(self.send(), 0)
        self.freed()
        self.assertEqual(self.send(), 1)
        self.till.stamp(self.held)
        for _ in range(courier.TRIES):  # Cut off every time, so nobody ever reported a failure.
            self.freed()
            with db.tx() as conn:
                self.assertEqual(len(courier._claim(conn)), 1)
        self.freed()
        self.assertEqual(self.send(), 0)
        self.assertIsNone(self.passes()[0]["due_at"])

    def test_busy_shop(self):
        """Many cards, several counters, a shop change and three senders at once."""
        shop = self.ready(google=True)
        with db.tx() as conn:
            conn.execute("""INSERT INTO members(shop_id, code) SELECT %s, translate(upper(substr(md5(n::text), 1, 12)), '01', 'ZY')
                            FROM generate_series(1, 60) n""", (shop["id"],))
            conn.execute("""INSERT INTO wallet_passes(shop_id, member_id, issuer_id, platform, serial, token)
                SELECT m.shop_id, m.id, i.id, i.platform, md5(m.code || i.platform), 'token-' || m.id FROM members m, wallet_issuers i""")
            conn.execute("""INSERT INTO wallet_devices(device, pass_id, push_token)
                SELECT 'd' || id, id, md5(serial) || md5(token) FROM wallet_passes WHERE platform='apple'""")
        members = self.sql("SELECT id, code FROM members")
        actor, errors = ledger.Actor(shop["id"]), []

        def attempt(work):
            try:
                work()
            except Exception as error:
                errors.append(repr(error))

        def stamp(member):
            with db.tx() as conn:
                ledger.stamp(conn, actor, member["code"], uuid.uuid4().hex)

        def recolor(n):
            with db.tx() as conn:
                shops.update(conn, shop["id"], {"color": f"#1122{n:02x}"})

        jobs = [lambda m=m: stamp(m) for m in members * 3] + [lambda n=n: recolor(n) for n in range(10, 22)]
        jobs += [lambda: courier.send_due("http://testserver", 3)] * 3
        jobs.sort(key=lambda job: hash(id(job)) % 97)
        with ThreadPoolExecutor(7) as crowd:
            list(crowd.map(attempt, jobs))
        self.assertEqual(errors, [])
        courier.send_due("http://testserver", 20)
        self.assertEqual(self.sql("SELECT count(*) AS n FROM wallet_passes WHERE due_at IS NOT NULL")[0]["n"], 0)
        self.assertEqual({row["stamps"] for row in self.sql("SELECT stamps FROM members")}, {3})
        balances = {o["loyaltyPoints"]["balance"]["string"] for o in self.world.google.objects.values()}
        self.assertEqual((len(self.world.google.objects), balances), (len(members), {"3/8"}))
        look, = self.world.google.classes.values()
        self.assertEqual(look["hexBackgroundColor"], self.sql("SELECT color FROM shops")[0]["color"])


class GooglePass(WalletCase):
    def setUp(self):
        super().setUp()
        self.google = self.world.google

    def card(self):
        found, = self.google.objects.values()
        return found

    def test_saving_and_updating(self):
        self.ready(apple=False, google=True)
        link = self.web.get(GOOGLE, 303).headers["location"]
        self.assertTrue(link.startswith("https://pay.google.com/gp/v/save/"))
        self.assertLess(len(link), 1800)
        claims = jwt.decode(link.rsplit("/", 1)[1], self.google.key.public_key(), algorithms=["RS256"], audience="google")
        self.assertEqual((claims["iss"], claims["typ"]), (self.google.email, "savetowallet"))
        self.assertEqual(claims["payload"]["loyaltyObjects"][0]["id"], self.card()["id"])
        look, = self.google.classes.values()
        self.assertEqual((look["issuerName"], look["reviewStatus"]), ("Juniper", "UNDER_REVIEW"))
        for picture in (look["programLogo"], self.card()["heroImage"]):
            self.client().get(picture["sourceUri"]["uri"].removeprefix("http://testserver"))
        self.assertEqual(self.card()["barcode"]["value"], self.held)
        self.assertNotIn("Ana", json.dumps(self.card()))
        self.assertEqual(self.boss.get("/api/manage/juniper")["wallet"]["saved"], 0)

        self.google.saved.add(self.card()["id"])
        self.later(700)  # Ten minutes on, we ask whether it was saved.
        self.assertEqual(self.send(), 1)
        self.assertEqual(self.boss.get("/api/manage/juniper")["wallet"]["saved"], 1)
        self.assertEqual(self.google.messages, [])

        self.till.stamp(self.held)
        self.send()
        self.assertEqual(self.card()["loyaltyPoints"]["balance"]["string"], "1/8")
        (_, message), = self.google.messages
        self.assertEqual((message["body"], message["messageType"]), ("7 stamps to go", "TEXT_AND_NOTIFY"))
        classes = [call for call in self.google.calls if call[1] == "loyaltyClass" and call[0] != "GET"]
        self.assertEqual(len(classes), 2)  # Tried, then created, and never sent again unchanged.

        self.boss.post("/api/manage/juniper/settings", {"color": "#39234e", "goal": 5})
        self.boss.post("/api/manage/juniper/send", {})
        self.assertEqual(next(iter(self.google.classes.values()))["hexBackgroundColor"], "#39234e")
        self.assertEqual(self.card()["loyaltyPoints"]["balance"]["string"], "1/5")
        self.assertEqual(len(self.google.messages), 1)

    def test_alert_limit_never_blocks_the_card(self):
        self.ready(apple=False, google=True)
        self.web.get(GOOGLE, 303)
        for count in range(1, 6):
            self.till.stamp(self.held)
            self.assertEqual(self.send(), 1)
        self.assertEqual(len(self.google.messages), 3)
        self.assertEqual(self.card()["loyaltyPoints"]["balance"]["string"], "5/8")

    def test_replaced_card(self):
        self.ready(apple=False, google=True)
        self.web.get(GOOGLE, 303)
        self.till.post("/api/counter/replace", {"member_id": 1, "key": uuid.uuid4().hex})
        self.send()
        self.assertEqual(self.card()["state"], "EXPIRED")
        self.assertNotIn("barcode", self.card())
        self.assertNotIn(self.sql("SELECT code FROM members")[0]["code"], json.dumps(self.card()))

    def test_google_down(self):
        self.ready(apple=False, google=True)
        for part, status, problem in (("token", 500, False), ("loyaltyClass", 503, False), ("loyaltyObject", 403, True)):
            courier._tokens.clear()
            self.google.fail = {part: status}
            with self.assertLogs("tapt.wallet", "WARNING"):
                self.assertEqual(self.web.get(GOOGLE, 303).headers["location"], "/s/juniper?wallet=sorry")
            self.assertEqual(bool(self.boss.get("/api/home")["wallet"]["attention"]), problem, part)
        self.google.fail = {}
        self.assertIn("pay.google.com", self.web.get(GOOGLE, 303).headers["location"])
        self.assertEqual(len(self.passes()), 1)
