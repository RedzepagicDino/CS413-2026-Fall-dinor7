# Design

A partial board is a tuple containing one column number for each completed
row. The invariant is that all entries are in range and no two existing
queens share a column or diagonal. Search tries columns left-to-right in the
next row. Its success continuation receives a board and its resume/failure
continuation; failure resumes the next candidate or enclosing branch.

`queens.lam` implements the search itself in LAMBDA3. Its `safe` function is
CPS: it invokes either the safe or conflict continuation. `search` receives
a success continuation `(Board, Resume) -> Stream` and an exhausted
continuation `unit -> Stream`; `try_column` is its local failure/resume
continuation. `emit` builds a `lazy_make` cell whose tail closure resumes the
next branch only when the client asks for it. The server evaluates this fixed,
reviewed expression and stores its unforced lazy value. Each `queens.next`
forces at most `limit` cells and keeps the returned tail for later.

Events are JSON objects: `try`, `place`, `reject`, and `backtrack` contain
`row`, `column`, and `board`; `solution` has a complete `board`; `done` has
no additional data. IDs are UUIDs, survive only in memory, expire after 300
seconds, and unknown/closed/expired IDs use application error `-32020`.

```text
Browser -> POST /rpc -> dispatcher -> stream table -> CPS/lazy solver
   ^                         |              |                 |
   +----- incremental JSON --+--------------+-- LAMBDA3 artifact
```

Examples: `queens.open {size:8}` returns `{stream_id,size}`; `queens.next`
returns `{events,done}`; and `queens.close` returns `{closed:true}`.
