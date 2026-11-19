# Testing

`tests/test_queens.py` covers safety, every event kind, deterministic unique
8x8 solutions (92), bounded next limits, lazy open, close/unknown IDs,
expiration, exhausted-stream cleanup, repeated `next`, malformed envelopes,
unknown methods, invalid parameters, and notifications.
Manual browser checklist: Start opens a stream; Step displays one event;
Play/Pause incrementally requests events; Next solution stops at a solution;
Reset clears the board; an RPC failure is shown in the status/log.

## Observed results

On 2026-11-19 with Python 3.12, all 7 automated tests passed. A live
loopback HTTP check verified open, one-event next, close, and loading the
browser page. Manual browser verification confirmed Start reports that it
opened an unforced stream, Step renders a candidate event, and Reset clears
the board and reports its state.
