# Design standards

- **One idea:** each shop's card is a ticket in its own color, engraved with a woven pattern made from its web address. Everything around it stays plain white.
- `engraving()` in `static/ui.js` and `_engraving()` in `service/sign.py` must keep the same formula, so the card and the sign match.
- Typeface: Mona Sans (SIL Open Font License), hosted in `static/fonts`. The sign uses fixed cuts of it, named "Returnkit Sign" because the license reserves the original name. DejaVu covers Greek and Cyrillic.
- `paint()` decides readable text for any shop color. `PAGE` and `INK` there must match `styles.css`.
- No outside fonts, scripts or images. Motion stops under the reduced-motion setting.
