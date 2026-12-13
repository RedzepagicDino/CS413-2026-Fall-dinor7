# Project explanation and walkthrough guide

## Architecture

```text
Browser studio → auth adapter → Flask routes → SQLiteStore → SQLite durable database
       │              │              │               └─ accounts, sessions, programs, collections, cases
       │              │              └─ validated account ID; CSRF and Origin checks
       │              └─ HttpOnly opaque session cookie + X-CSRF-Token
       └────────────────────────────→ POST /rpc → LAMBDA3 parser → type checker → evaluator/compiler
```

The browser talks to one Flask application origin. The authentication adapter obtains a CSRF token, then login creates an HttpOnly cookie. The REST route layer validates that cookie and derives the account ID. The SQLite store receives that ID as an argument and applies it to every query; no request body has an owner field. SQLite owns transactions, revisions, foreign keys, and durability. `/rpc` is deliberately separate: it accepts LAMBDA3 JSON-RPC requests but never receives database ownership or stored-library access.

## Demonstration flow

1. Register `alice` with a policy-compliant password, obtain a fresh CSRF token, and sign in.
2. Create and save a program. Point out the ETag and revision returned by the server.
3. Create a collection with one expected value and one expected type or syntax error. Run it through `/rpc`.
4. Sign in as `bobby` in another browser/client and request Alice's program ID. Explain the intentional `404` result.
5. Change Alice's password. Explain that the database updates the Argon2id verifier, revokes the account's prior sessions, and creates a new current session.
6. Restart the application, sign in again, and reload Alice's program. Run backup, integrity check, and restore commands against a test database.

## Security decisions

Passwords are NFC-normalized then hashed with Argon2id (19 MiB, two iterations, one lane); plaintext and reversible passwords are never stored. Sessions are random opaque values, while SQLite stores only their SHA-256 verifier. Cookies are HttpOnly and SameSite=Lax; unsafe requests require an Origin check and a server-validated CSRF token. Login and registration use account and client-network throttle keys with a capped delay. A resource lookup that lacks ownership returns `404` to avoid revealing its existence.

## LAMBDA3 walkthrough

Use `1 + 2` as a short live trace: the JSON-RPC service validates the envelope and source size, parses source into the LAMBDA3 expression representation, type-checks it as `sint`, evaluates it in a deadline-limited child process, formats the resulting value as `3`, and returns a JSON-RPC result. For an error example, use `1 + true` and show the type-check error. The database stores either source snapshot without executing it; only `/rpc` can run source.

## Evidence and limitations

`python -m unittest discover -s tests -v` currently demonstrates authentication requirement, CSRF rejection, generic credential errors, account isolation, and persistence after a fresh app instance. The backup script uses SQLite's backup API rather than copying a live database file. The submitted design is local/single-process only. It does not provide email verification, password reset, account recovery, MFA, production operations, public deployment, or full production-grade abuse protection. Before presenting, run and record the restart, backup/check/restore, cross-account, stale-ETag, and LAMBDA3 live demonstrations.

Account deletion is not implemented. The retention policy is therefore that records remain until an instructor-authorized maintenance action deletes the account and its dependent sessions/programs/collections/cases atomically; this project does not promise user-initiated deletion.
