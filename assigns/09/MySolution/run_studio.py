"""One-command local launcher for the Assign07 interpreter and Assign09 studio."""
from __future__ import annotations

import importlib.util
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from app import create_app


def start_lambda_rpc() -> None:
    assignment_root = Path(__file__).resolve().parents[2]
    rpc_path = assignment_root / "07" / "MySolution" / "app.py"
    spec = importlib.util.spec_from_file_location("assign07_rpc", rpc_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load Assign07 RPC service")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ThreadingHTTPServer(("127.0.0.1", 8001), module.RpcHandler).serve_forever()


if __name__ == "__main__":
    threading.Thread(target=start_lambda_rpc, daemon=True).start()
    print("Studio: http://127.0.0.1:8000  |  LAMBDA3 RPC: http://127.0.0.1:8001/rpc")
    create_app().run(port=8000)
