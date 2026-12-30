# SDE: live-service

Built 2026-12-30 in `returnkit/`, following ADR-001 and ADR-002.

- `service/`: `ledger` (stamps, rewards, undo, replacement), `auth` (accounts, authenticator codes, devices, PINs, sessions, throttles), `shops`, `reports`, `sign`, `wallet`, `web` (routes), `db`, `config`.
- `pages/` and `static/`: seven pages in plain HTML, CSS and ES modules. No build step. jsQR is the only browser library.
- `manage.py`: `migrate`, `create-operator`, `reset`, `demo`.
- Kept from the prototype: ledger rules and test cases, QR drawing, the Wallet signer, the measurement tool, the visual identity.

## Differences from the plan
- A scan of a card that already holds a reward asks staff whether to use it or add a stamp. One-scan stamping applies to every other card.
- Two extra tables: `links` (one-time links) and `receipts` (receipts in current use, so undo can release one).
- The Wallet signer has no routes in stage 1. It stays tested for stage 2.
- Account access can be turned back on, not only off.

## Known limits
- The customer page checks for changes every 5 seconds for 3 minutes after it is opened, then on return to the page.
- One request to the database pool per action. No cache.
- `starlette.testclient` warns that `httpx` is deprecated in favour of `httpx2`. Tests only.
