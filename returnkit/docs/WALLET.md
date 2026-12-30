# Apple and Google Wallet signing

This is groundwork for stage 2. `service/wallet.py` signs a **snapshot** of a card. No page or route uses it yet, and passes don't update after they are saved. The web card stays the source of truth, so staff should always go by the balance the counter shows.

No signing keys or issuer accounts are included. A signed pass is readable and contains the card code, so treat it as private.

## Run the checks

```sh
python -m unittest tests.test_wallet
```

The tests make temporary certificates and keys. They check the Apple archive, its manifest and signature, the QR data, and the Google signature and claims. Only a real issuer account can show that Apple or Google accepts a pass.

## Configure each merchant separately

Settings are read per shop. The prefix is `RETURNKIT_`, then the shop's web address in capitals with hyphens as underscores. The shop at `/s/corner-cafe` uses names such as `RETURNKIT_CORNER_CAFE_APPLE_P12`. File variables must contain absolute paths outside the repository. Restrict permissions to the local service user. Keep credentials out of source control, browser code, tickets and backups shared with others. Use separate merchant-controlled signing identities and plan certificate renewal and rotation before a real launch.

### Apple Wallet

In the merchant's [Apple Developer account](https://developer.apple.com/help/account/capabilities/create-wallet-identifiers-and-certificates/), register a Pass Type ID and issue its pass signing certificate. Export the certificate with the matching private key as a password-protected PKCS#12 file. Obtain the corresponding WWDR intermediate from [Apple PKI](https://www.apple.com/certificateauthority/). Check which intermediate issued the certificate.

| Suffix | Value |
| --- | --- |
| `APPLE_PASS_ID` | Exact registered identifier beginning with `pass.` |
| `APPLE_P12` | Path to the merchant's PKCS#12 file |
| `APPLE_PASSWORD_FILE` | Path to the password file. Omit only for an unencrypted test key. |
| `APPLE_WWDR` | Path to the matching Apple WWDR intermediate certificate in DER or PEM format |
| `APPLE_LOCATION` | Optional latitude and longitude separated by a comma, in that order, for a single approved shop location |

The adapter checks that the configured intermediate signed the leaf certificate, checks dates, and derives the team ID from the certificate. This offline preflight does not independently validate Apple's full root chain or revocation status. Supply official issuer files. The [pass package](https://developer.apple.com/documentation/walletpasses/building-a-pass) includes an original icon, member QR, stamps, rewards and visit counts at issue. [Location relevance](https://developer.apple.com/documentation/WalletPasses/showing-a-pass-on-the-lock-screen) lets the device decide when to display the card. Delivery, timing and a precise radius cannot be promised. The app receives no walk-by event.

To refresh a snapshot, download the new file and open it again in Wallet. The pass type and serial number remain stable for the same merchant and member. This pilot has no Wallet update service or push registration.

### Google Wallet

Create the merchant's [issuer account](https://developers.google.com/wallet/retail/loyalty-cards/getting-started/issuer-onboarding). Enable the Google Wallet API and [authorize a service account](https://developers.google.com/wallet/retail/loyalty-cards/getting-started/auth/rest) for that issuer. Configure the merchant's [LoyaltyClass](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass) ahead of time, including the correct issuer name, program name and hosted program logo. Use a class approved for the intended audience. Demo issuers are restricted to permitted test accounts. Request publishing access before public issuance.

| Suffix | Value |
| --- | --- |
| `GOOGLE_SERVICE_ACCOUNT` | Path to an authorized merchant service account JSON file with its private RSA key |
| `GOOGLE_CLASS_ID` | Full existing class ID in the form `numericIssuerID.classSuffix` |

The adapter signs a [Save to Google Wallet URL](https://developers.google.com/wallet/retail/loyalty-cards/web) locally. The user's browser contacts Google only when the link is opened. The class supplies the logo. The object includes a QR member code and stamp count at issue. Reopening that link cannot be relied on to update an existing object. The pilot has no authenticated [object update service](https://developers.google.com/wallet/reference/rest/v1/loyaltyobject), campaign delivery or Google location configuration.

## Use it from code

`wallet.available(slug)` returns whether each provider's files look usable for that shop. `wallet.issue_apple(card)` returns signed pass bytes, and `wallet.issue_google(card)` returns a save link. Both need `slug`, `name`, `member`, `stamps`, `goal`, `rewards`, `reward`, `visits` and `color`, and raise `WalletError` on invalid data or missing credentials.

Stage 2 still needs routes, live balance updates and the official Wallet badges. Before building it, confirm with Apple whether one pass certificate may cover many merchants.
