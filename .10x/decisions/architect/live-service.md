# Live service: architecture
See ADR-001 and ADR-002. Units: ledger, shops, auth, reports, sign, wallet, web, over db.
- Shop identity comes from the session (counter), account grants (manage) or the public slug (customer). Never from a request body.
- Composite keys `(shop_id, id)` stop cross-shop references in the database itself.
- Member cards are held in an HttpOnly cookie, because Safari clears script-written storage after days without a visit. The card link uses a URL fragment, so codes stay out of server logs.
- Failure modes: lost reply (same key returns first result), database down (503, no partial write), two tills at once (member row lock).
