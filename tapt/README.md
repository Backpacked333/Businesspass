# Punch Pass

Digital punch cards and points cards for local shops. Customers scan a sign and get a card on their phone, with no app to install. Staff scan the card to add a stamp, or type the sale total to add points. Customers can also keep the card in Apple Wallet or Google Wallet, where it updates by itself. Owners see who comes back, and operators run every shop from one place.

| Page | Who uses it |
| --- | --- |
| `/` | Shop owners: what it is, and a card they can design and send in |
| `/s/{shop}` | Customers: join, show the card, open the menu or review link |
| `/counter` | Staff: scan, stamp, undo, use a reward, replace a lost card |
| `/manage/{shop}` | Owners: visits, busiest times, who's regular or slipping away, member list, team, counter devices, sign, card design |
| `/admin` | Operators: every shop, requests from the home page, wallets, invites, pausing |

## Run it locally

You need Python 3.12 or newer and Postgres 14 or newer.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
createdb tapt
cp .env.example .env
set -a; source .env; set +a
python manage.py migrate
python manage.py demo
python manage.py create-operator you@example.com
uvicorn app:app --reload
```

`demo` adds three made-up shops, one with points, and prints their links. The staff PIN is 4826. `create-operator` prints a link for setting your password and authenticator app. Phones can't reach `127.0.0.1`, and browsers allow the camera only over HTTPS or on the same computer.

## Test it

Tests need a Postgres server where they may create databases. Set `TEST_DATABASE_URL` if yours isn't `postgres:postgres` on port 5432. Each run makes its own database and removes it.

```sh
python -W ignore -m unittest discover -s tests -t .
cd tests/browser
npm ci
npx playwright install chromium
PYTHON=../../.venv/bin/python npm test
```

The browser tests scan real QR codes through a fake camera. They don't replace trying a real iPhone and Android phone before launch.

## How it's built

- `service/`: Python. `ledger.py` holds the stamp and reward rules, `auth.py` sign-in and devices, `web.py` the routes.
- `pages/` and `static/`: plain HTML, CSS and JavaScript with no build step.
- `migrations/`: numbered SQL files. `python manage.py migrate` applies new ones.
- `tools/draw.py`: draws every stamp shape and interface icon. Change a shape there and run it, rather than editing `static/marks.js` or `static/icons.js`.
- `tools/measure.py`: a separate tool that estimates whether a campaign made money. See [docs/MEASURE.md](docs/MEASURE.md).

- `service/wallet*.py`, `issuers.py`, `art.py`, `outbox.py` and `courier.py`: Apple Wallet and Google Wallet cards. See [docs/WALLET.md](docs/WALLET.md).

The folder, database and settings still use the working name `tapt`. Customers never see it.

To launch or operate it, read [docs/RUNBOOK.md](docs/RUNBOOK.md).
