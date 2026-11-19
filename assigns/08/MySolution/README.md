# Animated N-Queens CPS/lazy-stream solver

Requires Python 3.12+. Start locally with `python3.12 server.py`, then open
http://127.0.0.1:8000. The controls fetch one event at a time; generated
events are never downloaded as a complete trace. Run tests with
`python3.12 -m unittest discover -s tests -v`.

The fixed API is `POST /rpc`: `queens.open` takes `{ "size": 8 }`,
`queens.next` takes `{ "stream_id": "...", "limit": 1 }`, and
`queens.close` releases a stream. Stream IDs expire after five inactive
minutes. The service accepts no LAMBDA source from browser clients.
