"""Tiny stand-in for sapstartsrv that answers SOAP calls from fixture files.

Used by the integration tests, the Pester tests and for demos without a
running SAP system:

    python tests/mock_sapstartsrv.py --port 50013 --scenario busy
    python tests/mock_sapstartsrv.py --port 0 --port-file port.txt   # free port
"""

from __future__ import annotations

import argparse
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FX = Path(__file__).parent / "fixtures"
SCENARIOS = {
    "ok": {
        "GetProcessList": "GetProcessList_ok.xml",
        "ABAPGetWPTable": "ABAPGetWPTable_ok.xml",
        "GetSystemInstanceList": "GetSystemInstanceList_ok.xml",
    },
    "busy": {
        "GetProcessList": "GetProcessList_degraded.xml",
        "ABAPGetWPTable": "ABAPGetWPTable_busy.xml",
        "GetSystemInstanceList": "GetSystemInstanceList_ok.xml",
        "GetQueueStatistic": "GetQueueStatistic_backlog.xml",
    },
}


def make_server(port: int = 0, scenario: str = "ok") -> ThreadingHTTPServer:
    """Create the server; port 0 lets the OS pick a free port (see server_address)."""
    files = SCENARIOS[scenario]

    class H(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            m = re.search(r"<ns1:(\w+)", body)
            name = files.get(m.group(1) if m else "", "Fault_permission.xml")
            data = (FX / name).read_bytes()
            self.send_response(500 if name.startswith("Fault") else 200)
            self.send_header("Content-Type", "text/xml")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), H)


def start_background(port: int = 0, scenario: str = "ok") -> ThreadingHTTPServer:
    srv = make_server(port, scenario)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=50013)
    ap.add_argument("--scenario", choices=SCENARIOS, default="ok")
    ap.add_argument("--port-file", help="write the actual port to this file once listening")
    a = ap.parse_args()
    srv = make_server(a.port, a.scenario)
    port = srv.server_address[1]
    if a.port_file:
        Path(a.port_file).write_text(str(port), encoding="ascii")
    print(f"mock sapstartsrv ({a.scenario}) on http://127.0.0.1:{port}/SAPControl", flush=True)
    srv.serve_forever()
