# Staff engineer: wallet
- Rules stay out of routes. The new routes go in `wallet_web.py`, so `web.py` doesn't grow.
- Reuse `Refused`, `auth.seal`, `auth.throttle`, `auth.audit` and `sign.text_on`.
- The status wording ("2 stamps to go") lives in one function used by Apple, Google and the artwork text.
- Apple's device calls have no Origin header, so `/wallet/` paths skip that check. They use tokens and never cookies.
- New dependency: `httpx` with HTTP/2, which Apple's push service requires.
- Official badges aren't in the repository. Apple licenses them to members only. The page uses a plain button until the files are added.
- The product name comes from `config.product()`. Pages use a placeholder.
