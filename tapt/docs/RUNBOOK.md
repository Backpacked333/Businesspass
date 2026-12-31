# Runbook

## First launch

1. **Domain.** Buy and settle on it first. Signs carry the address, so changing it means reprinting every sign.
2. **Repository.** Make it private.
3. **Database.** Create a Supabase project in US East (North Virginia), next to the app. Use the Pro plan: free projects pause when idle and have no daily backups. In the project's API settings, turn off the Data API. The app doesn't use it.
4. **App.** In Vercel, import the repository and set the root directory to `tapt`. For Production, set:
   - `DATABASE_URL`: from Supabase's Connect panel, the shared pooler in transaction mode (port 6543)
   - `TAPT_SECRET`: 32 or more random characters. Save a copy in your password manager.
   - `TAPT_URL`: the public address, starting with `https://`
   - `CRON_SECRET`: another 32 or more random characters, for the every-minute wallet check
   - `TAPT_NAME`: the product's name, if it isn't Punch Pass. It appears on every page, sign and wallet card.

   Use Vercel's Pro plan. On the free plan, a check that runs every minute stops the release.
5. **Preview deployments.** Give them their own database or leave their `DATABASE_URL` empty. Never point them at the live one.
6. **Tables and first operator.** On your computer, set the same three values in the terminal, then run:

   ```sh
   python manage.py migrate
   python manage.py create-operator you@example.com
   ```

7. **Home page.** `/` says cards work in Apple Wallet and Google Wallet. If either isn’t connected yet, take that question out of `pages/landing.html` before you launch.
8. **Check.** `/healthz` should say `{"ok": true}`. Add a test shop, then join, stamp, undo and redeem with a real iPhone and a real Android phone. Print the sign and scan it from the paper. Pause the test shop when done.

## Add a shop

1. In `/admin`, choose Add a shop, then a punch card or points. The web address can't change later, and the card type locks when the first customer joins.
2. Pick the colors and stamp shape, and add the logo and links, under Shop. Add staff and a device under Counter.
3. Print the sign from the same page.
4. Choose Invite owner and send them the link privately. It works once, within 72 hours. If the email already has an account, you're asked to confirm before it gets this shop too.

5. To offer wallet cards, connect Apple or Google first ([WALLET.md](WALLET.md)). Then fill in the shop's contact details under Shop and choose Turn on beside Wallet cards.

## Answer a request

Cards sent from the home page wait in `/admin` under Requests. No email is sent, so look there daily. Get in touch, then choose Set up shop to start with their card, or Remove. Both delete the request.

## Set up a counter tablet

1. On the tablet, open `/counter`, then add it to the home screen from the browser's Share or menu button. It opens full screen, like an app.
2. Open it from the home screen and choose Scan the setup code.
3. On another screen, open the shop's Counter page, choose Add a device and point the tablet at the code.

## Release a change

1. Open a pull request and wait for both test jobs to pass.
2. If it adds a migration, run `python manage.py migrate` against the live database before merging. Migrations must work with the version already running, so add columns first and remove them in a later release.
3. Merge. Vercel deploys the main branch.
4. Check `/healthz` and stamp a card in the test shop.

**Roll back** with Instant Rollback in Vercel. Migrations are not reversed, which is why they must stay compatible.

## Watch it

- Point an uptime monitor at `/healthz` every minute, with alerts to both operators. It checks the app and the database.
- Aim for 99.9% of checks passing each month, which allows about 43 minutes down.
- Look at Vercel's error logs weekly. Expected refusals, such as a wrong PIN, are not errors.
- `/admin` warns about wallet connections that need renewing, and about saved cards that are late to update.
- `/admin` marks a shop Quiet after 7 days without a visit. Call them.

## When something breaks

| What you see | Likely cause | What to do |
| --- | --- | --- |
| `/healthz` says migrations are pending | A release needed one | Run `python manage.py migrate` |
| `/healthz` returns 503 or "briefly unavailable" | The database is down, paused or out of connections | Check Supabase's status and the project's health page |
| Every page returns 500 after a release | A missing setting or a bug | Check Vercel's logs, then roll back |
| Staff can't scan | Camera blocked | Allow the camera for the site in the browser's settings, or type the code |
| "Not sure that went through" | The shop's internet dropped | Press Try again. It never counts twice. |
| "Too many attempts" | Five wrong PINs, or eight wrong passwords | Wait the time shown |
| "Too many wrong PINs today" | 30 wrong PINs for one person | The owner sets a new PIN under Counter |
| A counter device is lost | | Remove it under Counter. It stops at once. |
| `/admin` says a wallet certificate needs renewing or ran out | Apple's certificates last about a year | Renew it under Phone wallets, or on the shop's page if it has its own |
| `/admin` says Apple Wallet or Google Wallet needs attention | The service refused our account | Read the reason shown. Connect again with a new certificate or key. If the reason mentions `TAPT_SECRET`, put the old value back or connect again. It clears after the next successful send. |
| `/admin` says cards are waiting to update | Apple or Google is slow or down | Nothing. Stamps are safe and the cards catch up. |
| Customers don't see a wallet button | Something is missing | Open the shop's page. Wallet cards says what. |
| A wallet card shows an old balance | The phone was offline, or alerts are off for it | Go by the counter. On an iPhone, open the card's details and pull down to refresh. |
| Staff leave | | Turn off their PIN under Counter |
| An owner leaves or sells a shop | | In `/admin`, Remove from that shop, or Turn access off for all of them |
| The sign won't download | A character the sign can't print yet, such as Hebrew, Arabic or emoji | Take it out of the shop name or reward |
| An operator loses their authenticator | | Another operator makes a New sign-in link, or run `python manage.py reset EMAIL` |
| A customer asks to be forgotten | | Members, search for their email or card code, open them, Erase their details |

**Restore data.** Supabase Pro keeps daily backups for 7 days. Restoring replaces the whole database, so pause every shop first and expect to lose stamps made since the backup. Practise once before you have paying shops.

**If a secret leaks.** Reset the database password in Supabase, update `DATABASE_URL` and redeploy. Changing `TAPT_SECRET` makes every operator's authenticator stop working. Run `python manage.py reset EMAIL` for each of them afterwards. Wallet connections stop too: connect Apple with a new certificate and Google with its key again. Saved cards then carry on.

If a wallet key may have leaked, revoke it with Apple or Google first, then connect a new one. For `CRON_SECRET`, change it in Vercel and redeploy.
