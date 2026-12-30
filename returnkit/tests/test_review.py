"""Faults found in the security review. Each test failed before its fix."""
import io
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import psycopg
from PIL import Image, PngImagePlugin

from service import auth, db, sign
from service.web import client_ip
from tests.base import PASSWORD, Case

NUL = "a\u0000b"


class Review(Case):
    def test_strangers_cannot_lock_someone_out(self):
        shop = self.shop()
        known, body = self.owner(shop), {"email": "owner@example.com", "password": PASSWORD}
        for n in range(61):
            try:
                auth.login("owner@example.com", "wrong password", "", f"10.0.0.{n}")
            except db.Refused as error:
                last = error.code
        self.assertEqual(last, "slow_down")
        self.client().post("/api/login", body, 429)
        known.post("/api/login", body)
        with db.tx() as conn:
            person = db.one(conn, "SELECT id FROM accounts")
            token = auth.welcome_link(conn, person["id"])
        fresh = self.client()
        fresh.post("/api/welcome/finish", {"token": token, "password": PASSWORD})
        self.client().post("/api/login", body)

    def test_ipv6_neighbours_share_a_limit(self):
        def ip(host):
            return client_ip(SimpleNamespace(client=SimpleNamespace(host=host), headers={}))
        self.assertEqual(ip("2001:db8:1:2::5"), ip("2001:db8:1:2:ffff::9"))
        self.assertNotEqual(ip("2001:db8:1:2::5"), ip("2001:db8:1:3::5"))
        self.assertEqual(ip("10.1.2.3"), "10.1.2.3")

    def test_an_owner_can_be_removed_from_one_shop(self):
        juniper, forma = self.shop(), self.shop("forma")
        web, boss = self.owner(juniper, forma), self.operator()
        person = self.sql("SELECT id FROM accounts WHERE role='owner'")[0]["id"]
        links = {s: web.post(f"/api/manage/{s}/devices", {"label": "Till"})["link"] for s in ("juniper", "forma")}
        boss.post(f"/api/admin/shops/juniper/owners/{person}/remove")
        web.get("/api/manage/juniper", 404)
        web.get("/api/manage/forma")
        pair = {s: link.split("#")[1] for s, link in links.items()}
        self.client().post("/api/counter/pair", {"token": pair["juniper"]}, 410)
        boss.post(f"/api/admin/shops/juniper/owners/{person}/remove", {}, 404)
        boss.post(f"/api/admin/accounts/{person}/access", {"allowed": False})
        self.client().post("/api/counter/pair", {"token": pair["forma"]}, 410)

    def test_a_member_without_an_email_can_be_erased(self):
        shop = self.shop()
        card = self.member(shop, name="Ana")["code"]
        web = self.owner(shop)
        found, = web.post("/api/manage/juniper/members/find", {"who": f" {card[:4]} {card[4:].lower()}"})["members"]
        web.post(f"/api/manage/juniper/members/{found['id']}/erase")
        self.assertEqual(self.sql("SELECT name FROM members"), [{"name": ""}])
        elsewhere = self.member(self.shop("forma"))["code"]
        self.assertEqual(web.post("/api/manage/juniper/members/find", {"who": elsewhere})["members"], [])

    def test_a_stuck_card_is_given_up_quickly(self):
        shop = self.shop()
        card, till = self.member(shop)["code"], self.counter(shop)
        with psycopg.connect(db.config.database_url()) as holder:
            holder.execute("SELECT 1 FROM members WHERE code=%s FOR UPDATE", (card,))
            began = time.monotonic()
            self.assertEqual(till.stamp(card, 503)["code"], "unavailable")
            self.assertLess(time.monotonic() - began, 7)
        till.stamp(card)

    def test_a_reset_beats_a_sign_in_already_under_way(self):
        shop = self.shop()
        self.owner(shop)
        till = self.counter(shop)
        self.sql("DELETE FROM sessions")
        real, checked, go = auth.check_secret, threading.Event(), threading.Event()

        def slow(value, stored):
            result = real(value, stored)
            checked.set()
            go.wait(5)
            return result

        web = self.client()
        for attempt, change in (
            (lambda: web.post("/api/login", {"email": "owner@example.com", "password": PASSWORD}, 401),
             "UPDATE accounts SET password_hash='00$00'"),
            (lambda: till.post("/api/counter/login", {"staff_id": till.staff_id, "pin": "4826"}, 401),
             "UPDATE staff SET pin_hash='00$00'")):
            checked.clear(), go.clear()
            with patch.object(auth, "check_secret", slow), ThreadPoolExecutor(1) as other:
                waiting = other.submit(attempt)
                self.assertTrue(checked.wait(5))
                self.sql(change)
                go.set()
                waiting.result()
        self.assertEqual(self.sql("SELECT count(*) AS n FROM sessions")[0]["n"], 0)

    def test_odd_text_is_refused_politely(self):
        shop = self.shop()
        web, till, boss, anyone = self.owner(shop), self.counter(shop), self.operator(), self.client()
        email = f"{NUL}@example.com"
        for who, path, body in (
            (anyone, "/api/shops/juniper/join", {"email": email}), (till, "/api/counter/find", {"email": email}),
            (web, "/api/manage/juniper/members/find", {"who": email}), (boss, "/api/admin/operators", {"email": email}),
            (boss, "/api/admin/operators", {"email": "ok@example.com", "name": NUL}),
            (web, "/api/manage/juniper/settings", {"timezone": NUL}), (anyone, "/api/login", {"email": email, "password": "x"})):
            who.post(path, body, 422)
        for path in ("/api/shops/%00", "/api/shops/%00/logo"):
            anyone.get(path, 422)
        anyone.post("/api/login", {"email": "a@example.com", "password": "x"}, 403, {"Origin": "https://["})

    def test_simultaneous_invites(self):
        self.shop()
        boss = self.operator()
        with ThreadPoolExecutor(4) as crowd:
            made = list(crowd.map(lambda _: boss.post("/api/admin/shops/juniper/owners", {"email": "new@example.com"},
                                                      (200, 409)), range(4)))
        self.assertEqual(sum("link" in result for result in made), 1)

    def test_made_up_shops_are_not_counted(self):
        for n in range(5):
            self.client().post(f"/api/shops/none-{n}/join", {}, 404)
        self.assertEqual(self.sql("SELECT count(*) AS n FROM throttles")[0]["n"], 0)

    def test_marketing_list_uses_the_shops_dates(self):
        shop = self.shop()
        self.member(shop, name="a;=1+1", email="a@example.com", marketing=True)
        self.sql("UPDATE members SET marketing_at='2026-12-31T02:30Z', joined_at='2026-12-31T02:30Z'")
        text = self.owner(shop).get("/api/manage/juniper/consent.csv").text
        self.assertIn('"a,=1+1",a@example.com,2026-12-30,2026-12-30', text)

    def test_signs_say_what_they_cannot_print(self):
        shop = self.shop(name="קפה טוב", reward="Free coffee ☕🍩")
        web = self.owner(shop)
        self.assertIn("ק", web.get("/api/manage/juniper")["sign_problem"])
        web.get("/api/manage/juniper/sign.pdf", 422)
        web.post("/api/manage/juniper/settings", {"name": "Café Łódź Кофе", "reward": "W" * 60})
        self.assertEqual(web.get("/api/manage/juniper")["sign_problem"], "")
        web.get("/api/manage/juniper/sign.pdf?size=a5")
        size, lines = sign._fit("W" * 60, "DejaVuSans-Bold", 30, 350, 2)
        self.assertTrue(all(sign.pdfmetrics.stringWidth(line, "DejaVuSans-Bold", size) <= 350 for line in lines))
        self.assertEqual("".join(lines), "W" * 60)

    def test_logos_lose_their_color_profile(self):
        raw = io.BytesIO()
        notes = PngImagePlugin.PngInfo()
        notes.add_text("Comment", "hidden words")
        Image.new("RGB", (40, 40), "red").save(raw, "PNG", icc_profile=b"hidden profile" * 40, pnginfo=notes)
        self.owner(self.shop()).upload("/api/manage/juniper/logo", raw.getvalue())
        kept = Image.open(io.BytesIO(self.client().get("/api/shops/juniper/logo").content))
        self.assertEqual(kept.info, {})

    def test_a_repeated_join_makes_one_card(self):
        self.shop()
        key = uuid.uuid4().hex
        first, again = (self.client().post("/api/shops/juniper/join", {"key": key})["card"]["code"] for _ in range(2))
        self.assertEqual(first, again)
        self.assertNotEqual(self.client().post("/api/shops/juniper/join")["card"]["code"], first)
        self.sql("UPDATE members SET joined_at = now() - interval '11 minutes'")
        self.client().post("/api/shops/juniper/join", {"key": key}, 409)

    def test_counters_stay_paired(self):
        till = self.counter(self.shop())
        self.assertIn("rk_device", till.get("/api/counter") and till.http.get("/api/counter").headers["set-cookie"])

    def test_wrong_pins_are_capped_for_the_day(self):
        shop = self.shop()
        till = self.counter(shop)
        day, right = auth._mac(f"pin-day:{till.staff_id}"), {"staff_id": till.staff_id, "pin": "4826"}
        till.post("/api/counter/login", {**right, "pin": "9999"}, 401)
        till.post("/api/counter/login", right)  # Correct ones don't count.
        self.assertEqual(self.sql("SELECT hits FROM throttles WHERE key=%s", (day,)), [{"hits": 1}])
        self.sql("UPDATE throttles SET hits=30 WHERE key=%s", (day,))
        self.assertIn("today", till.post("/api/counter/login", right, 429)["detail"])
        self.owner(shop).post(f"/api/manage/juniper/staff/{till.staff_id}", {"pin": "7391"})
        till.post("/api/counter/login", {**right, "pin": "7391"})
