# Live service: implementation approach
- `service/` holds the modules, `migrations/` SQL, `pages/` HTML, `static/` assets, `tests/` all tests. `app.py` exposes `app`.
- Ledger: lock the member row, check for the key, check rules, insert the event with resulting balances, update the member.
- Undo only the member's latest live event, inside the time limit. That guarantees an exact restore.
- Double-stamp wait reads the last live visit event, so an undo also clears the wait.
- Port the old API cases to the ledger first; they define correct behavior.
