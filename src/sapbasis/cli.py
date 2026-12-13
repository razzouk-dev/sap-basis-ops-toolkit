"""Command line interface: ``sapbasis <command> [options]``.

Commands:
  preflight   Linux installation preflight (based on SAP Notes)
  health      Health check of a running instance via sapstartsrv
  triage      Analyse an instance work directory (dev_* traces, available.log)
  capture     Save raw SAPControl responses of a real system
  exporter    Run the Prometheus exporter

The exit code is the overall severity (0 OK, 1 WARNING, 2 CRITICAL, 3 UNKNOWN),
so every command can be used as an Icinga/Nagios check or as a CI/Ansible gate.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
from pathlib import Path
from typing import Any

from . import __version__, healthcheck, preflight_linux, triage
from .findings import Finding, Severity, overall
from .report import FORMATS, render
from .sapcontrol import SapControlClient, SapControlError

CAPTURE_METHODS: dict[str, dict[str, object]] = {
    "GetProcessList": {},
    "GetSystemInstanceList": {"timeout": 0},
    "ABAPGetWPTable": {"activeOnly": "false"},
    "GetQueueStatistic": {},
    "GetVersionInfo": {},
    "GetInstanceProperties": {},
}


def _client(a: argparse.Namespace) -> SapControlClient:
    pw = os.environ.get("SAPCONTROL_PASSWORD")
    if a.user and pw is None and a.ask_password:
        pw = getpass.getpass(f"Password for {a.user}: ")
    return SapControlClient(
        host=a.host,
        instance_nr=a.nr,
        user=a.user,
        password=pw,
        https=a.https,
        verify_tls=not a.insecure,
        timeout=a.timeout,
        port=a.port,
    )


def _emit(findings: list[Finding], a: argparse.Namespace, title: str, raw: dict[str, Any] | None = None) -> int:
    text = render(findings, a.format, title, raw)
    if a.output:
        out = Path(a.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"report written to {out} (overall {overall(findings).name})")
    else:
        print(text)
    return int(overall(findings))


def _out_opts(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("-f", "--format", choices=FORMATS, default="text", help="output format (default: text)")
    sp.add_argument("-o", "--output", help="write the report to this file instead of stdout")


def _conn_opts(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--host", required=True, help="host running sapstartsrv")
    sp.add_argument("--nr", default="00", help="instance number, default 00 (port 5NN13)")
    sp.add_argument("--port", type=int, help="override the port (SSH tunnel, Docker mapping)")
    sp.add_argument("--user", help="<sid>adm for protected methods; password from $SAPCONTROL_PASSWORD")
    sp.add_argument("--ask-password", action="store_true", help="prompt for the password")
    sp.add_argument("--https", action="store_true", help="use HTTPS (port 5NN14)")
    sp.add_argument("--insecure", action="store_true", help="do not verify the TLS certificate (lab only)")
    sp.add_argument("--timeout", type=float, default=15, help="HTTP timeout in seconds (default 15)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sapbasis", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("-v", "--verbose", action="count", default=0, help="-v info, -vv debug logging to stderr")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("preflight", help="Linux preflight before an SAP installation")
    sp.add_argument("-c", "--config", help="YAML file with target values")
    sp.add_argument("--nr", help="instance number whose ports are checked")
    _out_opts(sp)

    sp = sub.add_parser("health", help="health check via sapstartsrv")
    _conn_opts(sp)
    _out_opts(sp)

    sp = sub.add_parser("triage", help="analyse a work directory")
    sp.add_argument("workdir", help="e.g. /usr/sap/A4H/D00/work or a copy of it")
    _out_opts(sp)

    sp = sub.add_parser("capture", help="store raw SAPControl XML responses")
    _conn_opts(sp)
    sp.add_argument("--out", default="data/captures", help="target directory (default data/captures)")

    sp = sub.add_parser("exporter", help="run the Prometheus exporter")
    sp.add_argument("-c", "--config", required=True, help="YAML file with targets")
    sp.add_argument("--port", type=int, default=9680, help="listen port (default 9680)")
    sp.add_argument("--bind", default="0.0.0.0", help="listen address (default 0.0.0.0)")
    return p


def _capture(a: argparse.Namespace) -> int:
    c = _client(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rc = 0
    for method, params in CAPTURE_METHODS.items():
        c.last_raw = b""
        try:
            c.call(method, **params)
            status = "ok"
        except SapControlError as exc:
            status, rc = f"error: {exc}", 1
        if c.last_raw:
            (out / f"{method}.xml").write_bytes(c.last_raw)
        print(f"{method:<24} {status}")
    print(f"raw responses stored in {out}/ - review before committing (hostnames, users)!")
    return rc


def main(argv: list[str] | None = None) -> int:
    # Windows consoles may not be UTF-8; never crash on output encoding.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="replace")

    a = build_parser().parse_args(argv)
    logging.basicConfig(
        level=[logging.WARNING, logging.INFO, logging.DEBUG][min(a.verbose, 2)],
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if a.cmd == "preflight":
        cfg = preflight_linux.load_config(a.config)
        if a.nr:
            cfg["instance_nr"] = a.nr
        return _emit(preflight_linux.run(cfg), a, "SAP Linux Preflight")
    if a.cmd == "health":
        client = _client(a)
        findings, raw = healthcheck.run(client)
        return _emit(findings, a, f"SAP Health Check {a.host}:{client.effective_port} (instance {a.nr})", raw)
    if a.cmd == "triage":
        return _emit(triage.run(a.workdir), a, f"SAP Incident Triage {a.workdir}")
    if a.cmd == "capture":
        return _capture(a)
    if a.cmd == "exporter":
        from .exporter import serve

        serve(a.config, a.port, a.bind)
        return int(Severity.OK)
    return int(Severity.UNKNOWN)


if __name__ == "__main__":
    sys.exit(main())
