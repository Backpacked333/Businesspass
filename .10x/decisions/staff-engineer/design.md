# Design standards

- **One idea:** each shop's card is a real-looking ticket in its own color, punched with its own shape. An earned stamp is a foil coin, an empty one is a dent, and the last one is always the gift. Everything around the card stays calm, so the card is the one rich thing on the page.
- `static/marks.js` is the only source for the shapes. `mark()` in `ui.js`, `art.py` and `sign.py` all draw from it, so the web card, wallet card and sign match. Keep it valid JSON after `export default`, with only absolute M, L, C and Z in the paths. The gift is reserved for the reward.
- Shapes and interface icons are Phosphor Icons (MIT, `static/marks.LICENSE.txt`).
- Change what wallet pictures look like, and the number in `art.tag()` must go up, or phones keep the old ones.
- Typeface: Mona Sans (SIL Open Font License), hosted in `static/fonts`. The sign uses fixed cuts of it, named "Tapt Sign" because the license reserves the original name. DejaVu covers Greek and Cyrillic.
- `paint()` decides readable text for any shop color, allowing for the darkest the card's shading and pressed shape can get (28%). The color test in `pages.test.cjs` uses the same figure. `PAGE` and `INK` there must match `--field` and `--ink` in `styles.css`.
- Owner and operator pages (`.desk`): a side rail on wide screens, a bottom bar on phones, white panels on a warm canvas. Buttons stay black. A shop's color appears only in its card and its charts (`--deep`).
- No outside fonts, scripts or images. Motion stops under the reduced-motion setting.
- Counter: the camera screens go dark (`body.dim`), and a finished stamp, points or reward fills the screen with the shop's color (`body.won`), so color always means "done".
- Touch counters get an on-screen number pad for PINs and sale totals. A device with a mouse uses its own keyboard.
- `signView()` in `static/ui.js` is a preview only. `service/sign.py` draws the real sign, so change both together.
- Growth against the 30 days before shows only once a shop is 60 days old. Busiest times wait for 20 visits.
