# SDE: wallet

Built 2026-12-30, following ADR-004.

- `service/outbox.py`: marks saved passes as due inside the change's own transaction. `service/courier.py`: sends them.
- `service/issuers.py`: Apple and Google connections, shared or per shop. The server makes Apple's key and request file, so no Mac or .p12 is needed.
- `service/wallet.py`: the pass and the Google class, object and save link. `service/art.py`: strips, hero pictures and logos.
- `service/wallet_web.py`: customer links, Apple's device service, pictures, the every-minute sweep and operator routes.
- `static/wallet.js`: the connection steps for operators. The shop page, counter and owner pages gained buttons, a background send and contact details.
- The counter has a manifest and icons, and pairs from inside the page.
- `TAPT_NAME` changes the product name on every page, sign and pass.
- `tests/stand_ins.py`: a push service over HTTP/2 that demands the pass certificate, a Google service, and an iPhone that verifies each pass.

## Differences from the plan
- Google's class is tracked by a fingerprint of what was last sent, not a flag. A flag could be cleared by a change that arrived during a send.
- A sender may settle a pass only if its own lease is still in place. Version numbers alone let a slow, old send have the last word. The busy-shop test found this.
- Official Wallet button artwork is not in the repository. Its terms are for account holders, so operators add the files. A plain button shows until then, and the dashboard says so.

## Known limits
- No offline page. An installed counter that starts without internet shows the browser's own error.
- Google has no reliable signal for removing a card, so a removed Google card still counts as saved.
- The first Apple download draws its pictures while the customer waits.
