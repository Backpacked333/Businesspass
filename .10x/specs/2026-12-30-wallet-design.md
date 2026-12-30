# Live Apple and Google Wallet cards

Status: approved 2026-12-30. Replaces the offline signer in `service/wallet.py`. The web card doesn't change.

## What customers get
- On an iPhone, the card page offers **Add to Apple Wallet**. On Android it offers **Add to Google Wallet**. On a computer it offers both. No app is installed.
- The Wallet card has the shop's color, woven pattern, logo and stamps or points, plus the same QR code staff already scan.
- It updates by itself after a stamp, points, a reward, an undo or a change to the shop. When a balance moves, the phone can show the new status, such as "2 stamps to go" or "Free coffee ready".
- If the shop has a location, the phone may suggest the card nearby. The phone decides when.
- The back of the card holds the shop's contact details, its rewards and the customer's private web card link.

## What shops and operators get
- Owners add a contact address, phone or email, and an optional map location. They see how many members have a saved card.
- An operator turns Wallet on per shop, because it may be sold as an extra.
- Operators connect Apple by downloading a request file, uploading it to Apple and uploading the certificate Apple returns. They need no Mac and no password file. They connect Google with an issuer ID and a service account file.
- A connection can be shared by every shop, or belong to one shop. A shop's own connection wins.

## Rules
- Buttons show only when Wallet is on, the shop has an address and a phone or email, and a working connection exists. Apple requires contact details on every pass.
- Stamping never waits on Apple or Google and never fails because of them. A change marks the pass as due. A separate request sends it, and a sweep runs every minute as a backup.
- Several changes before a send become one update with the newest balance.
- A failed send is retried, first after 30 seconds and then less often, up to 12 times. A later change starts again.
- Replacing a lost card cancels its Wallet pass at once. The old pass never receives the new code. The customer adds the new card to the new phone.
- A saved pass keeps the connection it was made with, because Apple doesn't allow that to change.
- A change to the whole shop updates cards silently. Only a change to a customer's own balance can alert them.
- Google allows three alerts per card in 24 hours. Extra alerts are dropped, but the card still updates.
- Passes carry no name or email.
- The product name is one setting, `TAPT_NAME`.

## The counter
The counter page can be installed on a tablet's home screen and opens full screen. An installed counter that isn't paired yet can scan the pairing code itself, because an installed app may not share the browser's sign-in.

## Not included
An App Store app, tap-to-stamp (NFC), Apple's iOS 27 poster style, campaign messages, working offline, and converting an address to a map position.

## What only a real account can prove
That Apple accepts the certificate and the pass, that a phone receives an update, how the card looks in Wallet, and that Google approves the issuer. Tests use temporary certificates and stand-in servers.

## Open question
Whether Apple accepts one company's certificate for many shops. The agreement's Attachment 5 says a Pass Type ID may not be used "to sign a third party's pass". Both setups are built. Don't sell Wallet cards until Apple answers.
