# Apple Wallet and Google Wallet

Customers can keep their card in their phone's own wallet. It has the shop's color, pattern, logo, stamps or points and QR code, and it updates after each scan. The web card keeps working either way.

Nothing shows to customers until all of these are true:

- A connection to Apple or Google is working.
- Wallet cards are turned on for the shop, from that shop's page.
- The shop has an address, and a phone number or email. Apple requires contact details on every card.

No real Apple or Google account has been used yet. Tests use temporary certificates and stand-in servers, so try both on real phones before you offer this to a shop.

## Before you sell it: ask Apple

One certificate can sign cards for every shop, or each shop can have its own. The app supports both. Apple's [program agreement](https://developer.apple.com/support/terms/apple-developer-program-license-agreement/) says a Pass Type ID may not be used to sign a third party's pass, and its [review guidelines](https://developer.apple.com/app-store/review/guidelines/) mention a certificate assigned to the brand's owner. Get a written answer through [Apple's developer support](https://developer.apple.com/contact/) first. A message you can send:

> We run a loyalty card service for independent shops. Each shop has its own card design, and our service creates and updates the cards. We'd like to offer the cards in Apple Wallet as store card passes.
>
> 1. May we sign passes for many shops with one Pass Type ID that belongs to our developer account, if each shop has authorized us in writing and its name and contact details are on its passes?
> 2. If not, must each shop enroll in the Apple Developer Program and own the Pass Type ID, or may we create a separate Pass Type ID for each shop in our own account?
> 3. If a shop owns its Pass Type ID, may it give us a certificate made from a signing request that our server created, so that we sign and update passes for it?

If Apple wants one per shop, connect each shop's own certificate from its page, under Wallet cards. Cards already saved stay with the certificate they were made with, so settle this before many are saved.

Google's [terms](https://developers.google.com/wallet/generic/resources/terms-of-service) cover issuing for other businesses. Get each shop's authorization in writing.

## Connect Apple

You need an [Apple Developer Program](https://developer.apple.com/programs/) membership, $99 a year. You don't need a Mac.

1. In `/admin`, under Phone wallets, choose Connect beside Apple Wallet and download the request file.
2. On Apple's developer site, add a Pass Type ID that starts with `pass.`. Create a certificate for it and upload the request file.
3. Download the certificate and add it in the same window.

The certificate lasts about a year. `/admin` warns 30 days ahead. Renew the same way, with the same Pass Type ID. If it runs out, saved cards stay on phones but stop updating, and they catch up after you renew.

## Connect Google

An issuer account is free but needs Google's approval. Until then it runs in demo mode, and only test accounts can save cards.

1. In the [Google Pay and Wallet Console](https://pay.google.com/business/console), turn on Google Wallet and copy the issuer ID. Request publishing access there.
2. In Google Cloud, turn on the Google Wallet API. Create a service account and a JSON key for it.
3. In the Wallet Console, add the service account's email as a user with Developer access.
4. In `/admin`, choose Connect beside Google Wallet. Enter the issuer ID and add the JSON file. We check that it works before saving it. Then delete your copy of the file.

## Add the official buttons

Apple and Google both require their own button artwork, so it isn't included here. Make the repository private, add the files below and release. The page uses a plain button until they exist.

| File | Where it comes from |
| --- | --- |
| `static/wallet/apple.svg` | [Apple's guidelines](https://developer.apple.com/wallet/add-to-apple-wallet-guidelines/), once you're a member |
| `static/wallet/google.svg` | [Google's guidelines](https://developers.google.com/wallet/generic/resources/brand-guidelines), the English SVG |

## How updates travel

1. A stamp marks the customer's saved cards as due, in the same database transaction. It never waits for Apple or Google.
2. The counter then asks the server to send what's due, without waiting for an answer.
3. Every minute, Vercel calls `/api/cron/wallet` to send anything left.
4. Failed sends are retried after 30 seconds, then less and less often, up to 12 times. The next visit starts again with the newest balance.

For Apple, we tell the phone something changed and it downloads the new card. For Google, we replace the card on Google's side. Google shows at most three alerts per card a day, but the card itself always updates.

## Good to know

- Each phone decides if and when to show an update or suggest a card nearby. Neither can be promised to shops.
- Replacing a lost card cancels its wallet card. The customer adds the new one from the new phone.
- Turning Wallet off for a shop hides the buttons. Cards already saved keep updating.
- Wallet cards carry the card code and no name or email. Anyone holding the phone can show the card, like a paper one.
- Google doesn't tell us when someone removes a card, so the saved count can run a little high.

## Test it

```sh
python -W ignore -m unittest tests.test_wallet
```
