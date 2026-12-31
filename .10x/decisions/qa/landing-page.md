# Home page and icons

- `tests/test_leads.py` covers sending, limits and removing. `tests/browser/landing.test.cjs` plays with a card, designs one, sends it and sets up the shop as an operator, with accessibility checks on phone and desktop.
- No sideways scrolling at 320, 390, 820, 1280 and 1440 pixels.
- `wallet.Updating.test_replaced_card` failed once when the server and browser tests ran together. It passed 5 more runs alone, 36 under load and every full run since. The cause is unknown.
