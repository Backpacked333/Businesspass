"""Balances: earning, redeeming, undo, retries, receipts and simultaneous tills."""
import uuid
from concurrent.futures import ThreadPoolExecutor

from tests.base import CODE, Case


class Ledger(Case):
    def balance(self, code):
        row, = self.sql("SELECT stamps, rewards, visits FROM members WHERE code=%s", (code,))
        return row["stamps"], row["rewards"], row["visits"]

    def test_earn_and_redeem(self):
        for slug, goal in (("juniper", 8), ("forma", 4)):
            shop = self.shop(slug, goal=goal)
            code, till = self.member(shop)["code"], self.counter(shop)
            self.assertRegex(code, CODE)
            self.assertEqual(till.redeem(code, 409)["code"], "no_reward")
            for n in range(1, goal + 1):
                result = till.stamp(code)
                self.assertEqual(result["card"]["stamps"], n % goal)
                self.assertEqual(result["earned"], n == goal)
            self.assertEqual(self.balance(code), (0, 1, goal))
            self.assertEqual(till.redeem(code)["card"]["rewards"], 0)
            self.assertEqual(till.redeem(code, 409)["code"], "no_reward")
            self.assertEqual(self.balance(code), (0, 0, goal))

    def test_saved_rewards_and_progress_survive_redemption(self):
        shop = self.shop(goal=4)
        code, till = self.member(shop)["code"], self.counter(shop)
        for _ in range(9):
            till.stamp(code)
        self.assertEqual(self.balance(code), (1, 2, 9))
        till.redeem(code)
        self.assertEqual(self.balance(code), (1, 1, 9))

    def test_retry_returns_the_first_result(self):
        shop = self.shop(goal=3)
        code, till = self.member(shop)["code"], self.counter(shop)
        key = uuid.uuid4().hex
        first = till.stamp(code, key=key)
        till.stamp(code)
        again = till.stamp(code, key=key)
        self.assertTrue(again.pop("replayed"))
        self.assertEqual(again, first)
        self.assertEqual(self.balance(code), (2, 0, 2))
        other = self.member(shop)["code"]
        self.assertEqual(till.stamp(other, 409, key=key)["code"], "key_reused")
        self.assertEqual(till.redeem(code, 409, key=key)["code"], "key_reused")
        earned = till.stamp(code)
        self.assertTrue(earned["earned"])
        undo_key = uuid.uuid4().hex
        undone = till.undo(earned["event_id"], key=undo_key)
        self.assertEqual(till.undo(earned["event_id"], key=undo_key)["card"], undone["card"])
        self.assertEqual(self.balance(code), (2, 0, 2))

    def test_simultaneous_tills(self):
        shop = self.shop(goal=4)
        code = self.member(shop)["code"]
        tills = [self.counter(shop, f"Staff {n}") for n in range(6)]
        with ThreadPoolExecutor(6) as pool:
            key = uuid.uuid4().hex
            list(pool.map(lambda till: till.stamp(code, key=key), tills))
            self.assertEqual(self.balance(code), (1, 0, 1))
            list(pool.map(lambda till: till.stamp(code), tills))
            self.assertEqual(self.balance(code), (3, 1, 7))
            results = list(pool.map(lambda till: till.redeem(code, (200, 409)), tills))
        self.assertEqual(sum("event_id" in result for result in results), 1)
        self.assertEqual(self.balance(code), (3, 0, 7))

    def test_undo(self):
        shop = self.shop(goal=3)
        code, till = self.member(shop)["code"], self.counter(shop)
        first, _, earning = (till.stamp(code)["event_id"] for _ in range(3))
        self.assertEqual(till.undo(first, 409)["code"], "undo_blocked")
        used = till.redeem(code)["event_id"]
        self.assertEqual(till.undo(earning, 409)["code"], "undo_blocked")
        till.undo(used)
        self.assertEqual(self.balance(code), (0, 1, 3))
        self.assertEqual(till.undo(used, 409)["code"], "undo_blocked")
        till.undo(earning)
        self.assertEqual(self.balance(code), (2, 0, 2))
        late = till.stamp(code)["event_id"]
        self.sql("UPDATE events SET created_at = created_at - interval '2 minutes' WHERE id=%s", (late,))
        self.assertEqual(till.undo(late, 409)["code"], "undo_expired")
        self.assertEqual(self.sql("SELECT count(*) AS n FROM events")[0]["n"], 7)

    def test_wait_between_stamps(self):
        shop = self.shop(wait_minutes=30)
        code, till = self.member(shop)["code"], self.counter(shop)
        event = till.stamp(code)["event_id"]
        refused = till.stamp(code, 409)
        self.assertEqual((refused["code"], refused["card"]["stamps"]), ("too_soon", 1))
        till.undo(event)
        till.stamp(code)
        till.stamp(code, override=True)
        self.assertEqual(self.sql("SELECT count(*) AS n FROM events WHERE override")[0]["n"], 1)
        self.sql("UPDATE events SET created_at = created_at - interval '31 minutes'")
        till.stamp(code)
        self.assertEqual(self.balance(code), (3, 0, 3))

    def test_scan_asks_before_stamping_a_card_with_a_reward(self):
        shop = self.shop(goal=2)
        code, till = self.member(shop)["code"], self.counter(shop)
        till.stamp(code, scanned=True)
        till.stamp(code, scanned=True)
        self.assertEqual(till.stamp(code, scanned=True)["ask"], "reward")
        self.assertEqual(self.balance(code), (0, 1, 2))
        till.stamp(code)
        self.assertEqual(self.balance(code), (1, 1, 3))

    def test_receipts(self):
        shop = self.shop(goal=2, require_receipt=True)
        code, other, till = self.member(shop)["code"], self.member(shop)["code"], self.counter(shop)
        self.assertEqual(till.stamp(code, scanned=True)["ask"], "receipt")
        self.assertEqual(till.stamp(code, 422)["code"], "receipt_needed")
        self.assertEqual(till.stamp(code, 422, receipt="  ")["code"], "receipt_needed")
        event = till.stamp(code, receipt=" t001 ")
        self.assertEqual(event["receipt"], "T001")
        self.assertEqual(till.stamp(other, 409, receipt="T001")["code"], "receipt_used")
        till.undo(event["event_id"])
        till.stamp(other, receipt="T001")
        till.stamp(other, receipt="T002")
        self.assertEqual(till.redeem(other, 409, receipt="T002")["code"], "receipt_used")
        self.assertEqual(self.balance(other), (0, 1, 2))
        with ThreadPoolExecutor(4) as pool:
            codes = [self.member(shop)["code"] for _ in range(4)]
            results = list(pool.map(lambda c: till.stamp(c, (200, 409), receipt="SAME"), codes))
        self.assertEqual(sum("event_id" in r for r in results), 1)

    def test_lowering_the_goal_pays_out_once(self):
        shop = self.shop(goal=8)
        code, till = self.member(shop)["code"], self.counter(shop)
        for _ in range(6):
            till.stamp(code)
        self.sql("UPDATE shops SET goal=4")
        web = self.client()
        self.assertEqual(web.post("/api/shops/juniper/open", {"code": code})["card"]["stamps"], 4)
        self.assertTrue(till.stamp(code)["earned"])
        self.assertEqual(self.balance(code), (0, 1, 7))

    def test_replace_card(self):
        shop = self.shop()
        old, till = self.member(shop, name="Ana", email="ana@example.com")["code"], self.counter(shop)
        till.stamp(old)
        found, = till.post("/api/counter/find", {"email": " ANA@example.com "})["members"]
        self.assertNotIn("code", found)
        key = uuid.uuid4().hex
        body = {"member_id": found["id"], "key": key}
        new = till.post("/api/counter/replace", body)["card"]["code"]
        self.assertEqual(till.post("/api/counter/replace", body)["card"]["code"], new)
        self.assertNotEqual(new, old)
        self.assertEqual(till.stamp(old, 404)["code"], "no_card")
        self.assertEqual(till.stamp(new)["card"]["stamps"], 2)

    def test_paused_shop(self):
        shop = self.shop(goal=2)
        code, till, web = self.member(shop)["code"], self.counter(shop), self.client()
        till.stamp(code), till.stamp(code)
        self.sql("UPDATE shops SET status='paused'")
        self.assertEqual(web.post("/api/shops/juniper/open", {"code": code})["card"]["rewards"], 1)
        self.assertEqual(self.client().post("/api/shops/juniper/join", {}, 403)["code"], "paused")
        self.assertEqual(till.stamp(code, 403)["code"], "paused")
        self.assertEqual(till.redeem(code, 403)["code"], "paused")
        self.assertEqual(self.balance(code), (0, 1, 2))
