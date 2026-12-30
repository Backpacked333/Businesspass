# Security: live-service

Checked 2026-12-30. Review: `reviews/2026-12-30-security-review.md`.

- **What matters most:** one shop can never read or change another's data; staff can't mint stamps without a trace; member emails stay private.
- **Boundaries:** `web.py` checks the origin of every write; `auth.py` `require_shop` and `staff_for` decide who may act; every query is limited to the shop.
- **Secrets:** links, sessions and devices are stored only as hashes. One-time links carry their token after `#`, so it never reaches a server log.
- **Sign-in:** operators need an authenticator code. Limits are per network and per account, and a stranger's failures can't lock out a known browser.
- **Accepted:** anyone with a card's link can use that card, as with a paper card. The page says so.
