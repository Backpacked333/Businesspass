# SRE: live-service

- **Target:** 99.9% of `/healthz` checks pass each month, about 43 minutes down.
- **Monitor:** an outside uptime check on `/healthz` every minute, alerting both operators. It covers the app, the database and pending migrations. To be set up at launch.
- **Failure limits:** a request gives up after 5 seconds waiting for a card and 10 seconds in total on a query, so one stuck request can't stop a shop.
- **Lost connections:** a counter can safely press Try again. Each action has a key and counts once.
- **Data loss:** up to a day with Supabase Pro's daily backups. Practise a restore before the first paying shop.
- **Runbook:** `returnkit/docs/RUNBOOK.md`.
