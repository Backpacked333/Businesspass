# Returnkit pilot: architecture [DISCOVERED]
- One process: `app.py` serves the page and JSON API, `wallet.py` signs passes, `measure.py` is standalone.
- Shops are hard-coded in five places: STORES (app.py), _COLORS (wallet.py), app.js, index.html, styles.css.
- Staff sessions, login throttling live in process memory, so restarts sign staff out and only one instance works.
- Middleware rejects every non-loopback client, so phones cannot connect.
