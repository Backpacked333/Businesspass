"""Totals for one shop and across all shops. Undone actions never count."""
import csv
import io

from .db import Refused, one, rows
from .ledger import LIVE, card, clean_code

QUIET_DAYS = 7
AWAY_DAYS = 30  # A customer not seen for this long may be slipping away.
REGULAR = 3  # Visits that make someone a regular.
PAGE = 25


def totals(db, shop_id: int) -> dict:
    result = one(db, f"""SELECT
        (SELECT count(*) FROM members WHERE shop_id=%(s)s)::int AS members,
        (SELECT count(*) FROM members WHERE shop_id=%(s)s AND visits >= 1)::int AS visitors,
        (SELECT count(*) FROM members WHERE shop_id=%(s)s AND visits >= 2)::int AS repeaters,
        (SELECT coalesce(sum(visits), 0) FROM members WHERE shop_id=%(s)s)::int AS visits,
        (SELECT coalesce(sum(rewards), 0) FROM members WHERE shop_id=%(s)s)::int AS rewards_ready,
        (SELECT coalesce(sum(amount_cents), 0) FROM events e
            WHERE e.shop_id=%(s)s AND action='visit' AND {LIVE})::bigint AS sales_cents,
        (SELECT count(*) FROM members WHERE shop_id=%(s)s AND points >= (
            SELECT min(cost) FROM prizes WHERE shop_id=%(s)s AND active))::int AS members_ready,
        (SELECT count(*) FROM events e WHERE e.shop_id=%(s)s AND action='redeem' AND {LIVE})::int AS redeemed
        """, {"s": shop_id})
    return result


def month(db, shop_id: int) -> dict:
    """The last 30 days beside the 30 before them. `before` is null until the shop is 60 days old."""
    return one(db, f"""SELECT
        count(*) FILTER (WHERE e.created_at > now() - interval '30 days')::int AS visits,
        CASE WHEN (SELECT created_at FROM shops WHERE id=%(s)s) <= now() - interval '60 days'
             THEN count(*) FILTER (WHERE e.created_at <= now() - interval '30 days')::int END AS before,
        (SELECT count(*) FROM members WHERE shop_id=%(s)s AND joined_at > now() - interval '30 days')::int AS joined,
        (SELECT count(*) FROM members WHERE shop_id=%(s)s AND marketing_at IS NOT NULL AND email <> '')::int AS marketing
        FROM events e WHERE e.shop_id=%(s)s AND e.action='visit' AND e.created_at > now() - interval '60 days'
          AND {LIVE}""", {"s": shop_id})


def daily(db, shop_id: int, timezone: str, days: int = 30) -> list:
    """Visits per day in the shop's own time zone, including days with none."""
    return rows(db, f"""
        WITH days AS (
            SELECT ((now() AT TIME ZONE %(tz)s)::date - n) AS day FROM generate_series(0, %(d)s - 1) n
        ), counted AS (
            SELECT (e.created_at AT TIME ZONE %(tz)s)::date AS day, count(*)::int AS visits
            FROM events e WHERE e.shop_id=%(s)s AND e.action='visit' AND {LIVE}
              AND e.created_at > now() - make_interval(days => %(d)s + 1) GROUP BY 1
        )
        SELECT to_char(days.day, 'YYYY-MM-DD') AS day, coalesce(counted.visits, 0) AS visits
        FROM days LEFT JOIN counted USING (day) ORDER BY days.day""",
                {"tz": timezone, "d": days, "s": shop_id})


def busy(db, shop_id: int, timezone: str) -> list:
    """Visits by weekday, from Monday as 1, and hour over the last eight weeks."""
    return rows(db, f"""SELECT extract(isodow FROM e.created_at AT TIME ZONE %(tz)s)::int AS day,
            extract(hour FROM e.created_at AT TIME ZONE %(tz)s)::int AS hour, count(*)::int AS visits
        FROM events e WHERE e.shop_id=%(s)s AND e.action='visit' AND e.created_at > now() - interval '56 days' AND {LIVE}
        GROUP BY 1, 2 ORDER BY 1, 2""", {"s": shop_id, "tz": timezone})


# Each member with the time of their last visit, and which group that puts them in.
SEEN = f"""SELECT m.*, v.last_visit, CASE
        WHEN coalesce(v.last_visit, m.joined_at) <= now() - make_interval(days => {AWAY_DAYS}) THEN 'away'
        WHEN m.visits >= {REGULAR} THEN 'regular' ELSE 'starting' END AS "group"
    FROM members m LEFT JOIN LATERAL (SELECT e.created_at AS last_visit FROM events e
        WHERE e.shop_id = m.shop_id AND e.member_id = m.id AND e.action = 'visit' AND {LIVE}
        ORDER BY e.id DESC LIMIT 1) v ON true WHERE m.shop_id = %(s)s"""
READY = """(rewards > 0 OR points >= (SELECT min(cost) FROM prizes WHERE shop_id = %(s)s AND active))"""


def groups(db, shop_id: int) -> dict:
    """How many customers are regulars, just starting, or slipping away."""
    return one(db, f"""SELECT count(*) FILTER (WHERE "group" = 'regular')::int AS regular,
        count(*) FILTER (WHERE "group" = 'starting')::int AS starting,
        count(*) FILTER (WHERE "group" = 'away')::int AS away FROM ({SEEN}) seen""", {"s": shop_id})


def members(db, shop: dict, who: str = "", group: str = "all", page: int = 0) -> dict:
    """One page of customers, latest visit first. `who` is a name, an email, or a card's code or last four."""
    who = " ".join(who.split())
    values = {"s": shop["id"], "group": group, "who": who, "from": page * PAGE, "most": PAGE + 1}
    match = "true"
    if "@" in who:
        match = "email <> '' AND lower(email) = lower(%(who)s)"
    elif who:
        try:
            values["who"] = clean_code(who)
            match = "code = %(who)s"
        except Refused:
            match = "(strpos(lower(name), lower(%(who)s)) > 0 OR right(code, 4) = upper(%(who)s))"
    wanted = READY if group == "ready" else "true" if group == "all" else '"group" = %(group)s'
    found = rows(db, f"""SELECT id, name, right(code, 4) AS card, visits, stamps, rewards, points, joined_at, last_visit, "group",
            marketing_at IS NOT NULL AND email <> '' AS offers
        FROM ({SEEN}) seen WHERE {match} AND {wanted}
        ORDER BY last_visit DESC NULLS LAST, id DESC LIMIT %(most)s OFFSET %(from)s""", values)
    return {"members": found[:PAGE], "more": len(found) > PAGE}


def member(db, shop: dict, member_id: int) -> dict:
    """One customer's card and history. The full card code stays out, because it works like the card itself."""
    row = one(db, f"SELECT * FROM ({SEEN}) seen WHERE id = %(id)s", {"s": shop["id"], "id": member_id})
    if not row:
        raise Refused(404, "no_card", "That member wasn’t found.")
    return {"card": card(row, shop) | {"code": row["code"][-4:]}, "history": recent(db, shop["id"], 30, member_id),
            **{key: row[key] for key in ("id", "name", "joined_at", "last_visit", "group")},
            "offers": bool(row["marketing_at"] and row["email"]), "details": bool(row["name"] or row["email"])}


def recent(db, shop_id: int, limit: int = 20, member_id: int | None = None) -> list:
    return rows(db, f"""
        SELECT e.id, e.action, e.receipt, e.override, e.points_delta AS points, e.amount_cents, e.prize_name AS prize, e.rewards_delta > 0 AND e.action='visit' AS earned,
               e.created_at, right(m.code, 4) AS card, coalesce(s.name, '') AS staff,
               EXISTS (SELECT 1 FROM events u WHERE u.undoes = e.id) AS undone
        FROM events e JOIN members m ON m.id = e.member_id LEFT JOIN staff s ON s.id = e.staff_id
        WHERE e.shop_id=%(s)s AND e.action <> 'undo' {'AND e.member_id=%(m)s' if member_id else ''}
        ORDER BY e.id DESC LIMIT %(n)s""", {"s": shop_id, "m": member_id, "n": limit})


def all_shops(db, account: dict) -> list:
    """Every shop for an operator, or only the shops granted to an owner."""
    return rows(db, f"""
        SELECT s.slug, s.name, s.status, s.kind, s.scene, s.seed, s.color, s.color2, s.color3, s.glass, s.accent, s.shape, s.mark, s.logo_tag, s.created_at,
               coalesce(m.members, 0) AS members, coalesce(m.visitors, 0) AS visitors,
               coalesce(m.repeaters, 0) AS repeaters, coalesce(v.week, 0) AS visits_7,
               coalesce(v.month, 0) AS visits_30, coalesce(v.redeemed, 0) AS redeemed_30, l.last_visit, t.trend,
               s.status = 'active' AND s.created_at < now() - make_interval(days => {QUIET_DAYS})
                 AND coalesce(v.week, 0) = 0 AS quiet
        FROM shops s
        LEFT JOIN (SELECT shop_id, count(*)::int AS members,
                          count(*) FILTER (WHERE visits >= 1)::int AS visitors,
                          count(*) FILTER (WHERE visits >= 2)::int AS repeaters
                   FROM members GROUP BY shop_id) m ON m.shop_id = s.id
        LEFT JOIN LATERAL (
            SELECT count(*) FILTER (WHERE action='visit' AND created_at > now() - interval '7 days')::int AS week,
                   count(*) FILTER (WHERE action='visit' AND created_at > now() - interval '30 days')::int AS month,
                   count(*) FILTER (WHERE action='redeem' AND created_at > now() - interval '30 days')::int AS redeemed
            FROM events e WHERE e.shop_id = s.id AND e.created_at > now() - interval '30 days' AND {LIVE}) v ON true
        LEFT JOIN LATERAL (
            SELECT e.created_at AS last_visit FROM events e WHERE e.shop_id = s.id AND e.action = 'visit' AND {LIVE}
            ORDER BY e.created_at DESC LIMIT 1) l ON true
        CROSS JOIN LATERAL (
            SELECT array_agg(coalesce(c.visits, 0) ORDER BY n DESC) AS trend FROM generate_series(0, 13) n LEFT JOIN (
                SELECT floor(extract(epoch FROM now() - e.created_at) / 86400)::int AS n, count(*)::int AS visits
                FROM events e WHERE e.shop_id = s.id AND e.action = 'visit' AND {LIVE}
                  AND e.created_at > now() - interval '14 days' GROUP BY 1) c USING (n)) t
        WHERE %s OR EXISTS (SELECT 1 FROM account_shops g WHERE g.shop_id = s.id AND g.account_id = %s)
        ORDER BY lower(s.name), s.id""", (account["role"] == "operator", account["id"]))


def _cell(value) -> str:
    """Stop spreadsheets from running text that a customer typed as a formula."""
    text = str(value).replace(";", ",")  # Some countries' spreadsheets split columns on it.
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def consent_csv(db, shop_id: int) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["name", "email", "agreed_to_marketing", "joined", "visits"])
    for row in rows(db, """SELECT m.name, email, visits, marketing_at AT TIME ZONE timezone AS marketing_at,
                                  joined_at AT TIME ZONE timezone AS joined_at
                           FROM members m JOIN shops s ON s.id = m.shop_id
                           WHERE shop_id=%s AND marketing_at IS NOT NULL AND email <> ''
                           ORDER BY marketing_at""", (shop_id,)):
        writer.writerow([_cell(row["name"]), _cell(row["email"]), f"{row['marketing_at']:%Y-%m-%d}",
                         f"{row['joined_at']:%Y-%m-%d}", row["visits"]])
    return out.getvalue()
