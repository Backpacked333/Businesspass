# ADR-003: Points use the same ledger as stamps

**Status:** Accepted
**Date:** 2026-12-30
**Feature:** points
**Author:** 10x-Team (Architect + Staff Engineer)

## Context
Shops can now choose a punch card or points by amount spent. The ledger already handles row locks, safe retries, undo, receipts and reports for stamps.

## Decision
Add `points` to `members` and `points_delta`, `points_after`, `amount_cents`, `prize_id` and `prize_name` to `events`. Earning is still a `visit` event and using a reward is still a `redeem` event. A `prizes` table holds each points shop's rewards. `shops.kind` picks the rules.

## Alternatives Considered
| Alternative | Pros | Cons | Why Not |
|-------------|------|------|---------|
| A separate points ledger | Clean split | Two copies of undo, retry, receipt and report code | Twice the places for a balance bug |
| Store points in the `stamps` column | No new columns | One column with two meanings, and a goal lowered later could corrupt a balance | Unsafe to read or change |
| Both kinds on one card | Flexible | Harder for staff and customers to follow | Nobody asked for it |

## Consequences

### Positive
- Undo, retries, replacement, pausing, visit counts and repeat rate work for points with the same code.

### Negative
- Some columns are empty for one kind. A check constraint requires a goal and reward for punch shops only.

### Risks
- Staff can mistype a total. The points are shown before saving, and undo covers a minute.

## Dependencies
- Depends on ADR-002. Expiry or tiers later would add events, not change balances directly.
