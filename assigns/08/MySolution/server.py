"""Local JSON-RPC service for incremental N-Queens search events."""
from __future__ import annotations

import json, logging, sys, time, uuid
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator

LAMBDA_DIR = Path(__file__).resolve().parents[1] / "LAMBDA3"
sys.path.insert(0, str(LAMBDA_DIR))
from lambda3 import (D0Vint, D0Vlazy, D0Vlist, D0Vstcn, D0Vtupl,
                     d0exp_evaluate, d0exp_parse_and_typecheck, _d0val_apply)  # noqa: E402
from basics0 import fnlist_cons, fnlist_nil  # noqa: E402

STREAM_TTL_SECONDS = 300
LOG = logging.getLogger("queens_rpc")

class RpcFailure(Exception):
    def __init__(self, code: int, message: str, data: dict[str, Any] | None = None):
        self.code, self.message, self.data = code, message, data

def safe(board: tuple[int, ...], column: int) -> bool:
    """Rows are tuple indexes; values are queen columns."""
    row = len(board)
    return all(column != prior and abs(column - prior) != row - old_row
               for old_row, prior in enumerate(board))

def _source_for(size: int) -> str:
    """Specialize the reviewed LAMBDA3 source; the API never accepts source."""
    return (Path(__file__).parent / "queens.lam").read_text().replace("8", str(size))

def _force(value: D0Vlazy) -> D0Vstcn:
    if not value.evaluated:
        value.value = _d0val_apply(value.arg1, D0Vtupl(()))
        value.evaluated = True
    assert isinstance(value.value, D0Vstcn)
    return value.value

def _list(value: D0Vlist) -> list[int]:
    result: list[int] = []
    items = value.arg1
    while isinstance(items, fnlist_cons):
        assert isinstance(items.arg1, D0Vint)
        result.append(items.arg1.arg1)
        items = items.arg2
    assert isinstance(items, fnlist_nil)
    return list(reversed(result))

def _event(value: D0Vtupl) -> dict[str, Any]:
    kind, column, row, board = value.arg1
    assert all(isinstance(x, D0Vint) for x in (kind, column, row))
    assert isinstance(board, D0Vlist)
    names = ("try", "place", "reject", "backtrack", "solution", "done")
    name = names[kind.arg1]
    if name == "done": return {"event": "done"}
    if name == "solution": return {"event": name, "board": _list(board)}
    return {"event": name, "column": column.arg1, "row": row.arg1, "board": _list(board)}

def cps_events(size: int) -> Iterator[dict[str, Any]]:
    """Depth-first event stream. Generator suspension is the lazy stream tail.

    `resume` is the implicit continuation after a recursive `yield from`:
    returning from a child emits backtrack and continues the next candidate.
    """
    expression, _ = d0exp_parse_and_typecheck(_source_for(size))
    stream = d0exp_evaluate(expression)  # Constructed, but not forced yet.
    assert isinstance(stream, D0Vlazy)
    while True:
        cell = _force(stream)
        if not cell.is_cons: return
        assert isinstance(cell.head, D0Vtupl) and isinstance(cell.tail, D0Vlazy)
        yield _event(cell.head)
        stream = cell.tail

@dataclass
class Stream:
    iterator: Iterator[dict[str, Any]] | None
    size: int
    touched: float
    done: bool = False

class QueensService:
    def __init__(self) -> None:
        self.streams: dict[str, Stream] = {}
        self.closed: set[str] = set()

    def cleanup(self) -> None:
        now = time.monotonic()
        for ident, stream in list(self.streams.items()):
            if now - stream.touched > STREAM_TTL_SECONDS:
                del self.streams[ident]
                self.closed.add(ident)

    def open(self, params: dict[str, Any]) -> dict[str, Any]:
        size = params.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or not 4 <= size <= 10:
            raise RpcFailure(-32602, "size must be an integer from 4 through 10")
        self.cleanup()
        ident = str(uuid.uuid4())
        self.streams[ident] = Stream(cps_events(size), size, time.monotonic())
        return {"stream_id": ident, "size": size}

    def _stream(self, ident: Any) -> Stream:
        self.cleanup()
        if not isinstance(ident, str) or ident not in self.streams:
            raise RpcFailure(-32020, "Unknown, closed, or expired stream")
        stream = self.streams[ident]
        stream.touched = time.monotonic()
        return stream

    def next(self, params: dict[str, Any]) -> dict[str, Any]:
        stream = self._stream(params.get("stream_id"))
        limit = params.get("limit")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 32:
            raise RpcFailure(-32602, "limit must be an integer from 1 through 32")
        if stream.done:
            return {"events": [], "done": True}
        events: list[dict[str, Any]] = []
        for _ in range(limit):
            try:
                assert stream.iterator is not None
                event = next(stream.iterator)
            except StopIteration:
                stream.done = True
                stream.iterator = None  # Release all LAMBDA closures after exhaustion.
                break
            events.append(event)
            if event["event"] == "done":
                stream.done = True
                stream.iterator = None
                break
        return {"events": events, "done": stream.done}

    def close(self, params: dict[str, Any]) -> dict[str, bool]:
        ident = params.get("stream_id")
        self._stream(ident)
        del self.streams[ident]
        self.closed.add(ident)
        return {"closed": True}

SERVICE = QueensService()

def reply(ident: Any, result: Any = None, failure: RpcFailure | None = None) -> dict[str, Any]:
    if failure is None:
        return {"jsonrpc": "2.0", "id": ident, "result": result}
    error: dict[str, Any] = {"code": failure.code, "message": failure.message}
    if failure.data is not None: error["data"] = failure.data
    return {"jsonrpc": "2.0", "id": ident, "error": error}

def dispatch(request: Any) -> dict[str, Any] | None:
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return reply(None, failure=RpcFailure(-32600, "Invalid Request"))
    has_id, ident = "id" in request, request.get("id")
    if has_id and not (ident is None or (isinstance(ident, (str, int, float)) and not isinstance(ident, bool))):
        return reply(None, failure=RpcFailure(-32600, "Invalid Request"))
    notification = not has_id
    params = request.get("params")
    if not isinstance(params, dict):
        out = reply(ident, failure=RpcFailure(-32602, "params must be an object"))
        return None if notification else out
    actions = {"queens.open": SERVICE.open, "queens.next": SERVICE.next, "queens.close": SERVICE.close,
               "service.health": lambda p: {"status": "ok", "version": "1.0"} if not p else (_ for _ in ()).throw(RpcFailure(-32602, "health takes no parameters"))}
    action = actions.get(request["method"])
    if action is None:
        return None if notification else reply(ident, failure=RpcFailure(-32601, "Method not found"))
    try: out = reply(ident, action(params))
    except RpcFailure as failure: out = reply(ident, failure=failure)
    except Exception:
        LOG.exception("Unexpected RPC failure")
        out = reply(ident, failure=RpcFailure(-32603, "Internal error"))
    return None if notification else out

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None: LOG.info(fmt, *args)
    def send_json(self, status: int, body: Any | None) -> None:
        raw = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        if body is not None: self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers()
        if raw: self.wfile.write(raw)
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            raw = (Path(__file__).parent / "static" / "index.html").read_bytes()
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        elif self.path == "/app.js":
            raw = (Path(__file__).parent / "static" / "app.js").read_bytes()
            self.send_response(200); self.send_header("Content-Type", "text/javascript"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        else: self.send_json(404, {"error": "Not found"})
    def do_POST(self) -> None:
        if self.path != "/rpc": return self.send_json(404, {"error": "Not found"})
        if self.headers.get("Content-Type", "").split(";", 1)[0].lower() != "application/json": return self.send_json(415, {"error": "Content-Type must be application/json"})
        try: payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode())
        except Exception: return self.send_json(200, reply(None, failure=RpcFailure(-32700, "Parse error")))
        out = dispatch(payload)
        self.send_json(204 if out is None else 200, out)

def main() -> None:
    # Verify the included LAMBDA3 lazy-stream artifact at startup.
    d0exp_parse_and_typecheck((Path(__file__).parent / "queens.lam").read_text())
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
if __name__ == "__main__": main()
