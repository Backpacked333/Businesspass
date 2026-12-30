# Design standards

- **One idea:** each shop's card is a ticket in its own color, engraved with a woven pattern made from its web address. Everything around it stays plain white.
- `engraving()` in `static/ui.js` and `_engraving()` in `service/sign.py` must keep the same formula, so the card and the sign match.
- Typeface: Mona Sans (SIL Open Font License), hosted in `static/fonts`. The sign uses fixed cuts of it, named "Returnkit Sign" because the license reserves the original name. DejaVu covers Greek and Cyrillic.
- `paint()` decides readable text for any shop color. `PAGE` and `INK` there must match `styles.css`.
- No outside fonts, scripts or images. Motion stops under the reduced-motion setting.
- Counter: a finished stamp, points or reward fills the screen with the shop's color (`body.won`). Every other screen stays plain, so color always means "done".
- Touch counters get an on-screen number pad for PINs and sale totals. A device with a mouse uses its own keyboard.
- `signView()` in `static/ui.js` is a preview only. `service/sign.py` draws the real sign, so change both together.
- Growth against the 30 days before shows only once a shop is 60 days old.
