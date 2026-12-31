# Status
Phase: Delivery Complete (Phase 6) for wallet. Not deployed: that needs the owners’ accounts and go-ahead.
Specs approved 2026-12-30: live service, points, wallet. ADRs: 001 stack and hosting, 002 devices and ledger, 003 points, 004 wallet.
Name: Punch Pass, chosen 2026-12-30. Internal names keep `tapt`. Confirmed after the owners saw the name conflicts, see handoff.

## New look, on hold
The owners turned down the glass cards, then the colorful home page that followed ("the wrong direction 100%"). Which parts were wrong isn't known yet: the color blocks and stamps, the sample shops' logos and cards, or the layout. Don't extend it before they say.
- [x] Glass removed (`static/glass.js`, `service/scene.py`)
- [x] Flat cards: dots, icons or number, solid or gradient, chosen by each shop (migration 007)
- [x] A wide logo stands alone at the top of a card. Without a logo, the name is set in one of eight letterings (`service/letters.py`)
- [x] Home page draft: made-up shops with drawn logos, colored sections, Wallet mentioned less. **Turned down**
- [ ] Owners name what's wrong, ideally with a site or app they like
- [ ] Settle 007 before anything is deployed
- [ ] Redo `static/home/share.png`, which still shows an old card, then the decision records

## Home page and icons, 2026-12-31
- [x] Home page with card maker and requests
- [x] Our own stamp shapes and interface icons, used everywhere
- [x] Server and browser tests

## Premium redesign, 2026-12-31
- [x] Stamp shapes shared by the web card, wallet card and sign
- [x] Every screen redesigned, with an app layout for owners and operators
- [x] Owner reports: customer groups, busiest times, member list
- [x] Tests, sign scans, accessibility, load check

## Wallet tasks
- [x] 1 Migration, queue and hooks
- [x] 2 Credentials
- [x] 3 Artwork and passes
- [x] 4 Sender
- [x] 5 Routes
- [x] 6 Screens
- [x] 7 Installable counter, product name
- [x] 8 Verification
- [x] 9 Guides
