# DBA: live-service

Schema in `returnkit/migrations/001_initial.sql`. Migrations are numbered SQL files, applied once under an advisory lock.

- Every shop-owned row has `shop_id`. Composite foreign keys make a cross-shop reference impossible.
- `events` is append-only and stores resulting balances, so a retry returns the first answer. `members` holds the current balance, updated under a row lock in the same transaction.
- `(shop_id, key)` is unique for safe retries. `undoes` is unique, so nothing is undone twice.
- Row level security is on for every table with no policies. Only the server's own role can read data.
- Indexes: events by member and by time, member email per shop, session and link owners.
- Tokens are stored only as SHA-256 hashes, passwords and PINs as scrypt hashes, authenticator secrets encrypted.

Later: partition or summarise `events` if one shop passes a few million rows. Not needed for stage 1.
