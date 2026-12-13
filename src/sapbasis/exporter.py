"""Prometheus exporter for SAP instances (via sapstartsrv / SAPControl).

Serves ``/metrics`` in the Prometheus text format and ``/healthz`` for
liveness probes. Targets are configured in YAML; passwords are never stored
in the file, only the name of an environment variable::

    targets:
      - {name: A4H_D00, host: vhcala4hci, instance_nr: "00", user: a4hadm, password_env: A4H_PW}
"""

from __future__ import annotations

import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from .findings import to_int
from .sapcontrol import SapControlClient, SapControlError

log = logging.getLogger(__name__)

_STATE = {"SAPControl-GREEN": 0, "SAPControl-YELLOW": 1, "SAPControl-RED": 2, "SAPControl-GRAY": 3}

HEADER = """\
# HELP sap_up 1 if sapstartsrv answered GetProcessList, else 0
# TYPE sap_up gauge
# HELP sap_process_state Process state: 0=GREEN 1=YELLOW 2=RED 3=GRAY/unknown
# TYPE sap_process_state gauge
# HELP sap_workprocesses Number of ABAP work processes by type and status
# TYPE sap_workprocesses gauge
# HELP sap_wp_runtime_seconds Runtime of the current request in the work process
# TYPE sap_wp_runtime_seconds gauge
# HELP sap_dispatcher_queue_now Requests currently waiting in the dispatcher queue
# TYPE sap_dispatcher_queue_now gauge
# HELP sap_dispatcher_queue_high High-water mark of the dispatcher queue
# TYPE sap_dispatcher_queue_high gauge
# HELP sap_scrape_duration_seconds Time needed to query the instance
# TYPE sap_scrape_duration_seconds gauge
"""


def _esc(v: object) -> str:
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def collect(name: str, client: SapControlClient) -> list[str]:
    """Return metric lines (without HELP/TYPE) for one instance."""
    lbl = f'instance="{_esc(name)}"'
    lines: list[str] = []
    t0 = time.monotonic()
    try:
        procs = client.get_process_list()
    except SapControlError as exc:
        log.warning("%s: %s", name, exc)
        return [f"sap_up{{{lbl}}} 0"]
    lines.append(f"sap_up{{{lbl}}} 1")
    for p in procs:
        lines.append(f'sap_process_state{{{lbl},process="{_esc(p.get("name"))}"}} {_STATE.get(p.get("dispstatus", ""), 3)}')

    try:
        counts: dict[tuple[str, str], int] = {}
        for w in client.abap_get_wp_table():
            key = (w.get("Typ", "?"), w.get("Status", "?"))
            counts[key] = counts.get(key, 0) + 1
            lines.append(
                f'sap_wp_runtime_seconds{{{lbl},wp="{_esc(w.get("No"))}",type="{_esc(w.get("Typ"))}"}} {to_int(w.get("Time"))}'
            )
        for (typ, st), n in sorted(counts.items()):
            lines.append(f'sap_workprocesses{{{lbl},type="{_esc(typ)}",status="{_esc(st)}"}} {n}')
    except SapControlError as exc:
        log.info("%s: no work process data: %s", name, exc)

    try:
        for q in client.get_queue_statistic():
            ql = f'{lbl},queue="{_esc(q.get("Typ"))}"'
            lines.append(f"sap_dispatcher_queue_now{{{ql}}} {to_int(q.get('Now'))}")
            lines.append(f"sap_dispatcher_queue_high{{{ql}}} {to_int(q.get('High'))}")
    except SapControlError as exc:
        log.info("%s: no queue data: %s", name, exc)

    lines.append(f"sap_scrape_duration_seconds{{{lbl}}} {time.monotonic() - t0:.3f}")
    return lines


def load_targets(path: str | Path) -> list[tuple[str, SapControlClient]]:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    out = []
    for t in cfg["targets"]:
        pw = os.environ.get(t["password_env"]) if t.get("password_env") else None
        client = SapControlClient(
            host=t["host"],
            instance_nr=str(t.get("instance_nr", "00")),
            user=t.get("user"),
            password=pw,
            https=bool(t.get("https", False)),
            verify_tls=t.get("verify_tls", True),
            port=t.get("port"),
        )
        out.append((str(t["name"]), client))
    return out


def render_metrics(targets: list[tuple[str, SapControlClient]]) -> str:
    return HEADER + "\n".join(line for name, c in targets for line in collect(name, c)) + "\n"


def make_server(config: str | Path, port: int = 9680, bind: str = "0.0.0.0") -> ThreadingHTTPServer:
    """Create the HTTP server (port 0 = pick a free port); call serve_forever() on it."""
    targets = load_targets(config)
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/healthz":
                self._send(200, "ok\n")
            elif self.path == "/metrics":
                with lock:
                    self._send(200, render_metrics(targets), "text/plain; version=0.0.4")
            else:
                self._send(404, "not found\n")

        def _send(self, code: int, body: str, ctype: str = "text/plain") -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            log.debug(format, *args)

    server = ThreadingHTTPServer((bind, port), Handler)
    log.info("exporter on %s:%d for %d target(s)", bind, server.server_address[1], len(targets))
    return server


def serve(config: str | Path, port: int = 9680, bind: str = "0.0.0.0") -> None:  # pragma: no cover
    server = make_server(config, port, bind)
    print(f"sapbasis exporter listening on http://{bind}:{server.server_address[1]}/metrics")
    server.serve_forever()
