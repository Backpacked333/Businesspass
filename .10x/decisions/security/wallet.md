# Security: wallet

Checked 2026-12-30. Review: `reviews/2026-12-30-wallet-security-review.md`.

- **What matters most:** whoever holds a lost phone must never receive the replacement code.
- **How:** replacing a card locks the member, then its passes. Making a pass checks the presented code again under the same lock. Drawing a pass locks it, so a replacement waits.
- **Keys:** private keys are made on the server or uploaded once, sealed with `TAPT_SECRET`, and never sent back.
- **Apple's device routes:** each pass has its own token. Wrong tokens get the same answer as unknown passes.
- **Public pictures:** only for shops that have used Wallet, and only for balances a card can have. One address per picture, so copies can be cached.
- **Accepted:** anyone holding a phone with the card can show it, as with a paper card.
