# Test map

`tests/test_app.py` exercises HTTP boundaries: password validation and generic login failure; anonymous CSRF bootstrap; protected CRUD; rejected missing sessions and CSRF; per-account `404` isolation; cursor isolation; nested case authorization; stale ETags; password-change session rotation and other-session revocation; logout revocation; SQLite persistence; backup integrity checking; and backup/restore round trips. Run `python -m unittest discover -s tests -v`.

Manual recovery evidence: create a record, restart the app, sign in, and reload it; run `scripts/backup.py backup`, `check`, and restore to a stopped test database. Presentation evidence should show the commands and their output. Remaining manual checks: controlled termination around a mutation, browser-level studio demonstration, and performance benchmark of the Argon2id work factor.

Observed controlled-recovery result on 2026-12-13: `.venv/bin/python scripts/fault_recovery_demo.py data/lambda_studio.sqlite3` printed `prior state preserved` followed by `ok`. Real HTTP integration was also observed under Python 3.12: registration, sign-in, protected program save, and `POST /rpc` interpretation of `1 + 2` returned `3`.

Observed browser integration result on 2026-12-13: the local studio displayed a persistent signed-in account and `Program saved.` after saving a LAMBDA program. Loopback HTTP uses the documented non-`__Host-` cookie name because browsers require `__Host-` cookies to be Secure over HTTPS.

Observed public deployment result on 2026-12-13: Cloudflare Quick Tunnel returned HTTPS HTTP 200 for `https://sustained-student-gig-state.trycloudflare.com`. The public URL is temporary and must be replaced in `README.md` if the tunnel is restarted.

## Final live-demo script

Start the service with `python run.py`. Register Alice, sign in, save a program, create a collection, add `1 + 1` expecting `2`, add `1 + true` expecting a type error, and run the collection. In a separate browser session, sign in as Bobby and request Alice's record ID; show the `404`. Change Alice's password, show that the old session is revoked, restart the service, sign in with the new password, and reload the saved program. Finally run backup, check, and restore commands against a test copy. Capture the terminal output and browser screens for the presentation.
