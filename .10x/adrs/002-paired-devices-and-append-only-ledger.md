# ADR-002: Paired counter devices and an append-only ledger

**Status:** Accepted
**Date:** 2026-12-30
**Feature:** live-service
**Author:** 10x-Team (Architect + Staff Engineer)

## Context
A six-digit shop PIN is acceptable on one computer and weak on the internet. Typing a receipt number per stamp slows the counter, but it was also what made retries safe.

## Decision
A counter works only on a device paired through a short-lived, single-use link. Staff PINs work only on that device, and the server takes the shop from the device, never from the request. Every ledger action carries a one-time key, unique per shop, and stores its resulting balance, so a retry returns the original result. Undo appends a reversing event. Receipts are optional and held in their own table so an undone receipt can be used again.

## Alternatives Considered
| Alternative | Pros | Cons | Why Not |
|---|---|---|---|
| Full email login for every staff member | Familiar | Slow on shared tills, high turnover | Poor fit for a counter |
| Shop-wide PIN with throttling | Simplest | Guessable remotely, no record of who acted | Too weak |
| Editing balances directly on undo | Less data | Loses history | Disputes cannot be explained |

## Consequences
### Positive
- Actions are attributable, revocable and safe to retry.
### Negative
- Pairing is one more setup step.
### Risks
- A stolen paired device: owners can revoke it at once, and it still needs a staff PIN.

## Dependencies
Stage 2 Wallet updates will read from the same events.
