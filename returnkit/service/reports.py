"""Totals for one shop and across all shops. Undone actions never count."""
import csv
import io

from .db import one, rows
from .ledger import LIVE

QUIET_DAYS = 7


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


def recent(db, shop_id: int, limit: int = 20) -> list:
    return rows(db, """
        SELECT e.id, e.action, e.receipt, e.override, e.points_delta AS points, e.amount_cents, e.prize_name AS prize, e.rewards_delta > 0 AND e.action='visit' AS earned,
               e.created_at, right(m.code, 4) AS card, coalesce(s.name, '') AS staff,
               EXISTS (SELECT 1 FROM events u WHERE u.undoes = e.id) AS undone
        FROM events e JOIN members m ON m.id = e.member_id LEFT JOIN staff s ON s.id = e.staff_id
        WHERE e.shop_id=%s AND e.action <> 'undo' ORDER BY e.id DESC LIMIT %s""", (shop_id, limit))


def all_shops(db, account: dict) -> list:
    """Every shop for an operator, or only the shops granted to an owner."""
    return rows(db, f"""
        SELECT s.slug, s.name, s.status, s.kind, s.color, s.accent, s.logo_tag, s.created_at,
               coalesce(m.members, 0) AS members, coalesce(m.visitors, 0) AS visitors,
               coalesce(m.repeaters, 0) AS repeaters, coalesce(v.week, 0) AS visits_7,
               coalesce(v.month, 0) AS visits_30, coalesce(v.redeemed, 0) AS redeemed_30, v.last_visit, t.trend,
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
                   count(*) FILTER (WHERE action='redeem' AND created_at > now() - interval '30 days')::int AS redeemed,
                   max(created_at) FILTER (WHERE action='visit') AS last_visit
            FROM events e WHERE e.shop_id = s.id AND {LIVE}) v ON true
        CROSS JOIN LATERAL (
            SELECT array_agg((SELECT count(*) FROM events e WHERE e.shop_id = s.id AND e.action = 'visit' AND {LIVE}
                       AND e.created_at > now() - make_interval(days => n + 1)
                       AND e.created_at <= now() - make_interval(days => n))::int ORDER BY n DESC) AS trend
            FROM generate_series(0, 13) n) t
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
