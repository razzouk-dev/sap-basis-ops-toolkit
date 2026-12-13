"""SAP instance health check based on sapstartsrv data.

Evaluates what a Basis admin checks first in a 2nd-level ticket:
  * Are all OS processes of the instance GREEN?        (sapcontrol GetProcessList)
  * Are all instances of the system reachable?          (GetSystemInstanceList)
  * Are dialog work processes exhausted / stuck?        (ABAPGetWPTable  ~ SM50)
  * Do dispatcher queues build up?                      (GetQueueStatistic ~ dpmon)

The evaluation functions are pure (dict in, findings out) so they can be
unit-tested with recorded responses and reused with other data sources.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from .findings import Finding, Severity, to_int
from .sapcontrol import Row, SapControlClient, SapControlError

DEFAULT_THRESHOLDS: dict[str, int] = {
    "dia_busy_warn_pct": 70,
    "dia_busy_crit_pct": 90,
    "wp_runtime_warn_s": 600,
    "wp_runtime_crit_s": 3600,
    "wp_errors_warn": 1,
    "queue_now_warn": 10,
    "queue_now_crit": 50,
}

_COLOR: dict[str, Severity] = {
    "SAPControl-GREEN": Severity.OK,
    "SAPControl-YELLOW": Severity.WARNING,
    "SAPControl-RED": Severity.CRITICAL,
    "SAPControl-GRAY": Severity.CRITICAL,
}


def evaluate_processes(processes: list[Row]) -> list[Finding]:
    if not processes:
        return [
            Finding(
                "processes",
                Severity.CRITICAL,
                "GetProcessList returned no processes - instance not started?",
                "Check sapstartsrv and the start profile; run 'sapcontrol -nr NN -function Start'.",
                "KBA 3770726",
            )
        ]
    out: list[Finding] = []
    for p in processes:
        sev = _COLOR.get(p.get("dispstatus", ""), Severity.UNKNOWN)
        if sev is Severity.OK:
            continue
        out.append(
            Finding(
                "processes",
                sev,
                f"Process {p.get('name')} ({p.get('description')}) is {p.get('textstatus')}",
                f"Check work directory trace dev_{_trace_hint(p.get('name', ''))} and sapstart.log; "
                "restart only after root cause is known.",
                data=p,
            )
        )
    if not out:
        out.append(Finding("processes", Severity.OK, f"All {len(processes)} instance processes are GREEN"))
    return out


def _trace_hint(name: str) -> str:
    name = name.lower()
    if "disp" in name:
        return "disp"
    if "icman" in name:
        return "icm"
    if "gwrd" in name:
        return "rd"
    if "msg" in name:
        return "ms"
    if "enq" in name:
        return "enqsrv / dev_enq*"
    return "*"


def evaluate_instances(instances: list[Row]) -> list[Finding]:
    out: list[Finding] = []
    for inst in instances:
        sev = _COLOR.get(inst.get("dispstatus", ""), Severity.UNKNOWN)
        if sev is not Severity.OK:
            out.append(
                Finding(
                    "instances",
                    sev,
                    f"Instance {inst.get('hostname')}/{inst.get('instanceNr')} "
                    f"({inst.get('features')}) is {inst.get('dispstatus')}",
                    "Check host availability, sapstartsrv of that instance and message server connection (SM51).",
                    data=inst,
                )
            )
    if instances and not out:
        out.append(Finding("instances", Severity.OK, f"All {len(instances)} instances of the system are GREEN"))
    return out


def evaluate_workprocesses(wps: list[Row], t: dict[str, int] | None = None) -> list[Finding]:
    t = {**DEFAULT_THRESHOLDS, **(t or {})}
    out: list[Finding] = []
    if not wps:
        return [Finding("workprocesses", Severity.UNKNOWN, "No work process data (ABAP not running or no ABAP stack)")]

    by_type = Counter(w.get("Typ") for w in wps)
    dia = [w for w in wps if w.get("Typ") == "DIA"]
    busy = [w for w in dia if w.get("Status") in ("Run", "Hold")]
    if dia:
        pct = round(100 * len(busy) / len(dia))
        sev = (
            Severity.CRITICAL
            if pct >= t["dia_busy_crit_pct"]
            else Severity.WARNING
            if pct >= t["dia_busy_warn_pct"]
            else Severity.OK
        )
        out.append(
            Finding(
                "workprocesses",
                sev,
                f"{len(busy)}/{len(dia)} dialog work processes busy ({pct}%)",
                ""
                if sev is Severity.OK
                else "Analyse SM50/SM66 for long runners and locks (SM12), check users in SM04; "
                "consider rdisp/wp_no_dia or additional app server if structural.",
                data={"busy_pct": pct, "by_type": dict(by_type)},
            )
        )

    for w in wps:
        runtime = to_int(w.get("Time", ""))
        if runtime >= t["wp_runtime_warn_s"] and w.get("Status") in ("Run", "Hold"):
            sev = Severity.CRITICAL if runtime >= t["wp_runtime_crit_s"] else Severity.WARNING
            out.append(
                Finding(
                    "long_runner",
                    sev,
                    f"WP {w.get('No')} ({w.get('Typ')}) runs {runtime}s: program {w.get('Program') or '-'}, "
                    f"user {w.get('User') or '-'}, client {w.get('Client') or '-'}, action {w.get('Action') or '-'} "
                    f"{w.get('Table') or ''}".strip(),
                    "Check SM50 details / ST05 trace; coordinate with job owner before cancelling (SM50 -> Cancel w/o core).",
                    data=w,
                )
            )
        if w.get("Status") == "Hold":
            out.append(
                Finding(
                    "wp_hold",
                    Severity.WARNING,
                    f"WP {w.get('No')} ({w.get('Typ')}) on HOLD, reason '{w.get('Reason')}'",
                    "Reason RFC/CPIC -> check SM58/SMGW; PRIV -> memory (ST02); SLEEP/LOCK -> SM12.",
                    data=w,
                )
            )
        if w.get("Status") in ("Stop", "Ended", "Stopped") or to_int(w.get("Err", "")) >= t["wp_errors_warn"]:
            out.append(
                Finding(
                    "wp_errors",
                    Severity.WARNING,
                    f"WP {w.get('No')} ({w.get('Typ')}) status {w.get('Status')}, restarts/errors {w.get('Err') or 0}",
                    f"Read trace dev_w{w.get('No')} in the work directory (use 'sapbasis triage').",
                    data=w,
                )
            )

    for needed in ("DIA", "BTC", "UPD", "SPO"):
        if by_type.get(needed, 0) == 0:
            out.append(
                Finding(
                    "wp_config",
                    Severity.WARNING,
                    f"No work process of type {needed} configured on this instance",
                    "Check rdisp/wp_no_* / rdisp/wp_max_no in the instance profile.",
                )
            )
    return out


def evaluate_queues(queues: list[Row], t: dict[str, int] | None = None) -> list[Finding]:
    t = {**DEFAULT_THRESHOLDS, **(t or {})}
    out: list[Finding] = []
    for q in queues:
        now = to_int(q.get("Now", ""))
        if now >= t["queue_now_warn"]:
            sev = Severity.CRITICAL if now >= t["queue_now_crit"] else Severity.WARNING
            out.append(
                Finding(
                    "dispatcher_queue",
                    sev,
                    f"Dispatcher queue {q.get('Typ')}: {now} requests waiting (high {q.get('High')}, max {q.get('Max')})",
                    "Requests wait for free work processes - see work process findings and dpmon.",
                    data=q,
                )
            )
    if queues and not out:
        out.append(Finding("dispatcher_queue", Severity.OK, "No dispatcher queue backlog"))
    return out


def run(client: SapControlClient, thresholds: dict[str, int] | None = None) -> tuple[list[Finding], dict[str, Any]]:
    """Query a live instance and evaluate everything. Returns (findings, raw)."""
    findings: list[Finding] = []
    raw: dict[str, Any] = {"host": client.host, "instance_nr": client.instance_nr, "port": client.effective_port}

    steps: list[tuple[str, Callable[[], list[Row]], Callable[[list[Row]], list[Finding]]]] = [
        ("processes", client.get_process_list, evaluate_processes),
        ("instances", client.get_system_instance_list, evaluate_instances),
        ("workprocesses", client.abap_get_wp_table, lambda d: evaluate_workprocesses(d, thresholds)),
        ("queues", client.get_queue_statistic, lambda d: evaluate_queues(d, thresholds)),
    ]
    for name, fetch, evaluate in steps:
        try:
            data = fetch()
        except SapControlError as exc:
            sev = Severity.CRITICAL if name == "processes" else Severity.UNKNOWN
            findings.append(
                Finding(name, sev, str(exc), "Verify host/instance number, port 5<NN>13 in the firewall and credentials.")
            )
            if name == "processes":
                break  # no point continuing if sapstartsrv is unreachable
            continue
        raw[name] = data
        findings.extend(evaluate(data))
    return findings, raw
