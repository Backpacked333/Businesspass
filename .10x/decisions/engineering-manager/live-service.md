# Live service: plan
1. Clean up the duplicate upload, new layout, migration runner and schema.
2. Ledger with concurrency tests.
3. Auth: accounts, invites, authenticator codes, devices, staff PINs, throttles.
4. Shops, logo handling, QR and PDF sign, reports.
5. Web routes, security headers, cross-shop tests.
6. Customer page. 7. Counter with camera scanning. 8. Owner and operator pages.
9. Browser tests, accessibility and visual review.
10. CI, deployment config, runbook, README.

Risks: camera decoding (tested with a recorded video feed), real iPhones (needs a person), Vercel specifics (needs a first deployment).
