# QA report: wallet

Date: 2026-12-30. Result: ready to try with real Apple and Google accounts.

| Check | Result |
| --- | --- |
| Python tests | 103 of 103 pass, 40 of them for Wallet |
| Browser tests | 13 of 13 pass |
| Accessibility (axe, WCAG 2.2 A and AA) and 320 px width | No violations |
| Printed signs, read at 30, 60 and 150 dpi | 21 of 21 read |
| 600 stamps, six at once, two saved cards each | Median 19 ms, 95th percentile 27 ms |
| 1,200 card updates | 16.1 seconds, against stand-ins on one machine |

## Found and fixed
- A slow, old update could land after a newer one and leave a card one stamp behind.
- A failed update's reason wasn't logged.
- The independent review found ten more. See `2026-12-30-wallet-security-review.md`.

## Not done
- Nothing has been sent to Apple or Google, and no card was added to a real phone.
- No real tablet, Safari or paper sign.
