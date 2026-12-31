# DevOps: wallet

- Vercel calls `/api/cron/wallet` every minute with `CRON_SECRET`. This needs the Pro plan.
- Sending starts no new batch after 15 seconds and each batch stops within 10, inside the 30-second function limit.
- Run migration `004_wallet.sql` before releasing. It only adds, so the running version keeps working.
- Rolling back is safe: older code ignores the new tables, and saved cards catch up after the next release.
- Never change `TAPT_SECRET` casually. Every wallet connection would need connecting again.
- `TAPT_NAME` sets the product name. The default is Punch Pass.
