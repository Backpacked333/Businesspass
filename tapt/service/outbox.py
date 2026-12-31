"""Marks saved Wallet passes as due for an update, in the same transaction as the change itself.

Rows are always locked in id order, so a shop-wide change and a stamp can't block each other.
`changed_at` moves on by at least a second, because phones compare it in whole seconds.
"""
from .db import one

_MARK = """version = version + 1, attempts = 0, due_at = now(),
           changed_at = greatest(now(), changed_at + interval '1 second')"""


def _update(db, change: str, where: str, args: tuple):
    db.execute(f"""UPDATE wallet_passes SET {change} WHERE id IN (
        SELECT id FROM wallet_passes WHERE {where} AND void_at IS NULL ORDER BY id FOR UPDATE)""", args)


def member_changed(db, member_id: int):
    """A balance moved, so the customer may be told."""
    _update(db, f"{_MARK}, quiet = false", "member_id=%s", (member_id,))


def shop_changed(db, shop_id: int):
    """The card's look or rules changed for everyone. Nobody's phone should buzz for that."""
    _update(db, f"{_MARK}, quiet = true", "shop_id=%s", (shop_id,))


def cancel(db, member_id: int):
    """Void a member's passes for good. A void pass never shows the member's code again."""
    _update(db, f"{_MARK}, quiet = true, void_at = now()", "member_id=%s", (member_id,))


def waiting(db, shop_id: int) -> bool:
    """Whether this shop has anything to send now. Pages use it to ask for a send."""
    return bool(one(db, "SELECT 1 FROM wallet_passes WHERE shop_id=%s AND due_at <= now() LIMIT 1", (shop_id,)))
