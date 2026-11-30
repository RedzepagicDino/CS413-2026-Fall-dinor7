# Testing

`test_api.py` exercises health, content types, validation, program CRUD,
ETags/stale revisions, stable cursor snapshots, collections, ordered cases,
unknown records, duplicate names, failed-operation atomicity, and two
concurrent updates with one same-revision winner. Run the
command in README. The browser client manually demonstrates creating and
reloading programs/collections and visibly warns that storage is in-memory.

```text
Studio UI -> Storage adapter/fetch -> Flask REST routes -> Store (locked memory)
                                                |
                                     saved test snapshots -> LAMBDA3 service
```

## Observed results

On 2026-11-30 with Python 3.12 and Flask 3.1.3, all 8 automated HTTP test
client tests passed. The API includes locked mutations, so the concurrent
same-revision test observed one 200 update and one 409 conflict.
