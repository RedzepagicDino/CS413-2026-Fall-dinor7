# Password-authenticated LAMBDA-studio

## Run

Use Python 3.12+ (the included LAMBDA3 implementation requires it). Install dependencies with `python -m pip install -r requirements.txt`, start with `python run.py`, then visit `http://127.0.0.1:8000`. Run tests with `python -m unittest discover -s tests -v`.

The SQLite database defaults to `data/lambda_studio.sqlite3`; set `LAMBDA_DB` to override it. SQLite uses WAL, `synchronous=FULL`, foreign keys on every connection, immediate transactions, and a `schema_migrations` version table. Every successful mutation is committed before its response.

## Security model

Usernames are case-insensitive, trimmed, 3–32 ASCII characters, and stored with a distinct opaque user ID. Passwords are NFC-normalized and must contain 15–256 Unicode code points; a small documented common-password blocklist is enforced. Argon2id uses 19 MiB memory, 2 iterations, and one lane. Benchmark this setting on the presentation machine before claiming a measured time.

Sessions are opaque 256-bit values. Only their SHA-256 verifier is stored. Cookies are HttpOnly, SameSite=Lax, Path=/, and Secure except in loopback debug mode. Loopback uses `lambda_session`; set `LAMBDA_HTTPS=1` in an HTTPS deployment to use the `__Host-lambda_session` name. Idle timeout is 30 minutes; absolute timeout is 12 hours. Sessions persist across restart, but server validation still enforces expiry/revocation. CSRF bootstrap creates a short-lived anonymous context; unsafe requests require `X-CSRF-Token` and an allowed Origin. Password reset, email verification, MFA, identity proofing, and account recovery are out of scope.

## Backup and recovery

Create a backup outside `data/`: `python scripts/backup.py backup data/lambda_studio.sqlite3 /safe/location/lambda.bak`. Validate it with `python scripts/backup.py check /safe/location/lambda.bak`; it must print `ok`. To restore, first validate the backup, stop the service, then run `python scripts/backup.py restore /safe/location/lambda.bak data/lambda_studio.sqlite3`. Backups contain password verifiers and must be access-controlled; they contain no raw session IDs. Do not commit databases, backups, credentials, or `.env` files.

## Public-deployment bonus

The application is deployed from the developer laptop through a Cloudflare Quick Tunnel. The public HTTPS URL at the time of submission is `https://sustained-student-gig-state.trycloudflare.com`. Quick Tunnel URLs are temporary and change when the tunnel stops; the deployment remains available only while the laptop, application, and tunnel are running. The instructor's review guidance permits a Cloudflare Tunnel deployment and asks students to state the deployment steps clearly; if it is unavailable, the instructor will contact the student before evaluation.

To restart the deployment on a machine with Python 3.12 and `cloudflared` installed:

```sh
cd assigns/10/MySolution
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
LAMBDA_HTTPS=1 .venv/bin/python run.py
# In a second terminal:
cloudflared tunnel --url http://127.0.0.1:8000
```

Record the newly printed `https://*.trycloudflare.com` URL and provide it to the instructor if the old URL changed. The public route uses HTTPS; `LAMBDA_HTTPS=1` enables the `Secure`/`__Host-` session-cookie configuration. Local database data remains in `data/lambda_studio.sqlite3`; use the documented backup procedure before any maintenance or restart risk.
