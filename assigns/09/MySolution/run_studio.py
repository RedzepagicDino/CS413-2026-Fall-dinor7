"""One-command local launcher for the Assign07 interpreter and Assign09 studio."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from app import create_app


def start_lambda_rpc() -> None:
    assignment_root = Path(__file__).resolve().parents[2]
    rpc_path = assignment_root / "07" / "MySolution" / "app.py"
    environment = {**os.environ, "LAMBDA_RPC_PORT": "8001"}
    subprocess.Popen([sys.executable, str(rpc_path)], env=environment)


if __name__ == "__main__":
    threading.Thread(target=start_lambda_rpc, daemon=True).start()
    port = int(os.environ.get("STUDIO_PORT", "8000"))
    print(f"Studio: http://127.0.0.1:{port}  |  LAMBDA3 RPC: http://127.0.0.1:8001/rpc")
    create_app().run(port=port)
