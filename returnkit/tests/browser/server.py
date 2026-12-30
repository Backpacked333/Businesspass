"""Start the app on a free port with a fresh database and one ready-made shop."""
import json
import socket

import uvicorn

from tests import base

base.prepare()

from service import auth, db, ledger, shops  # noqa: E402
from service.web import create_app  # noqa: E402

with db.tx() as conn:
    operator = auth.create_account(conn, "operator@example.com", "Pat", "operator")
    ready = {"operator": auth.welcome_link(conn, operator["id"])}
    shop = shops.create(conn, "forma", {"name": "Forma Studio", "goal": 3, "reward": "Guest pass", "color": "#39234e",
                                        "accent": "#ffd7ad", "menu_url": "https://example.com/classes",
                                        "review_url": "https://example.com/review"})
    owner = auth.create_account(conn, "owner@example.com", "Olive", "owner")
    conn.execute("INSERT INTO account_shops VALUES (%s,%s)", (owner["id"], shop["id"]))
    ready["owner"] = auth.welcome_link(conn, owner["id"])
    conn.execute("INSERT INTO staff(shop_id, name, pin_hash) VALUES (%s,'Sam',%s)",
                 (shop["id"], auth.check_pin("4826")))
    ready["pair"] = [auth.pair_link(conn, shop["id"], f"Till {n}") for n in range(8)]
    # Three weeks of history, so the dashboard has something to draw.
    for n in range(40):
        member = ledger.join(conn, shop, name=f"Member {n}")
        for visit in range(n % 5):
            conn.execute("""INSERT INTO events(shop_id, member_id, action, key, visits_delta, stamps_after,
                    rewards_after, visits_after, created_at)
                VALUES (%s,%s,'visit',%s,1,0,0,%s, now() - make_interval(days => %s, hours => 1))""",
                         (shop["id"], member["id"], f"history-{n}-{visit}", visit + 1, (n * 7 + visit * 5) % 22 + 1))
        conn.execute("UPDATE members SET visits=%s WHERE id=%s", (n % 5, member["id"]))

with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
ready["url"] = f"http://127.0.0.1:{port}"


class Server(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets)
        print(json.dumps(ready), flush=True)


Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning")).run()
