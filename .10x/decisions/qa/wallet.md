# QA: wallet

Checked 2026-12-30. Report: `reviews/2026-12-30-wallet-qa-report.md`.

- Tests run against stand-ins for Apple's push service, Google's API and a phone, all speaking the real protocols over real TLS. Certificates come from a temporary authority.
- The hardest cases are forced, not left to chance: a card replaced mid-download, two senders at once, a sender cut off, a slow Google, a reconnect during a failing send.
- Gate: both suites pass on GitHub before merging.
- Not covered: whether Apple and Google accept the cards. That needs real accounts, a live site and real phones.
