# Premium redesign

Built 2026-12-31. The structure is unchanged, so there is no new ADR.

- **Stamp shapes.** 28 shapes a shop can pick, stored in `shops.mark`. `service/marks.py` reads `static/marks.js` for wallet pictures and signs.
- **Card settings.** Ready-made color pairs, a shape picker, and a live preview with Save beside it.
- **Owner pages.** An overview that says in words what changed, customer groups, busiest times by day and hour, and a member list with search, filters and each person's history.
- **Operator pages.** Shops, Wallets and People are separate tabs.
- **Privacy.** The list and a member's page never show an email or the full card code, because the code works like the card. An email search only matches the full address.
- Customer groups: regular is 3 visits or more, slipping away is 30 days without a visit (or since joining, for someone who never came), and just starting is everyone else. The three always add up to all members.
- `all_shops` now reads two weeks of visits once per shop instead of once per day.
