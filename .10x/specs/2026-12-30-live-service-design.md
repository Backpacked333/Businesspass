# Returnkit live service: design

Status: approved 2026-12-30. "Returnkit" stays the working name and lives in one setting.
Renamed to Tapt on 2026-12-30, along with the folder and settings.

## Goal

Two operators sell a branded loyalty card to local businesses for a monthly fee, and run every shop from one hosted service.

**Version 1 is done when**
1. An operator creates a branded shop and downloads its QR sign in under ten minutes, without code.
2. A customer goes from scanning the sign to holding a card in under 20 seconds, on iPhone or Android, with no app.
3. Staff stamp a card with one scan on a phone or tablet, including iPhones.
4. Shop A cannot read or change anything belonging to shop B, proven by tests.
5. Operators see activity across all shops. Owners see only their own.

## Stages

Each stage is usable on its own and gets its own approval.

| Stage | Contents | Needs from the operators |
| --- | --- | --- |
| 1 (this spec) | Hosted multi-shop service: onboarding, customer card, counter, dashboards, QR sign | A domain and a database plan, at launch only |
| 2 | Live Apple and Google Wallet cards, updated after each stamp, with an optional shop location | Apple Developer and Google Wallet issuer accounts, and Apple's answer on issuing for many merchants |
| 3 | Automatic monthly billing, then marketing messages | A Stripe account; a messaging provider and consent rules |

In stage 1 the operators invoice shops themselves and switch a shop between active and paused.

## People and screens

**Customer: `/s/{shop}`.** Opens from the QR sign. Shows the shop's branding, the reward and one **Join** button. Name and email are optional and only used to recover a lost card. A separate, unticked box covers marketing consent. After joining, the page shows the card and its QR. Up to four optional shop links sit below: menu, Google review, Instagram and one custom link. The review link is shown to everyone, because Google bars asking only happy customers.

**Staff: `/counter`.** An owner or operator pairs a phone or tablet once using a short-lived link. Staff then enter their own PIN. A scan adds one stamp immediately, shows the updated card and offers **Undo** for one minute. A ready reward shows **Redeem**, which needs a confirming tap. Typing a code still works. Staff can find a member by exact email and replace a lost card: the balance moves and the old code stops working.

**Shop owner: `/manage`.** Totals and trends for their shop, recent activity, staff PINs, paired devices, branding, links, the QR sign, and a CSV of members who gave marketing consent.

**Operators: `/admin`.** Every shop with status, members, visits in the last 7 and 30 days, repeat rate, rewards used and last activity. A shop with no visits for 7 days is marked quiet, so someone can call before it cancels. Operators create, edit, pause and open shops, and invite owners.

## Rules

- **Reward:** the goal is 2 to 20 stamps with one reward text per shop. Changing the goal never removes earned rewards. A card already at or past a lower goal earns one reward and restarts at zero on its next stamp.
- **Double scans:** a card can be stamped once per 30 minutes by default. The shop can set 0 to 24 hours. Staff can override with a confirming tap, which is recorded.
- **Receipts:** optional per shop, off by default. When on, receipt numbers stay unique per shop, as today.
- **Retries:** every action carries a one-time key, so a retry after a dropped connection returns the first result and never stamps twice.
- **Undo:** adds a reversing event. History is never edited or deleted. Undo is refused if the reward it earned has already been used.
- **Paused shop:** customers can still see their card. Joining, stamping and redeeming stop with a clear message.

## Architecture

One FastAPI application on Vercel, one Postgres database on Supabase in the matching US East region, and plain HTML, CSS and JavaScript without a build step. The browser never talks to the database directly.

| Unit | Job | Depends on |
| --- | --- | --- |
| `ledger` | Stamp, redeem, undo and replace a card in one transaction | db |
| `shops` | Shop settings, branding, logo, status | db |
| `auth` | Operator and owner sign-in, device pairing, staff PINs, sessions, throttling | db |
| `reports` | Shop and cross-shop totals, consent export | db |
| `sign` | QR images and the printable PDF sign | shops |
| `wallet` | Existing pass signing, taking branding from the shop record. Hidden until stage 2 | shops |
| `web` | Routes, input checks, security headers, error responses | all above |

`measure.py` stays as it is, as a separate tool. The duplicate `returnkit/returnkit/` folder is removed.

**Data:** `shops`, `members`, `events`, `accounts`, `account_shops`, `devices`, `staff`, `sessions`, `throttles`, `audit`. Shop-owned rows carry `shop_id`, with composite foreign keys so an event cannot point at another shop's member. Schema changes are numbered SQL migrations. Row-level security is enabled with no public policies, so Supabase's own API exposes nothing.

**One scan:** the counter sends member code and one-time key. The server identifies the shop from the paired device, never from the request. It locks the member row, checks status, wait time and key, writes the event and balance together, and returns the card.

## Security and privacy

- Operator and owner passwords are hashed with scrypt. Operators also need an authenticator app code. Invite and reset links are single-use, expire, and are copied by hand in stage 1, so no email service is needed.
- A staff PIN works only on a paired device. Devices, staff and sessions can be revoked at once.
- Sessions and throttles live in the database, so they survive restarts and work across server instances.
- Secure, HttpOnly, SameSite cookies, origin checks, a strict content policy, and limits on joining, lookups and sign-in.
- Logos: PNG, JPEG or WebP up to 2 MB, re-encoded on upload. SVG is refused. Links must be https.
- A copied member QR cannot stamp itself or redeem: both need a signed-in counter.
- Owners can delete a member's personal details, which keeps anonymous visit totals. A short privacy notice appears at joining. A lawyer should review it before launch.

## Failure handling

- Lost connection at the counter: keep the scan on screen and retry with the same key. No offline stamping.
- Database unavailable: a plain retry message and a 503. No partial writes.
- Camera refused or missing: go straight to typing the code.
- Safari has no built-in QR reader enabled, so the counter ships its own decoder from our server.

## Testing

- Keep the current ledger, Wallet and measurement cases, ported to the new structure.
- Run against real Postgres, locally and in CI, including simultaneous stamps and redemptions.
- A cross-shop test attempts every protected route with another shop's credentials.
- Browser tests cover onboarding, join, scan from a recorded camera image, stamp, undo, redeem, card replacement, pause and lost replies, at phone and desktop sizes.
- Accessibility: keyboard use, 320 px width, and readable text on any brand color chosen.
- A real iPhone and Android phone check happens on the preview site before launch.

## Delivery

CI runs all tests on every pull request. Vercel builds a preview per pull request and production from `main`. Migrations run before release and stay compatible with the previous version, so rollback is re-promoting the last deployment. `/healthz` checks the database. A runbook covers outages, restores and revoking access. Supabase Pro provides daily backups, and one restore is rehearsed before the first paying shop.

**Launch needs:** a domain chosen before any sign is printed, because the QR code contains it; a private repository; and Supabase Pro, currently $25 a month, ideally in its own organization. Free projects pause when idle. Building and testing need none of these.

## Not in stage 1

Points or tiers, SMS or email sending, POS integrations, native apps, offline stamping, several locations sharing one card, other languages, and self-service signup.
