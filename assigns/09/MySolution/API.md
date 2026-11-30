# API contract

Base path: `/api/v1`; JSON requests use `application/json`. All errors have
`{"error":{"code":"...","message":"..."}}`. `GET /health` returns
`{"status":"ok","version":"1.0"}`. Programs and collections use the
CRUD routes in Assign09; collection cases use `/collections/{id}/cases`.

Create program: `POST /programs` with `{"name":"fact","source":"...","description":""}` returns 201 and a `program` record. GET/PUT/DELETE use `/programs/{id}`; PUT and DELETE require `If-Match: "revision"`. Collections work identically; case mutations use the parent collection ETag. A stale tag returns `409 revision_conflict` with `current_revision`; missing tag returns 428.

`GET /programs?limit=50&cursor=...` and collections return `items` plus an opaque `next_cursor`. The first page captures a process-memory snapshot, so later pages are stable despite mutations. Names are trimmed and unique in their scope. Expected cases are exactly `{"kind":"value","value":"..."}` or `{"kind":"error","category":"syntax"|"type"}`.

Status codes: 400 malformed/invalid fields, 404 missing record/route, 405 invalid method, 409 duplicate/capacity/conflict, 413 oversized body, 415 non-JSON, and 500 internal error. Records have opaque UUID IDs, UTC timestamps, and positive revisions; data is erased on restart.

The route-level OpenAPI description is in `openapi.json`.
