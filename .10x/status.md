# Status
Phase: Delivery Complete (Phase 6) for wallet. Not deployed: that needs the owners’ accounts and go-ahead.
Specs approved 2026-12-30: live service, points, wallet. ADRs: 001 stack and hosting, 002 devices and ledger, 003 points, 004 wallet.
Name: Punch Pass, chosen 2026-12-30. Internal names keep `tapt`. Confirmed after the owners saw the name conflicts, see handoff.

## New card look, in progress
The glass cards on this branch are a draft the owners turned down as overdone. Don't ship or extend them.
- [x] Look settings on shops and card requests (migration 007), Wallet pass preview, home page led by Apple Wallet
- [x] Server and browser tests pass on the draft
- [ ] Owners pick the clean style: dots, icons, number or soft panel. Flat color, no shine, shadows or wavy backgrounds
- [ ] Build it in place of `static/glass.js` and `service/scene.py`, and cut the settings it doesn't need from 007 before anything is deployed
- [ ] Redo `static/home/sign.webp` and `share.png`, then the decision records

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
