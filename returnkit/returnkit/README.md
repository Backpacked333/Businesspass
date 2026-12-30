# Returnkit

A local prototype for Roy and Elad to evaluate loyalty with a merchant. Returnkit is a working title. The two businesses are fictitious. Use synthetic members and receipt numbers. This is a local development project, with no customer deployment or vendor subscription.

## Start on a Mac or Linux computer

Use Python 3.12 and a current browser. Unzip, open a terminal in the folder containing this file, then run the commands below.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 app.py
```

On Windows use `py -3.12 -m venv .venv` and run `.venv\Scripts\python.exe -m pip install -r requirements.txt` followed by `.venv\Scripts\python.exe app.py`.

Open [Forma Studio](http://127.0.0.1:8000/join/forma) on the same computer. The terminal prints a separate six-digit staff PIN for each shop. Keep the terminal private during the presentation. Stop the server with Ctrl+C.

## Show the full loop in two minutes

**Before presenting** use a fresh browser profile and a fresh ledger. Open **Counter**, sign in with the Forma PIN, then return to **My card**. Leave the shop selector on Forma Studio. Start the clock at enrollment. These timings are a suggested pace for the presenter.

| Time | What to show | What the merchant sees |
| --- | --- | --- |
| 0–20 seconds | Choose **Join for free**, then **Copy code**. | A four-visit guest pass, a scannable card and a twelve-character code. No email or app required. |
| 20–55 seconds | Switch to **Counter** and paste the code. Enter `T001` and press Enter. Paste the same code again for `T002` and `T003`. | Each receipt adds a stamp. The second visit makes the card a repeater. After each visit, the counter is ready for another member. |
| 55–75 seconds | Paste the code and add `T004`. | **Guest pass earned**. One pass is ready, with zero of four stamps toward the next pass. The shop shows 1 member, 4 visits, 1 repeater and 0 redeemed. |
| 75–105 seconds | Choose **Redeem for this card**. Try `T004` again to show duplicate rejection. Replace it with `T005` and press Enter. | The new receipt spends one pass. The only total that changes is **Redeemed**, from 0 to 1. No second scan is needed. |
| 105–120 seconds | Choose **Next member** and return to **My card**. | The counter clears the last transaction. The member sees the current balance. |

To **save a reward**, choose **Next member** as soon as the pass is earned. Later, enter that card again, choose **Redeem reward** and confirm with a fresh receipt. **Cancel** leaves the balance intact. **Change** clears the selected card and its draft receipt.

Switch to [Juniper Coffee](http://127.0.0.1:8000/join/juniper) for the eight-visit version. Use the Juniper PIN, a new member and `T001` through `T008`, then redeem one free coffee with `T009`. Each shop keeps its own members, receipts, balances and totals. Sign out at each counter when finished.

## During the demo

- **Reading a card.** Paste the code with or without spaces. A keyboard scanner also works. When the browser supports camera access and QR detection, **Scan** reads the QR on **My card**. **Join QR** points to a loopback URL. Use **Open enrollment** on this computer. A separate phone cannot reach that URL.
- **Working with two members.** My card stores one code per shop in this browser. The counter only uses a member code entered or scanned there. A second browser profile can enroll another member. Use **Refresh card** to see changes made elsewhere.
- **Reading totals.** Members counts enrolled cards. Visits counts accepted stamps. Repeaters counts cards with at least two visits. Redeemed counts rewards used. Open **About totals** for these definitions. A failed totals refresh keeps the last confirmed result visible. Use **Refresh totals** to retry.
- **Recovering a lost reply.** Keep the receipt and retry with the same number. A duplicate warning alone cannot tell you who used a receipt. Check the card balance and the local ledger before trying any further action. A temporary lookup failure keeps the saved code. A missing card prompts re-enrollment.

## Start a clean rehearsal

By default, SQLite stores the ledger in `returnkit.sqlite3`. Clearing browser storage only removes local card references. For a fresh rehearsal on Mac or Linux, run the following from the project directory with the virtual environment active. This leaves the previous ledger intact.

```sh
RETURNKIT_DB="$(mktemp -d)/rehearsal.sqlite3" PORT=8010 python3 app.py
```

Open [the rehearsal](http://127.0.0.1:8010/join/forma) in a fresh private browser window. Set `PORT` to another available port if necessary. Staff sign-in expires after eight hours or a server restart. For repeat demos, `JUNIPER_PIN` and `FORMA_PIN` accept distinct six-digit strings.

## What to evaluate

- **Customer experience.** Time sign-up and staff entry at a mock busy counter. A member code can be copied. Only the current ledger balance is authoritative. An invented receipt number can pass entry checks, so never infer actual revenue from this demo.
- **Merchant return.** Read [MEASURE.md](MEASURE.md). The independent command-line tool splits an eligible list before the campaign, then compares contribution margin from a separate POS export for both groups. It includes customers with no transactions. The supplied CSVs are synthetic.
- **Wallet integration.** [WALLET.md](WALLET.md) covers optional dependencies and merchant-controlled credentials. Without these credentials, the Wallet links stay hidden. Issued passes are snapshots. There is no background synchronization, automatic marketing or live payment processing.

## Verify locally

```sh
python3 -m unittest -v test_app test_measure
python3 measure.py analyze example/assigned.csv example/transactions.csv --fee 15 --campaign-cost 3 --coverage-confirmed
python3 -m pip install -r requirements-wallet.txt
python3 -m unittest discover -v
```

The example coverage flag is appropriate for the provided synthetic dataset only. The signing tests create temporary test credentials and require no network access after dependency installation.

See [browser tests](tests/README.md) for the repeatable counter checks and [verification notes](docs/Verification.md) for the scope and limits of this review.

## Before a live deployment

Do not expose this server to the public internet. Build a hosted, authorized enrollment flow with recovery and removal, scoped staff identities, revocable sessions, monitoring and tenant separation. Add a verified payment or booking integration with refund and reversal handling, allow one event per actual transaction and detect replay across tills. Plan consent management, data minimization, backups and deletion. Use merchant-approved issuer arrangements, managed keys, device testing, Wallet update delivery and a migration plan. Keep the campaign comparison independent of pass scans. The prototype omits billing, real CRM delivery, online booking and POS integration.

For a first paying merchant, start with an already licensed platform, use its approved communications, and verify its exports before making any promises about profit attribution.
