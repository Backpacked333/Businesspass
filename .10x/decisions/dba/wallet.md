# DBA: wallet

Migration `004_wallet.sql`. Every change adds something, so the version already running keeps working.

- `shops`: `wallet` switch, contact details, and a location that is whole or absent.
- `wallet_issuers`: one Apple and one Google connection for everyone, and one of each per shop. Private keys are sealed with `TAPT_SECRET`.
- `wallet_passes`: one current pass per member and platform, enforced by a partial unique index. The row is also the queue entry (`due_at`, `attempts`, `version`), so there is no separate queue to fall out of step.
- `wallet_devices`: which phones hold a pass. `wallet_classes`: what Google last got for each shop.
- Partial index on `due_at` keeps the every-minute check cheap when nothing is due.
- Rows are locked in id order. A stamp locks the member first, then the pass. Making a pass takes the same member lock.
- Row level security is on for every table, with no policies, as elsewhere.
