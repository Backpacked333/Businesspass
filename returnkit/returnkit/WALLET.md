# Wallet issuance for the local pilot

The pilot's web card and receipt ledger work without Apple or Google credentials. Optional signing creates a **snapshot** of a test membership. The web card and staff ledger remain authoritative. An old QR, Wallet balance or screenshot cannot establish that a reward is still available. Staff should look up the code at the correct shop and check the current earned balance.

No merchant accounts, signing keys, hosted endpoints or public deployments are included. Use test identities and synthetic members. Keep this demo bound to loopback. A different phone cannot reach a computer's localhost. For controlled testing, transfer the signed Apple file privately to a test device or open the Google link in an authorized test account. Avoid storing links in analytics or logs. A signed token is readable and contains the member ID.

## Try the offline checks

From the project folder, inside a virtual environment, run the following.

```sh
python3 -m pip install -r requirements-wallet.txt
python3 -m unittest -v test_wallet
```

The tests generate temporary local certificates and keys. They check the Apple archive, manifest, QR data, issuer separation, location handling, and the Google signature and claims. OpenSSL on PATH enables an independent check of the detached Apple signature. Test fixtures have no issuer authority. Acceptance by Apple or Google still needs a real merchant-authorized test.

## Configure each merchant separately

Use the prefixes `RETURNKIT_JUNIPER_` and `RETURNKIT_FORMA_`. Append each suffix below to the relevant prefix. Example variable names include `RETURNKIT_JUNIPER_APPLE_P12` and `RETURNKIT_FORMA_GOOGLE_CLASS_ID`. File variables must contain absolute paths outside the repository. Restrict permissions to the local service user. Keep credentials out of source control, browser code, tickets and backups shared with others. Use separate merchant-controlled signing identities and plan certificate renewal and rotation before a real launch.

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

## Application interface

After setting variables, restart the local server. `wallet.available("juniper")` returns independent booleans for each provider. Without a slug, each boolean means that at least one supported shop passes local checks. Only show Wallet actions after checking the specific shop. Filesystem and signing checks cannot verify external permissions, class approval, logo reachability or device acceptance.

| Local route under `/api/{slug}/members/{code}/` | Result |
| --- | --- |
| `apple.pkpass` | `wallet.issue_apple(card)` returns signed pass bytes served as `application/vnd.apple.pkpass`. |
| `google` | `wallet.issue_google(card)` returns a signed URL used in an HTTP 303 redirect. |

Build the input dictionary from the server's store and member records. It needs `slug`, `name`, `member`, `stamps`, `goal`, `rewards`, `reward` and `visits`. The issuer functions raise `WalletError` on invalid data or missing credentials. A static QR is a lookup code and can be copied. Before handling real rewards, add member authentication, staff permissions, rate limits, auditable POS receipt verification, live balance updates, and revocation. Use the official Wallet badges and review current brand requirements before public distribution.
