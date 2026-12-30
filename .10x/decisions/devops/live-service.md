# DevOps: live-service

- **Tests on GitHub:** `.github/workflows/test.yml` runs the Python and browser suites on every pull request, each with its own Postgres.
- **Hosting:** Vercel, root directory `returnkit`, next to a Supabase database in US East.
- **Deploying:** merging to the main branch. Migrations run by hand first and only add, so both versions work during a release.
- **Rolling back:** Vercel's Instant Rollback. Migrations stay in place.
- **Settings:** `DATABASE_URL`, `RETURNKIT_SECRET`, `RETURNKIT_URL`. None are in the repository.
- Nothing is deployed yet. Steps: `returnkit/docs/RUNBOOK.md`.
