# Returnkit pilot: data [DISCOVERED]
- `members(store, member, stamps, rewards, visits, joined)` and `events(store, member, action, receipt, created)`.
- Receipt is unique per store. BEGIN IMMEDIATE makes each balance change and its event atomic.
- No migrations, shop table, staff identity on events, void/correction event or backups.
