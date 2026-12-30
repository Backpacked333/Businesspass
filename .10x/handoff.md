# Handoff
To QA: run both suites (returnkit/README.md). Check real iPhone and Android cameras by hand; automation uses a fake camera feed.
To Security: start at service/web.py `guard`, then auth.py `require_shop` and `staff_for`. Claims to test: a shop can never read or change another shop's data, and tokens never reach a server log.
To DevOps: app.py exposes `app`. Settings are in service/config.py. Migrations run through manage.py, never at startup.
