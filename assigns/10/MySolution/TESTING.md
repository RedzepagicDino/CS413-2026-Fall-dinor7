# Test map

`tests/test_app.py` exercises HTTP boundaries: password validation and generic login failure; anonymous CSRF bootstrap; protected CRUD; rejected missing sessions and CSRF; per-account `404` isolation; cursor isolation; nested case authorization; stale ETags; password-change session rotation and other-session revocation; logout revocation; SQLite persistence; backup integrity checking; and backup/restore round trips. Run `python -m unittest discover -s tests -v`.

Manual recovery evidence: create a record, restart the app, sign in, and reload it; run `scripts/backup.py backup`, `check`, and restore to a stopped test database. Presentation evidence should show the commands and their output. Remaining manual checks: controlled termination around a mutation, browser-level studio demonstration, and performance benchmark of the Argon2id work factor.
