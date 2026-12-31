"""Start the app on a free port with a fresh database and one ready-made shop."""
import base64
import json
import socket

import uvicorn

from tests import base

base.prepare()

from service import auth, db, ledger, shops  # noqa: E402
from service.web import create_app  # noqa: E402
from tests.stand_ins import World  # noqa: E402

world = World().start()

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
    market = shops.create(conn, "corner", {"name": "Corner Market", "kind": "points", "color": "#7a2f1d",
        "accent": "#ffe0b8", "prizes": [{"name": "Free coffee", "cost": 50}, {"name": "Free lunch", "cost": 120}]})
    grocer = auth.create_account(conn, "grocer@example.com", "Gus", "owner")
    conn.execute("INSERT INTO account_shops VALUES (%s,%s)", (grocer["id"], market["id"]))
    ready["grocer"] = auth.welcome_link(conn, grocer["id"])
    conn.execute("INSERT INTO staff(shop_id, name, pin_hash) VALUES (%s,'Sam',%s)",
                 (market["id"], auth.check_pin("4826")))
    ready["market"] = [auth.pair_link(conn, market["id"], f"Till {n}") for n in range(2)]
    # Three weeks of history, so the dashboard has something to draw.
    joined = [(n, ledger.join(conn, shop, name=f"Member {n}")) for n in range(40)]
    for ago, n, visit, member in sorted((((n * 7 + visit * 5) % 22 + 1, n, visit, m) for n, m in joined for visit in range(n % 5)),
                                        key=lambda each: -each[0]):
        conn.execute("""INSERT INTO events(shop_id, member_id, action, key, visits_delta, stamps_after,
                    rewards_after, visits_after, created_at)
                VALUES (%s,%s,'visit',%s,1,0,0,%s, now() - make_interval(days => %s, hours => 1))""",
                     (shop["id"], member["id"], f"history-{n}-{visit}", visit + 1, ago))
    for n, member in joined:
        conn.execute("UPDATE members SET visits=%s WHERE id=%s", (n % 5, member["id"]))

    # A cafe with wallet cards switched on, and nothing connected yet.
    cafe = shops.create(conn, "fern", {"name": "Fern Cafe", "goal": 8, "reward": "Free coffee", "color": "#153821", "accent": "#def893",
                                          "address": "1 Main St, Springfield", "phone": "(201) 555-0123"})
    conn.execute("UPDATE shops SET wallet=true WHERE id=%s", (cafe["id"],))
    conn.execute("INSERT INTO staff(shop_id, name, pin_hash) VALUES (%s,'Sam',%s)", (cafe["id"], auth.check_pin("4826")))
    ready["cafe"] = [auth.pair_link(conn, cafe["id"], f"Till {n}") for n in range(3)]
ready["google"] = {"issuer": world.google.issuer, "file": world.google.file}

with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
ready["url"] = f"http://127.0.0.1:{port}"


class Server(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets)
        print(json.dumps(ready), flush=True)


app = create_app()


@app.post("/test/certificate")
def certificate(data: dict):
    """What Apple's website does with an uploaded request."""
    return {"file": base64.b64encode(world.authority.pass_certificate(data["request"])).decode()}


Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).run()
