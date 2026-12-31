# Card requests

- Migration `006_leads.sql` adds `leads`, with row level security on like every other table. It only adds, so the version already running keeps working. Run it before releasing.
- Removing a request deletes the row, since it holds contact details.
