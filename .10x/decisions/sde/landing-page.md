# Home page and icons

- `GET /` is now the home page (`pages/landing.html`, `static/landing.css`, `static/landing.js`). It shows real cards drawn by `cardView()`, so it can't drift from the product.
- A visitor designs a card and leaves an email or phone number. `service/leads.py` stores it, and operators see it under Requests, where "Set up shop" fills in the new shop form.
- All 29 stamp shapes and the interface icons were redrawn by `tools/draw.py`. The names are unchanged, so no shop needs updating.
- The wallet pictures, the card and the sign lost the foil and the large shape in the corner. A soft light from above and finer drawing came after, when the flat version looked too plain. `art.tag()` went up, so saved wallet cards pick up the new pictures.
- Numbers in the chart come from a made-up shop and say so.
- Nobody is told by email when a request arrives. Operators have to look.
