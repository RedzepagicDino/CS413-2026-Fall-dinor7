# API contract

Base path: `/api/v1`. JSON errors are `{"error":{"code":"…","message":"…"}}`. API calls never redirect to HTML.

## Authentication and browser security

`GET /auth/csrf` is public. It sets a short-lived anonymous CSRF-context cookie and returns `{"csrf_token":"…","expires_in":600}`. Send that token in `X-CSRF-Token` for registration and login. Successful login returns a fresh session-bound CSRF token and an HttpOnly `__Host-lambda_session` cookie; JavaScript cannot read the session identifier. Unsafe authenticated requests require that header. The server also rejects an Origin that differs from the configured same origin.

| Route | Access | Result |
|---|---|---|
| `GET /health` | public | status and version |
| `GET /auth/csrf` | public | CSRF bootstrap token |
| `POST /auth/register` | pre-auth + CSRF | generic acknowledgement |
| `POST /auth/login` | pre-auth + CSRF | cookie, public user, new CSRF token |
| `POST /auth/logout` | authenticated + CSRF | revokes current session |
| `GET /auth/me` | authenticated | public `{id, username}` |
| `PUT /auth/password` | authenticated + CSRF | verifies current password, rotates session |

Registration accepts `{username,password}`. Username is trimmed and compared case-insensitively; password is NFC-normalized. Login errors are generic. Passwords, verifiers, session IDs, and CSRF tokens are never logged or returned except for the intended short-lived CSRF token response.

## Library routes

All routes below require an authenticated session. `POST`, `PUT`, and `DELETE` additionally require `X-CSRF-Token`. The owner is taken only from the validated session. An item belonging to another account is indistinguishable from an unknown item: `404`.

| Route | Behavior |
|---|---|
| `POST, GET /programs` | create/list programs |
| `GET, PUT, DELETE /programs/{id}` | get/update/delete a program |
| `POST, GET /collections` | create/list collections |
| `GET, PUT, DELETE /collections/{id}` | get/update/delete a collection |
| `POST /collections/{id}/cases` | append a case |
| `PUT, DELETE /collections/{id}/cases/{case_id}` | update/delete a case |

Program body: `{name, source, description?}`. Collection body: `{name, description?}`. Case body: `{name, source, description?, expected}`, where `expected` is `{kind:"value",value:string}` or `{kind:"error",category:"syntax"|"type"}`. Names are unique per authenticated owner (and per collection for cases). Source is at most 100,000 characters; descriptions are at most 2,000; pages are 1–100; each account may keep 500 programs and 500 collections; each collection may hold 200 cases.

Mutations return ETags such as `"3"`; updates/deletes require the matching `If-Match`. Missing `If-Match` is `428`; stale revisions are `409`; invalid input is `400`; JSON media type errors are `415`. List cursor snapshots expire in five minutes and are bound to the account.

## RPC boundary

`POST /rpc` is the public, separate Assign07 JSON-RPC 2.0 LAMBDA3 service. It accepts `service.health`, `lambda.typecheck`, `lambda.interpret`, and `lambda.compile`; source limit is 100,000 UTF-8 bytes and interpretation has a two-second deadline. It has no access to account or library tables. See `rpc_service.py` for envelopes and error codes.

## Examples

Registration/login passwords are placeholders: `POST /auth/register` body `{"username":"alice","password":"<password>"}`; `POST /auth/login` uses the same fields and `X-CSRF-Token: <anonymous-token>`. An authenticated mutation uses the browser's HttpOnly cookie automatically plus `X-CSRF-Token: <session-token>` and `If-Match: "1"`. Missing sessions return `401 authentication_required`; invalid CSRF returns `403 csrf_failed`; looking up another user's ID returns `404 record_not_found`; a stale ETag returns `409 revision_conflict` with `current_revision`.
