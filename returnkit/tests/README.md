# Counter browser tests

Each test starts a private loopback server with a temporary database and test PINs. It uses an isolated Chromium session and leaves the normal demo data untouched. The tests use manual code entry and skip physical camera scanning and external Wallet services.

Set up the Python virtual environment in the project README first. From the project root on macOS or Linux, use Node.js 20 or newer and an external installation of Playwright. For example, with Google Chrome installed, run

```sh
tools_dir="$(mktemp -d)"
npm install --prefix "$tools_dir" playwright
NODE_PATH="$tools_dir/node_modules" CHROME_CHANNEL=chrome node --test tests/counter.cjs
```

For Playwright's own Chromium, run `"$tools_dir/node_modules/.bin/playwright" install chromium` and omit `CHROME_CHANNEL=chrome`. If you already have Playwright, set `NODE_PATH` to the directory containing its `playwright` package and skip installation.

The first test enrolls a member at each shop, delays a lookup while switching cards, and checks that immediate redemption requires a fresh receipt. It also checks recovery from a failed totals refresh and an expired staff session on a narrow screen.

One redemption reaches the server but its reply is deliberately dropped. The test retries the same receipt, checks for a duplicate warning, and verifies only one redemption was recorded. It also verifies that a temporary error preserves the saved card and a confirmed missing card clears it.

The second test saves two guest passes, adds a ninth visit, and looks up the card again. It cancels a redemption, then uses the same receipt to redeem one pass. It checks that one pass and one stamp remain on both the member’s card and the server.
