# Premium redesign

- Migration `005_marks.sql` adds `shops.mark`, with "star" as the default. It only adds, so the version already running keeps working. Run it before releasing.
- The database checks only the format. `service/shops.py` checks the name against `static/marks.js`, so a new shape needs no migration.
- Groups and the member list find each member's last visit through the existing `events_member` index. No new index.
- Measured at 5,000 members and 100,000 visits in one shop: totals 56 ms, busiest times 33 ms, member list 20 ms, groups 17 ms.
