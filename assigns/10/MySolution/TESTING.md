# Test map

`tests/test_app.py` exercises HTTP boundaries: password validation and generic login failure; anonymous CSRF bootstrap; protected CRUD; rejected missing sessions and CSRF; per-account `404` isolation; and SQLite persistence after a fresh application instance. Run `python -m unittest discover -s tests -v`.

Manual recovery evidence: create a record, restart the app, sign in, and reload it; run `scripts/backup.py backup`, `check`, and restore to a stopped test database. Presentation evidence should show the commands and their output. Remaining manual checks: controlled termination around a mutation and performance benchmark of the Argon2id work factor.
