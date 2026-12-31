# QA: live-service

Checked 2026-12-30. Report: `reviews/2026-12-30-qa-report.md`.

- Python tests run against a real Postgres, never a stand-in, because the ledger relies on row locks and unique keys.
- Browser tests drive the real app in Chromium, scanning real QR codes through a fake camera.
- Every screen is checked with axe (WCAG 2.2 A and AA) and for sideways scrolling at 320 px.
- Gate: both suites pass on GitHub before merging.
- Not covered by automation: real phone cameras, Safari, paper signs under shop lighting.
