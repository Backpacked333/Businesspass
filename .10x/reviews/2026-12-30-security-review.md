# Security review: live service

Date: 2026-12-30. An independent reviewer read and attacked the running app. It reported 17 findings. All are fixed, with tests in `returnkit/tests/test_review.py` and the browser tests.

| Finding | Fix |
| --- | --- |
| Using a reward with a refused receipt could become a stamp | The chosen action is kept |
| Wrong passwords from strangers could lock a person out | Known browsers have their own limit |
| IPv6 users could dodge limits | A /64 network counts as one |
| An owner couldn't be removed from a single shop | Added to `/admin` |
| Members without an email couldn't be erased | They can be found by card code |
| A stuck request could hold a card or connection | Lock, statement and idle time limits |
| A sign-in under way could survive a password reset | The reset wins |
| Unusual characters caused error pages | Refused with a message |
| Simultaneous invites caused an error page | One wins, the other is told |
| Unused pairing links outlived their maker's access | Cancelled with it |
| Made-up shop addresses filled the limits table | Not counted |
| Counters could show old shop settings | Sent with each result |
| The marketing list used the wrong dates and separator | Shop's time zone, no semicolons |
| Signs dropped characters the font lacks | Refused, naming them |
| Opening someone's card link replaced your card silently | It always asks |
| Uploaded logos kept hidden color-profile data | Removed |
| Repeated joins, expiring devices and endless PIN guesses | Join key, renewed cookie, 30 wrong PINs a day |

## Dependencies
- PyJWT updated to 2.15.1 for a published flaw. npm: none known.
- pillow 13.0.0 has CVE-2026-137940 with no fix released. It affects only ImageMath, which the app never uses. Update when a fix is out.

## After the redesign
The page security policy gained `font-src 'self'` for the self-hosted typeface. Nothing loads from another site.
