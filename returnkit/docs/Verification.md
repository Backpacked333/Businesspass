# Returnkit demo verification

The local app was checked with fictional members and fresh SQLite databases. The counter reads the selected card independently of the browser’s own card. Enrollment, QR generation and event recording run on the local server.

## Results

- All 21 Python tests passed, covering the API, concurrency, shop isolation, optional Wallet signing with temporary test credentials and the campaign comparison. The installed environment passed `pip check`.
- Both [repeatable browser tests](../tests/README.md) passed in Chrome. They cover delayed replies, one card saved while serving another, receipt reuse, a failed totals refresh, a dropped event response, session expiry, card recovery and multiple saved rewards.
- A separate walkthrough started each shop with staff signed in and an empty ledger. From clicking **Join for free** to the updated redemption count, automation took 0.49 seconds for Forma and 0.71 seconds for Juniper, with reduced motion enabled. These are individual local automation times. The suggested two-minute spoken presentation still needs a timed rehearsal with a presenter.
- Forma recorded one member, four visits, one repeater and no redemptions on T004. Reusing T004 left the pass intact. T005 changed only Redeemed to one. Juniper needed eight visits and a ninth receipt for redemption.
- Two tabs confirmed different redemption receipts against the same remaining pass. One succeeded. The other received a conflict and cleared the stale selection. The final ledger contained four visits and one redemption.
- The browser checks also exercised manual and keyboard entry, cancellation, sign-out, QR display, clipboard copy, disabled camera access, a simulated QR detector and camera shutdown. A delayed Forma response arriving after the switch to Juniper left Juniper on screen.
- The normal walkthrough had no JavaScript errors. Duplicate receipts and the losing simultaneous redemption produced the expected HTTP 409 responses. The interruption tests intentionally injected failed requests.

## Visual checks

The in-app browser was used for the first enrollment, sign-in and stamp. The separate Browser plugin was unavailable. Playwright in Chrome provided repeatable captures at fixed sizes and the ability to delay or drop individual requests. Native 1280 × 720 reference and live views were compared side by side. Additional checks used 768, 375 and 320 CSS pixels, 200% root text sizing and reduced motion.

| Area | Comparison and changes |
| --- | --- |
| Layout | The card, action column and four totals follow the approved Forma layout. On narrow screens the card moves above the action. Enlarged text can move totals to two rows. |
| Type and color | The wordmark, Georgia titles, small card labels, dark plum, peach and warm ivory match the reference. Juniper uses dark green, lime and a heavier shop name. |
| Artwork | Forma uses 43 rotated SVG ellipses. Juniper’s cup was resized to clear the fourth stamp at laptop and phone widths. |
| Copy | The earned-pass heading, explanation, recorded receipt, two actions and four total labels match the approved example. The card suffix comes from the actual selected member. |
| Controls | The receipt field opens after a successful lookup. The scan label stays on one line. Duplicate warnings sit beside the receipt. Enter confirms the active action. |
| Live app | The real shop selector and staff tools replace the simulation frame and replay button. An unselected program preview has no member identifier. The QR, complete code and optional Wallet links stay in My card. |

The earlier [design image](Design.png) is retained as a record of the original prototype.

## Limits

The camera tests used simulated input. Physical QR scanning, a hardware scanner, live Wallet issuers and device installation remain unverified. Wallet passes are snapshots. The campaign analysis uses separate data. A stamp by itself cannot verify a transaction or prove incremental revenue.

## Juniper artwork

The built-in image generator created [juniper.png](../juniper.png) with this prompt.

> Draw a single porcelain cappuccino cup and saucer, viewed from above at a slight tilt, with simple leaf latte art and a curling wisp of steam. Use refined vintage engraving with bold pale lime cream ink (#def893) and deep forest green hatching (#153821). Keep a pale outline so the cutout reads clearly at 160px on a dark green background. Square composition, handle on right, centered full silhouette with a small transparent margin. Transparent PNG, artwork only. No text, extra objects, frames, shadows, background or glow.
