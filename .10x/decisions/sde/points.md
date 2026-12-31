# SDE: points

- `ledger.py` earns and spends points under the same lock, retry key and undo rules as stamps (ADR-003).
- Points are floor(cents × rate / 100). Totals run from $0.01 to $10,000.
- If a reward's cost changed since the counter loaded, it is refused (`prize_changed`) and shown again.
- The card type locks once anyone has joined.
