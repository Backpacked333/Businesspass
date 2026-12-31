# Design standards

- **One idea:** each shop's card is one color, lit softly from above, with a coin for every visit and the shop's shape cut through the coin. An empty place is a plain, quiet circle, and the last one is always the gift. The light is one gentle gradient, a hairline along the top edge and a soft shadow. Nothing glossier: no foil, rims, textures or tilts. Everything around the card stays calm. The owners asked for this direction ("think apple") after turning down a poster look, a two-tone icon set and glossy coins, then found fully flat coins not premium enough.
- `static/marks.js` is the only source for the shapes. `mark()` in `ui.js`, `art.py` and `sign.py` all draw from it, so the web card, wallet card and sign match. Keep it valid JSON after `export default`, with only absolute M, L, C and Z in the paths. The gift is reserved for the reward.
- Shapes and interface icons are our own, drawn by `tapt/tools/draw.py` (needs shapely, which the app itself doesn't). Shapes are solid, with fine, even gaps and only the details that make a thing recognizable. Interface icons are lines of one weight. Don't mix in icons from other sets.
- `static/card.css` holds the card and is shared by the home page and the app. The home page's own styles are in `static/landing.css`: white and light gray, near-black buttons, and color only from the sample cards. It must not look like the Vantage Solutions site.
- Change what wallet pictures look like, and the number in `art.tag()` must go up, or phones keep the old ones.
- Typeface: Mona Sans (SIL Open Font License), hosted in `static/fonts`. The sign uses fixed cuts of it, named "Tapt Sign" because the license reserves the original name. DejaVu covers Greek and Cyrillic.
- `paint()` decides readable text for any shop color, allowing for the card's shading, `--high` to `--low`. The color test in `pages.test.cjs` checks both ends. The coin shading in `paint()` and in `_coin()` in `art.py` must match. `PAGE` and `INK` there must match `--field` and `--ink` in `styles.css`.
- Owner and operator pages (`.desk`): a side rail on wide screens, a bottom bar on phones, white panels on a warm canvas. Buttons stay black. A shop's color appears only in its card and its charts (`--deep`).
- No outside fonts, scripts or images. Motion stops under the reduced-motion setting.
- Counter: the camera screens go dark (`body.dim`), and a finished stamp, points or reward fills the screen with the shop's color (`body.won`), so color always means "done".
- Touch counters get an on-screen number pad for PINs and sale totals. A device with a mouse uses its own keyboard.
- `signView()` in `static/ui.js` is a preview only. `service/sign.py` draws the real sign, so change both together.
- Growth against the 30 days before shows only once a shop is 60 days old. Busiest times wait for 20 visits.
