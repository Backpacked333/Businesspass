"""Stamps, points, rewards, undo and card replacement.

Each function must run inside one transaction. It locks the member row first,
so two tills acting on the same card take turns.
"""
import re
import secrets
from dataclasses import dataclass

from psycopg.errors import UniqueViolation

from . import outbox
from .db import Refused, one, rows

CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE = re.compile(r"[A-HJ-NP-Z2-9]{12}")
AMOUNT = re.compile(r"\$? ?([0-9]{1,5})(?:\.([0-9]{1,2}))?")
MAX_CENTS = 1_000_000
UNDO_SECONDS = 60
UNDO_GRACE = 10  # Covers the trip from the button press to the server.

LIVE = "NOT EXISTS (SELECT 1 FROM events u WHERE u.undoes = e.id)"


@dataclass(frozen=True)
class Actor:
    shop_id: int
    staff_id: int | None = None
    device_id: int | None = None


def clean_code(value: str) -> str:
    code = re.sub(r"[\s-]", "", value).upper()
    if not CODE.fullmatch(code):
        raise Refused(422, "bad_code", "Check the code. Use the 12 letters and digits on the card.")
    return code


def new_code() -> str:
    return "".join(secrets.choice(CHARS) for _ in range(12))


def card(row: dict, shop: dict) -> dict:
    """What a customer or staff member sees. Only the fields the shop's kind uses."""
    result = {"code": row["code"], "name": row["name"], "visits": row["visits"]}
    if shop["kind"] == "points":
        return result | {"points": row["points"]}
    return result | {"goal": shop["goal"], "stamps": min(row["stamps"], shop["goal"]), "rewards": row["rewards"]}


def prizes(db, shop_id: int) -> list:
    """The rewards on offer at a points shop, cheapest first."""
    return rows(db, "SELECT id, name, cost FROM prizes WHERE shop_id=%s AND active ORDER BY cost, id", (shop_id,))


def clean_amount(value: str) -> int:
    """A typed sale total in cents."""
    match = AMOUNT.fullmatch(value.strip())
    cents = int(match[1]) * 100 + int((match[2] or "").ljust(2, "0")) if match else 0
    if not 0 < cents <= MAX_CENTS:
        raise Refused(422, "bad_amount", "Enter the sale total, such as 12.50.")
    return cents


def join(db, shop: dict, name: str = "", email: str = "", marketing: bool = False,
         key: str | None = None) -> dict:
    """Add a member. Repeating a key soon after returns the card it already made."""
    require_active(shop)
    while True:
        if key and (row := one(db, """SELECT *, joined_at > now() - interval '10 minutes' AS recent
                                      FROM members WHERE shop_id=%s AND join_key=%s""", (shop["id"], key))):
            if not row["recent"]:
                raise Refused(409, "key_reused", "Reload this page and try again.")
            return row
        row = one(db, """INSERT INTO members(shop_id, code, name, email, marketing_at, join_key)
            VALUES (%s, %s, %s, %s, CASE WHEN %s THEN now() END, %s)
            ON CONFLICT DO NOTHING RETURNING *""",
                  (shop["id"], new_code(), name, email, marketing and bool(email), key))
        if row:
            return row


def find(db, shop_id: int, code: str) -> dict:
    row = one(db, "SELECT * FROM members WHERE shop_id=%s AND code=%s", (shop_id, clean_code(code)))
    if not row:
        raise Refused(404, "no_card", "This card isn’t registered at this shop.")
    return row


def require_active(shop: dict):
    if shop["status"] != "active":
        raise Refused(403, "paused", f"{shop['name']}’s loyalty program is paused right now.")


def _shop(db, shop_id):
    return one(db, "SELECT id, name, status, kind, goal, reward, points_per_dollar, wait_minutes, require_receipt "
                   "FROM shops WHERE id=%s", (shop_id,))


def _replay(db, actor, key, action, member_id):
    """Return the stored result when this exact request already succeeded."""
    event = one(db, "SELECT * FROM events WHERE shop_id=%s AND key=%s", (actor.shop_id, key))
    if event and (event["action"] != action or event["member_id"] != member_id):
        raise Refused(409, "key_reused", "That request was already used. Scan the card again.")
    return event


def _result(shop, member, event, **extra):
    after = {**member, **{k: event[f"{k}_after"] for k in ("stamps", "rewards", "visits", "points")}}
    return {"action": event["action"], "event_id": event["id"], "receipt": event["receipt"],
            "earned": event["action"] == "visit" and event["rewards_delta"] > 0,
            "points": event["points_delta"], "prize": event["prize_name"], "card": card(after, shop), **extra}


def _record(db, actor, member, action, key, receipt=None, override=False, undoes=None,
            stamps=0, rewards=0, visits=0, points=0, amount=None, prize=None):
    """Append the event, then move the balance. The caller holds the row lock."""
    try:
        event = one(db, """INSERT INTO events(shop_id, member_id, action, key, undoes, staff_id,
                device_id, receipt, override, stamps_delta, rewards_delta, visits_delta,
                points_delta, stamps_after, rewards_after, visits_after, points_after, amount_cents,
                prize_id, prize_name)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                    (actor.shop_id, member["id"], action, key, undoes, actor.staff_id,
                     actor.device_id, receipt, override, stamps, rewards, visits, points,
                     member["stamps"] + stamps, member["rewards"] + rewards, member["visits"] + visits,
                     member["points"] + points, amount, prize and prize["id"], prize and prize["name"]))
    except UniqueViolation:
        raise Refused(409, "key_reused", "That request was already used. Scan the card again.") from None
    if receipt and not one(db, """INSERT INTO receipts(shop_id, receipt, event_id) VALUES (%s,%s,%s)
                                  ON CONFLICT DO NOTHING RETURNING event_id""",
                           (actor.shop_id, receipt, event["id"])):
        raise Refused(409, "receipt_used", "That receipt number was already used here.")
    db.execute("UPDATE members SET stamps=%s, rewards=%s, visits=%s, points=%s WHERE id=%s",
               (event["stamps_after"], event["rewards_after"], event["visits_after"], event["points_after"],
                member["id"]))
    outbox.member_changed(db, member["id"])
    return event


def _receipt(shop, value):
    value = " ".join((value or "").split()).upper()
    if not shop["require_receipt"]:
        return None
    if not value or len(value) > 64 or not value.isprintable():
        raise Refused(422, "receipt_needed", "Enter the receipt number.")
    return value


def _locked(db, actor, code):
    member = one(db, "SELECT * FROM members WHERE shop_id=%s AND code=%s FOR UPDATE",
                 (actor.shop_id, clean_code(code)))
    if not member:
        raise Refused(404, "no_card", "This card isn’t registered at this shop.")
    return member


def stamp(db, actor: Actor, code: str, key: str, receipt: str | None = None,
          override: bool = False, scanned: bool = False, amount: str | None = None) -> dict:
    """Add one stamp, or points for a sale. A fresh scan stops when staff have something to decide."""
    member = _locked(db, actor, code)
    shop = _shop(db, actor.shop_id)
    if done := _replay(db, actor, key, "visit", member["id"]):
        return _result(shop, member, done, replayed=True)
    require_active(shop)
    by_points = shop["kind"] == "points"
    if scanned and by_points:
        return {"ask": "amount", "card": card(member, shop)}
    if scanned and member["rewards"]:
        return {"ask": "reward", "card": card(member, shop)}
    if scanned and shop["require_receipt"]:
        return {"ask": "receipt", "card": card(member, shop)}
    if by_points:
        cents = clean_amount(amount or "")
        points = cents * shop["points_per_dollar"] // 100
        if not points:
            raise Refused(422, "too_small", "That sale is too small to earn a point.")
    receipt = _receipt(shop, receipt)
    if shop["wait_minutes"] and not override:
        recent = one(db, f"""SELECT floor(extract(epoch FROM now() - e.created_at) / 60)::int AS ago
            FROM events e WHERE e.shop_id=%s AND e.member_id=%s AND e.action='visit' AND {LIVE}
              AND e.created_at > now() - make_interval(mins => %s)
            ORDER BY e.id DESC LIMIT 1""", (actor.shop_id, member["id"], shop["wait_minutes"]))
        if recent:
            ago = recent["ago"]
            when = "less than a minute" if ago < 1 else f"{ago} minute{'' if ago == 1 else 's'}"
            raise Refused(409, "too_soon", f"This card was stamped {when} ago.",
                          card=card(member, shop))
    if by_points:
        return _result(shop, member, _record(db, actor, member, "visit", key, receipt, override,
                                             visits=1, points=points, amount=cents))
    # A goal lowered below the current count pays out one reward on the next stamp.
    earned = member["stamps"] + 1 >= shop["goal"]
    event = _record(db, actor, member, "visit", key, receipt, override,
                    stamps=-member["stamps"] if earned else 1, rewards=int(earned), visits=1)
    return _result(shop, member, event)


def redeem(db, actor: Actor, code: str, key: str, receipt: str | None = None,
           prize_id: int | None = None, cost: int | None = None) -> dict:
    """Use a reward. A points reward must still cost what staff saw on screen."""
    member = _locked(db, actor, code)
    shop = _shop(db, actor.shop_id)
    if done := _replay(db, actor, key, "redeem", member["id"]):
        return _result(shop, member, done, replayed=True)
    require_active(shop)
    if shop["kind"] == "points":
        offered = prizes(db, shop["id"])
        prize = next((p for p in offered if p["id"] == prize_id and p["cost"] == cost), None)
        if not prize:
            raise Refused(409, "prize_changed", "The shop just changed its rewards. Choose again.",
                          card=card(member, shop), prizes=offered)
        if member["points"] < prize["cost"]:
            raise Refused(409, "no_reward", f"This card needs {prize['cost'] - member['points']} more points.",
                          card=card(member, shop))
        event = _record(db, actor, member, "redeem", key, _receipt(shop, receipt), points=-prize["cost"], prize=prize)
        return _result(shop, member, event)
    if member["rewards"] < 1:
        raise Refused(409, "no_reward", "This card has no reward to use.",
                      card=card(member, shop))
    event = _record(db, actor, member, "redeem", key, _receipt(shop, receipt), rewards=-1)
    return _result(shop, member, event)


def undo(db, actor: Actor, event_id: int, key: str) -> dict:
    """Reverse a card's latest action. Anything older has later changes on top."""
    target = one(db, "SELECT * FROM events WHERE shop_id=%s AND id=%s AND action IN ('visit','redeem')",
                 (actor.shop_id, event_id))
    if not target:
        raise Refused(404, "no_event", "That action wasn’t found.")
    member = one(db, "SELECT * FROM members WHERE id=%s FOR UPDATE", (target["member_id"],))
    shop = _shop(db, actor.shop_id)
    if done := _replay(db, actor, key, "undo", member["id"]):
        return _result(shop, member, done, replayed=True)
    latest = one(db, f"""SELECT e.id, e.created_at < now() - make_interval(secs => %s) AS expired
        FROM events e WHERE e.shop_id=%s AND e.member_id=%s AND e.action IN ('visit','redeem') AND {LIVE}
        ORDER BY e.id DESC LIMIT 1""", (UNDO_SECONDS + UNDO_GRACE, actor.shop_id, member["id"]))
    if not latest or latest["id"] != target["id"]:
        raise Refused(409, "undo_blocked", "This card has changed since then, so it can’t be undone.")
    if latest["expired"]:
        raise Refused(409, "undo_expired", "The one-minute undo has passed.")
    event = _record(db, actor, member, "undo", key, undoes=target["id"],
                    stamps=-target["stamps_delta"], rewards=-target["rewards_delta"],
                    visits=-target["visits_delta"], points=-target["points_delta"])
    db.execute("DELETE FROM receipts WHERE shop_id=%s AND event_id=%s", (actor.shop_id, target["id"]))
    return _result(shop, member, event)


def replace(db, actor: Actor, member_id: int, key: str) -> dict:
    """Give a member a new code. The balance stays and the old code stops working."""
    member = one(db, "SELECT * FROM members WHERE shop_id=%s AND id=%s FOR UPDATE",
                 (actor.shop_id, member_id))
    if not member:
        raise Refused(404, "no_card", "That member wasn’t found.")
    shop = _shop(db, actor.shop_id)
    if done := _replay(db, actor, key, "replace", member["id"]):
        return _result(shop, member, done, replayed=True)
    require_active(shop)
    code = new_code()
    while one(db, "SELECT 1 FROM members WHERE shop_id=%s AND code=%s", (actor.shop_id, code)):
        code = new_code()
    db.execute("UPDATE members SET code=%s WHERE id=%s", (code, member["id"]))
    outbox.cancel(db, member["id"])  # Whoever has the old phone must not be handed the new code.
    event = _record(db, actor, member, "replace", key)
    return _result(shop, {**member, "code": code}, event)
