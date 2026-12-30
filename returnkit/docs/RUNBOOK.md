# Runbook

## First launch

1. **Domain.** Buy and settle on it first. Signs carry the address, so changing it means reprinting every sign.
2. **Repository.** Make it private.
3. **Database.** Create a Supabase project in US East (North Virginia), next to the app. Use the Pro plan: free projects pause when idle and have no daily backups. In the project's API settings, turn off the Data API. The app doesn't use it.
4. **App.** In Vercel, import the repository and set the root directory to `returnkit`. For Production, set:
   - `DATABASE_URL`: from Supabase's Connect panel, the shared pooler in transaction mode (port 6543)
   - `RETURNKIT_SECRET`: 32 or more random characters. Save a copy in your password manager.
   - `RETURNKIT_URL`: the public address, starting with `https://`
5. **Preview deployments.** Give them their own database or leave their `DATABASE_URL` empty. Never point them at the live one.
6. **Tables and first operator.** On your computer, set the same three values in the terminal, then run:

   ```sh
   python manage.py migrate
   python manage.py create-operator you@example.com
   ```

7. **Check.** `/healthz` should say `{"ok": true}`. Add a test shop, then join, stamp, undo and redeem with a real iPhone and a real Android phone. Print the sign and scan it from the paper. Pause the test shop when done.

## Add a shop

1. In `/admin`, choose Add a shop, then a punch card or points. The web address can't change later, and the card type locks when the first customer joins.
2. Upload the logo and links under Shop. Add staff and a device under Counter.
3. Print the sign from the same page.
4. Choose Invite owner and send them the link privately. It works once, within 72 hours. If the email already has an account, you're asked to confirm before it gets this shop too.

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
| Staff leave | | Turn off their PIN under Counter |
| An owner leaves or sells a shop | | In `/admin`, Remove from that shop, or Turn access off for all of them |
| The sign won't download | A character the sign can't print yet, such as Hebrew, Arabic or emoji | Take it out of the shop name or reward |
| An operator loses their authenticator | | Another operator makes a New sign-in link, or run `python manage.py reset EMAIL` |
| A customer asks to be forgotten | | Members, find their email or card code, Erase details |

**Restore data.** Supabase Pro keeps daily backups for 7 days. Restoring replaces the whole database, so pause every shop first and expect to lose stamps made since the backup. Practise once before you have paying shops.

**If a secret leaks.** Reset the database password in Supabase, update `DATABASE_URL` and redeploy. Changing `RETURNKIT_SECRET` makes every operator's authenticator stop working. Run `python manage.py reset EMAIL` for each of them afterwards.
