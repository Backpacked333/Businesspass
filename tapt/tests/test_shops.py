"""Joining, settings, logos, the printable sign, totals and personal details."""
import csv
import io

from PIL import Image

from service import shops, sign
from tests.base import CODE, Case


def picture(kind="PNG", size=(900, 300)):
    out = io.BytesIO()
    Image.new("RGB", size, "#aa3311").save(out, kind)
    return out.getvalue()


class Shops(Case):
    def test_join_and_card_cookie(self):
        self.shop()
        web = self.client()
        self.assertIsNone(web.get("/api/shops/juniper")["card"])
        joined = web.post("/api/shops/juniper/join")
        self.assertRegex(joined["card"]["code"], CODE)
        self.assertIn("<svg", joined["card"]["qr"])
        # Pressing Join twice, or coming back later, keeps the same card.
        self.assertEqual(web.post("/api/shops/juniper/join"), joined)
        self.assertEqual(web.get("/api/shops/juniper"), joined)
        self.assertEqual(len(self.sql("SELECT id FROM members")), 1)
        phone = self.client()
        spaced = joined["card"]["code"].lower()
        phone.post("/api/shops/juniper/open", {"code": f"{spaced[:4]} {spaced[4:8]}-{spaced[8:]}"})
        self.assertEqual(phone.get("/api/shops/juniper"), joined)
        phone.post("/api/shops/juniper/open", {"code": "short"}, 422)
        self.sql("UPDATE members SET code='ABCDEFGHJKLM'")
        self.assertTrue(web.get("/api/shops/juniper")["lost"])
        web.get("/api/shops/nowhere", 404)

    def test_details_and_consent_are_optional(self):
        shop = self.shop()
        web = self.owner(shop)
        join = "/api/shops/juniper/join"
        self.client().post(join, {"email": "not-an-email"}, 422)
        self.client().post(join, {"name": "No consent", "email": "a@example.com"})
        self.client().post(join, {"name": "=HYPERLINK(1)", "email": "Bo@Example.com", "marketing": True})
        self.client().post(join, {"marketing": True})
        text = web.get("/api/manage/juniper/consent.csv").content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][:2], ["'=HYPERLINK(1)", "bo@example.com"])
        found, = web.post("/api/manage/juniper/members/find", {"who": "bo@example.com"})["members"]
        web.post(f"/api/manage/juniper/members/{found['id']}/erase")
        self.assertEqual(web.post("/api/manage/juniper/members/find", {"who": "bo@example.com"})["members"], [])
        self.assertEqual(web.get("/api/manage/juniper")["totals"]["members"], 3)
        self.assertEqual(self.sql("SELECT 1 FROM audit WHERE detail ILIKE '%%bo@%%'"), [])

    def test_operator_creates_a_shop(self):
        boss = self.operator()
        new = {"slug": "corner-cafe", "name": " Café  Ünal ", "goal": 6, "reward": "Free tea",
               "color": "#AA3311", "timezone": "Europe/London"}
        self.assertEqual(boss.post("/api/admin/shops", new)["slug"], "corner-cafe")
        self.assertEqual(boss.post("/api/admin/shops", new, 409)["code"], "slug_taken")
        for change, code in (({"slug": "a"}, "bad_slug"), ({"slug": "../x"}, "bad_slug"),
                             ({"slug": "admin"}, "bad_slug"), ({"color": "red"}, "bad_color"),
                             ({"goal": 1}, "invalid"), ({"goal": 21}, "invalid"), ({"name": " "}, "missing"),
                             ({"timezone": "Mars/Base"}, "bad_timezone")):
            self.assertEqual(boss.post("/api/admin/shops", {**new, "slug": "other", **change}, 422)["code"], code)
        public = self.client().get("/api/shops/corner-cafe")["shop"]
        self.assertEqual((public["name"], public["color"]), ("Café Ünal", "#aa3311"))
        self.assertNotIn("wait_minutes", public)
        boss.post("/api/admin/shops/corner-cafe/status", {"status": "paused"})
        self.assertEqual(boss.get("/api/home")["shops"][0]["status"], "paused")

    def test_settings(self):
        shop = self.shop()
        web, save = self.owner(shop), "/api/manage/juniper/settings"
        saved = web.post(save, {"menu_url": "https://example.com/menu", "goal": 5, "wait_minutes": 0,
                                "link_label": "Book", "link_url": "https://example.com/book"})["shop"]
        self.assertEqual((saved["goal"], saved["menu_url"]), (5, "https://example.com/menu"))
        self.assertEqual(web.post(save, {"menu_url": ""})["shop"]["menu_url"], "")
        for bad in ("http://example.com", "javascript:alert(1)", "https://user@example.com", "https://localhost",
                    "https://example.com:x/", "//example.com"):
            self.assertEqual(web.post(save, {"menu_url": bad}, 422)["code"], "bad_link", bad)
        web.post(save, {"link_label": "Only a label", "link_url": ""}, 422)
        web.post(save, {}, 422)
        web.post(save, {"status": "paused"}, 422)
        web.post(save, {"slug": "stolen"}, 422)

    def test_logo(self):
        web = self.owner(self.shop())
        url = "/api/manage/juniper/logo"
        for kind in ("PNG", "JPEG", "WEBP"):
            tag = web.upload(url, picture(kind))["logo_tag"]
        self.assertEqual(self.client().get("/api/shops/juniper")["shop"]["logo_tag"], tag)
        image = self.client().get(f"/api/shops/juniper/logo?v={tag}")
        self.assertIn("immutable", image.headers["cache-control"])
        with Image.open(io.BytesIO(image.content)) as logo:
            self.assertEqual((logo.format, logo.size), ("PNG", (512, 171)))
        for bad in (b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"GIF89a", picture()[:200]):
            self.assertEqual(web.upload(url, bad, 422)["code"], "bad_logo")
        self.assertEqual(web.upload(url, b"x" * (shops.LOGO_BYTES + 1), 413)["code"], "too_big")
        self.assertEqual(web.upload(url, b"")["logo_tag"], "")
        self.client().get("/api/shops/juniper/logo", 404)

    def test_sign(self):
        web = self.owner(self.shop(name="The Very Long Name Of A Shop That Wraps Twice Café"))
        web.upload("/api/manage/juniper/logo", picture())
        for size in ("letter", "a5"):
            pdf = web.get(f"/api/manage/juniper/sign.pdf?size={size}").content
            self.assertTrue(pdf.startswith(b"%PDF"))
        web.get("/api/manage/juniper/sign.pdf?size=huge", 422)

    def test_text_is_readable_on_any_color(self):
        for color in ("#000000", "#ffffff", "#767676", "#777777", "#ff0000", "#def893", "#153821"):
            light, ink = sign._luminance(color), sign._luminance(sign.text_on(color))
            ratio = (max(light, ink) + .05) / (min(light, ink) + .05)
            self.assertGreaterEqual(ratio, 4.5, color)

    def test_totals_ignore_undone_actions(self):
        shop = self.shop(goal=2, timezone="Asia/Tokyo")
        web, till = self.owner(shop), self.counter(shop)
        ana, bo = self.member(shop)["code"], self.member(shop)["code"]
        till.stamp(ana), till.stamp(ana), till.redeem(ana)
        till.undo(till.stamp(bo)["event_id"])
        page = web.get("/api/manage/juniper")
        self.assertEqual(page["totals"], {"members": 2, "visitors": 1, "repeaters": 1, "visits": 2,
                                          "rewards_ready": 0, "redeemed": 1,
                                          "sales_cents": 0, "members_ready": 0})
        self.assertEqual((len(page["daily"]), page["daily"][-1]["visits"]), (30, 2))
        self.assertEqual([(e["action"], e["undone"]) for e in page["recent"]],
                         [("visit", True), ("redeem", False), ("visit", False), ("visit", False)])
        row, = web.get("/api/home")["shops"]
        self.assertEqual((row["visits_7"], row["visits_30"], row["redeemed_30"], row["quiet"]), (2, 2, 1, False))
        self.sql("UPDATE events SET created_at = created_at - interval '8 days'")
        self.sql("UPDATE shops SET created_at = created_at - interval '20 days'")
        row, = web.get("/api/home")["shops"]
        self.assertEqual((row["visits_7"], row["visits_30"], row["quiet"]), (0, 2, True))

    def test_trends(self):
        shop = self.shop()
        web, till = self.owner(shop), self.counter(shop)
        ana, bo = self.member(shop)["code"], self.member(shop, email="bo@example.com")["code"]
        till.stamp(ana), till.stamp(bo)
        till.undo(till.stamp(bo, override=True)["event_id"])
        # A shop too new to compare says so, rather than claiming growth from nothing.
        self.assertEqual(web.get("/api/manage/juniper")["month"], {"visits": 2, "before": None, "joined": 2, "marketing": 0})
        row, = web.get("/api/home")["shops"]
        self.assertEqual(row["trend"], [0] * 13 + [2])
        self.sql("UPDATE shops SET created_at = created_at - interval '61 days'")
        self.sql("UPDATE members SET joined_at = joined_at - interval '40 days'")
        self.sql("UPDATE events SET created_at = created_at - interval '40 days' WHERE member_id = (SELECT min(id) FROM members)")
        self.assertEqual(web.get("/api/manage/juniper")["month"], {"visits": 1, "before": 1, "joined": 0, "marketing": 0})
