"""Points shops: earning by amount, several rewards, undo, and switching the card type."""
import uuid
from concurrent.futures import ThreadPoolExecutor

from tests.base import Case

COFFEE, LUNCH = {"name": "Free coffee", "cost": 50}, {"name": "Free lunch", "cost": 120}


class Points(Case):
    def market(self, slug="corner", **data):
        with_prizes = {"kind": "points", "prizes": [LUNCH, COFFEE], "goal": None, "reward": None, **data}
        return self.shop(slug, **{k: v for k, v in with_prizes.items() if v is not None})

    def shop(self, slug="juniper", **data):
        if data.get("kind") != "points":
            return super().shop(slug, **data)
        from service import db, shops
        with db.tx() as conn:
            return shops.create(conn, slug, {"name": slug.title(), **data})

    def setUp(self):
        super().setUp()
        self.corner = self.market()
        self.card = self.member(self.corner)["code"]
        self.till = self.counter(self.corner)

    def prizes(self):
        return {p["name"]: p for p in self.till.get("/api/counter")["shop"]["prizes"]}

    def use(self, name, status=200, **extra):
        prize = self.prizes()[name]
        return self.till.redeem(self.card, status, prize_id=prize["id"], cost=prize["cost"], **extra)

    def balance(self):
        return self.sql("SELECT points, visits FROM members WHERE code=%s", (self.card,))[0]

    def test_points_follow_the_amount(self):
        asked = self.till.stamp(self.card, scanned=True)
        self.assertEqual((asked["ask"], asked["card"]["points"]), ("amount", 0))
        self.assertEqual([p["name"] for p in asked["shop"]["prizes"]], ["Free coffee", "Free lunch"])
        for amount, points in (("12.50", 12), ("$0.99 ", None), ("1", 1), ("$ 3.999", None), ("10000", 10000),
                               ("7.5", 7), (" 19.99", 19)):
            if points is None:
                self.till.stamp(self.card, 422, amount=amount)
            else:
                self.assertEqual(self.till.stamp(self.card, amount=amount)["points"], points)
        self.assertEqual(self.balance(), {"points": 10039, "visits": 5})
        self.sql("UPDATE shops SET points_per_dollar=3")
        self.assertEqual(self.till.stamp(self.card, amount="0.99")["points"], 2)
        for bad in ("", "0", "0.00", "-5", "10000.01", "1e3", "12,50", "1.234", "abc", "NaN", "１２", "1\n2"):
            self.assertEqual(self.till.stamp(self.card, 422, amount=bad)["code"], "bad_amount", bad)
        self.assertEqual(self.balance()["points"], 10041)

    def test_using_a_reward(self):
        self.till.stamp(self.card, amount="60")
        self.assertEqual(self.use("Free lunch", 409)["detail"], "This card needs 60 more points.")
        used = self.use("Free coffee")
        self.assertEqual((used["prize"], used["points"], used["card"]["points"]), ("Free coffee", -50, 10))
        self.use("Free coffee", 409)
        undone = self.till.undo(used["event_id"])
        self.assertEqual(undone["card"]["points"], 60)
        self.assertEqual(self.balance(), {"points": 60, "visits": 1})

    def test_undo_and_retry(self):
        key = uuid.uuid4().hex
        first = self.till.stamp(self.card, amount="30", key=key)
        again = self.till.stamp(self.card, amount="30", key=key)
        self.assertTrue(again.pop("replayed"))
        self.assertEqual(again, first)
        self.assertEqual(self.till.undo(first["event_id"])["card"]["points"], 0)
        self.assertEqual(self.balance(), {"points": 0, "visits": 0})

    def test_changed_rewards_are_not_charged_at_the_old_cost(self):
        self.till.stamp(self.card, amount="100")
        coffee = self.prizes()["Free coffee"]
        owner = self.owner(self.corner)
        owner.post("/api/manage/corner/settings", {"prizes": [{**coffee, "cost": 80}]})
        refused = self.till.redeem(self.card, 409, prize_id=coffee["id"], cost=50)
        self.assertEqual((refused["code"], refused["prizes"][0]["cost"]), ("prize_changed", 80))
        lunch = self.sql("SELECT id, cost, active FROM prizes WHERE name='Free lunch'")[0]
        self.assertFalse(lunch["active"])
        self.till.redeem(self.card, 409, prize_id=lunch["id"], cost=120)
        self.till.redeem(self.card, 409)
        self.assertEqual(self.balance()["points"], 100)

    def test_another_shops_rewards_stay_out_of_reach(self):
        other = self.market("elsewhere", prizes=[{"name": "Cheap", "cost": 1}])
        cheap = self.sql("SELECT id FROM prizes WHERE name='Cheap'")[0]["id"]
        self.till.stamp(self.card, amount="100")
        self.till.redeem(self.card, 409, prize_id=cheap, cost=1)
        self.owner(self.corner).post("/api/manage/corner/settings",
                                     {"prizes": [{"id": cheap, "name": "Mine", "cost": 2}]})
        row, = self.sql("SELECT name, shop_id FROM prizes WHERE id=%s", (cheap,))
        self.assertEqual((row["name"], row["shop_id"]), ("Cheap", other["id"]))

    def test_simultaneous_tills_never_overspend(self):
        self.till.stamp(self.card, amount="120")
        coffee = self.prizes()["Free coffee"]
        tills = [self.counter(self.corner, f"Staff {n}") for n in range(6)]
        with ThreadPoolExecutor(6) as crowd:
            results = list(crowd.map(lambda till: till.redeem(
                self.card, (200, 409), prize_id=coffee["id"], cost=50), tills))
        self.assertEqual(sum(r.get("action") == "redeem" for r in results), 2)
        self.assertEqual(self.balance()["points"], 20)

    def test_receipts_wait_and_replacement(self):
        self.sql("UPDATE shops SET require_receipt=true, wait_minutes=30")
        self.assertEqual(self.till.stamp(self.card, 422, amount="5")["code"], "receipt_needed")
        self.till.stamp(self.card, amount="70", receipt="r1")
        self.assertEqual(self.till.stamp(self.card, 409, amount="5", receipt="R2")["code"], "too_soon")
        self.assertEqual(self.till.stamp(self.card, 409, amount="5", receipt="R1", override=True)["code"], "receipt_used")
        member = self.sql("SELECT id FROM members WHERE code=%s", (self.card,))[0]["id"]
        new = self.till.post("/api/counter/replace", {"member_id": member, "key": uuid.uuid4().hex})
        self.assertEqual(new["card"]["points"], 70)
        self.till.stamp(self.card, 404, amount="5")

    def test_card_type_locks_after_the_first_customer(self):
        owner = self.owner(self.corner)
        punch = {"kind": "punch", "goal": 5, "reward": "Free tea"}
        self.assertEqual(owner.post("/api/manage/corner/settings", punch, 409)["code"], "kind_locked")
        self.sql("DELETE FROM members")
        self.assertEqual(owner.post("/api/manage/corner/settings", {"kind": "punch"}, 422)["code"], "missing")
        self.assertEqual(owner.post("/api/manage/corner/settings", punch)["shop"]["kind"], "punch")
        self.assertEqual(owner.post("/api/manage/corner/settings", {"kind": "points", "prizes": []}, 422)["code"], "missing")

    def test_setup_needs_something_to_earn(self):
        web = self.operator()
        base = {"slug": "new-shop", "name": "New"}
        for extra in ({}, {"goal": 5}, {"kind": "points"}, {"kind": "points", "prizes": []},
                      {"kind": "points", "prizes": [{"name": " ", "cost": 5}]},
                      {"kind": "points", "prizes": [{"name": "A", "cost": 0}]},
                      {"kind": "points", "prizes": [COFFEE] * 11}, {"kind": "tiers"}):
            web.post("/api/admin/shops", {**base, **extra}, 422)
        self.assertEqual(self.sql("SELECT count(*) AS n FROM shops")[0]["n"], 1)
        web.post("/api/admin/shops", {**base, "kind": "points", "prizes": [COFFEE]})
        self.assertEqual(web.get("/api/manage/new-shop")["shop"]["wait_minutes"], 0)

    def test_reports_and_sign(self):
        self.till.stamp(self.card, amount="80.25")
        mistake = self.till.stamp(self.card, amount="900")
        self.till.undo(mistake["event_id"])
        self.use("Free coffee")
        owner = self.owner(self.corner)
        page = owner.get("/api/manage/corner")
        self.assertEqual((page["totals"]["sales_cents"], page["totals"]["members_ready"], page["totals"]["redeemed"]), (8025, 0, 1))
        self.assertEqual((page["recent"][0]["prize"], page["recent"][0]["points"]), ("Free coffee", -50))
        self.assertTrue(owner.get("/api/manage/corner/sign.pdf").content.startswith(b"%PDF"))
        shown = self.client().get("/api/shops/corner")["shop"]
        self.assertEqual((shown["kind"], len(shown["prizes"])), ("points", 2))
