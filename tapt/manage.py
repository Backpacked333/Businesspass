"""Operator commands: python manage.py migrate | create-operator EMAIL | reset EMAIL | demo"""
import argparse
import sys

from service import auth, config, db, ledger, shops


def welcome_url(token: str) -> str:
    return f"{config.public_url() or 'http://127.0.0.1:8000'}/welcome#{token}"


def create_operator(email: str, name: str):
    with db.tx() as conn:
        if db.one(conn, "SELECT 1 FROM accounts WHERE lower(email)=%s", (auth.clean_email(email),)):
            sys.exit("That email already has an account. Use: python manage.py reset EMAIL")
        person = auth.create_account(conn, email, name, "operator")
        token = auth.welcome_link(conn, person["id"])
    print(f"Open this link within {auth.WELCOME_HOURS} hours to finish:\n{welcome_url(token)}")


def reset(email: str):
    with db.tx() as conn:
        person = db.one(conn, "SELECT id FROM accounts WHERE lower(email)=%s AND disabled_at IS NULL",
                        (auth.clean_email(email),))
        if not person:
            sys.exit("No active account uses that email.")
        token = auth.welcome_link(conn, person["id"])
    print(f"Open this link within {auth.WELCOME_HOURS} hours to finish:\n{welcome_url(token)}")


DEMO = [
    ("juniper", {"name": "Juniper Coffee", "goal": 8, "reward": "Free coffee", "color": "#153821",
                 "accent": "#def893", "mark": "coffee"}, "juniper.png"),
    ("forma", {"name": "Forma Studio", "goal": 4, "reward": "Guest pass", "color": "#39234e",
               "accent": "#ffd7ad", "mark": "flower-lotus"}, None),
    ("corner", {"name": "Corner Market", "kind": "points", "color": "#7a2f1d", "accent": "#ffe0b8", "mark": "shopping-bag",
                "prizes": [{"name": "Free coffee", "cost": 50}, {"name": "Free lunch", "cost": 120}]}, None),
]


def demo():
    """Three fictional shops with a staff PIN of 4826, for trying the service locally."""
    if not config.dev():
        sys.exit("Demo shops are for local use. Set TAPT_DEV=1.")
    with db.tx() as conn:
        for slug, data, logo in DEMO:
            if db.one(conn, "SELECT 1 FROM shops WHERE slug=%s", (slug,)):
                continue
            shop = shops.create(conn, slug, data)
            if logo:
                shops.set_logo(conn, shop["id"], (config.ROOT / "tools" / logo).read_bytes())
            conn.execute("INSERT INTO staff(shop_id, name, pin_hash) VALUES (%s, 'Sam', %s)",
                         (shop["id"], auth.check_pin("4826")))
            ledger.join(conn, shop)
            token = auth.pair_link(conn, shop["id"], "Demo counter")
            print(f"{shop['name']}: card /s/{slug}, counter /pair#{token}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    add = commands.add_parser("create-operator")
    add.add_argument("email")
    add.add_argument("--name", default="")
    commands.add_parser("reset").add_argument("email")
    commands.add_parser("demo")
    args = parser.parse_args()
    if args.command == "migrate":
        done = db.migrate()
        print("Applied: " + ", ".join(done) if done else "Already up to date.")
    elif args.command == "create-operator":
        create_operator(args.email, args.name)
    elif args.command == "reset":
        reset(args.email)
    else:
        demo()
    db.close()


if __name__ == "__main__":
    main()
