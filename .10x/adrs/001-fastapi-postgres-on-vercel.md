# ADR-001: Keep FastAPI, move to Postgres, host on Vercel

**Status:** Accepted
**Date:** 2026-12-30
**Feature:** live-service
**Author:** 10x-Team (Architect + Staff Engineer)

## Context
The prototype is a loopback-only FastAPI app with SQLite and in-memory sessions. The service must run many shops publicly, on more than one instance, with safe concurrent balance changes. The operators already pay for Vercel, which runs FastAPI directly.

## Decision
Keep Python and FastAPI, split into small modules. Use Postgres with plain SQL through psycopg, numbered migrations, and no ORM. Host the app on Vercel and the database on Supabase. Only the server connects to the database. Pages are plain HTML, CSS and JavaScript.

## Alternatives Considered
| Alternative | Pros | Cons | Why Not |
|---|---|---|---|
| Rewrite in Next.js with Supabase client access | Popular stack, built-in auth | Discards tested ledger, Wallet and measurement code; isolation rests on browser-facing row policies | More risk for no customer benefit |
| One virtual machine with SQLite | Cheapest, least change | Patching, backups and failover become manual | Weak fit for paying shops |
| Keep the local demo and resell a platform | Fastest revenue | No ownership or margin control | Declined by the operators |

## Consequences
### Positive
- Existing rules and tests carry over. Postgres row locks replace SQLite's global write lock.
### Negative
- Tests need a Postgres server. Two providers to manage.
### Risks
- Connection exhaustion from many instances: use the provider's pooler and a small client pool.

## Dependencies
Supabase Pro and a domain at launch. Stage 2 Wallet updates will need a background sender.
