# ADR-004: Live Wallet passes with a database queue

**Status:** Accepted
**Date:** 2026-12-30
**Feature:** wallet
**Author:** 10x-Team (Architect + Staff Engineer)

## Context
Wallet cards must update after each stamp. Apple needs a push to each device, which then downloads the pass from us. Google needs an API call per card. Vercel documents no way for a Python function to keep working after it replies. Stamping must stay fast and must not depend on either company. Apple may require a certificate per shop.

## Decision
- `wallet_passes` holds one row per saved card and platform, with a random serial number, its own access token, a version and a `due_at` time. The row is the queue: a change sets `due_at` in the same transaction as the ledger event.
- The page that made the change then calls a small "send" route without waiting for it. A scheduled request every minute sends anything left over. Senders claim rows with `SKIP LOCKED` and a one-minute lease, and hold no lock while on the network.
- A pass is always drawn from the current balance when Apple asks or Google is updated. No balance is copied.
- `wallet_issuers` holds credentials, sealed with `TAPT_SECRET`. A row belongs to one shop or, with no shop, to all of them. Each pass remembers its issuer.
- For Apple, the server makes the private key and the certificate request itself, so the key never travels.

## Alternatives Considered
| Alternative | Pros | Cons | Why Not |
|-------------|------|------|---------|
| Send inside the stamp request | Simplest | A slow Apple or Google slows the counter, and a failure loses the update | The counter comes first |
| Work after the reply (background task) | No extra request | Not documented for Python on Vercel, so work may be cut off | Can't be relied on |
| A queue service | Built for it | Another account, cost and failure point | A table does the job at this size |
| A pass platform such as PassKit | Faster to launch | A monthly fee per shop or card, and they own the customer link | Works against selling this ourselves |
| Credentials in environment variables | No new table | A redeploy for each shop, and a size limit across all of them | Doesn't work for one certificate per shop |

## Consequences

### Positive
- Wallet can fail completely without affecting the counter.
- Either answer from Apple is supported without changing code.

### Negative
- The scheduled request needs Vercel's Pro plan.
- Signing keys are in the database. A copy of it alone is useless without `TAPT_SECRET`, but the two together can sign passes.

### Risks
- Changing `TAPT_SECRET` means connecting Apple and Google again. Saved passes keep working, because their tokens don't depend on it.
- Apple can revoke a certificate. With a shared one, that stops updates for every shop using it.

## Dependencies
- Depends on ADR-001 and ADR-002. Constrains billing: Wallet is a per-shop switch.
