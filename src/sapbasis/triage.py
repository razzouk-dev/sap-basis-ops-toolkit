"""2nd/3rd-level incident triage for an SAP instance work directory.

Scans /usr/sap/<SID>/<INSTANCE>/work (dev_w*, dev_disp, dev_icm, dev_ms,
dev_rd, sapstart.log, available.log ...) for known error signatures and turns
them into an ordered list of hypotheses with next steps - the first thing a
Basis consultant does when a ticket says "system slow / down / dumps".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .findings import Finding, Severity


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: str
    severity: Severity
    title: str
    recommendation: str
    reference: str = ""


RULES: list[Rule] = [
    Rule(
        "db_connect",
        r"SQL error -10709|DbSlConnect.*fail|db_connect.*failed|ORA-12541|SQL30081N|ThHdlReconnect",
        Severity.CRITICAL,
        "Database connection lost / refused",
        "Check DB status (HDB info / sapcontrol -nr <DB_NR> -function GetProcessList), hdbuserstore LIST, "
        "network between app server and DB, DB trace (indexserver trace for HANA).",
    ),
    Rule(
        "sigsegv",
        r"SIGSEGV|SIGBUS|core dumped|\bsignal 11\b",
        Severity.CRITICAL,
        "Work process crashed (signal / core)",
        "Collect the C-stack from dev_w<N>, check kernel patch level (disp+work -v) and search SAP Notes "
        "for the top stack function; kernel update may be required.",
    ),
    Rule(
        "dead_wp",
        r"DpHdlDeadWp|DpWpDynCreate.*fail|WP.*died",
        Severity.WARNING,
        "Work process died and was restarted by the dispatcher",
        "Look at the dev_w<N> of the dead WP for the root cause right before the restart.",
    ),
    Rule(
        "memory",
        r"TSV_TNEW_PAGE_ALLOC_FAILED|NO_ROLL_MEMORY|SYSTEM_NO_ROLL|heaplimit|PRIV mode|"
        r"STORAGE_PARAMETERS_WRONG_SET|EmAllocMmBlock.*fail|ES_ALLOC.*fail",
        Severity.WARNING,
        "Memory exhaustion (extended/heap/roll memory)",
        "Check ST02 / ST22 for the dump, em/initial_size_MB, abap/heap_area_*; check the triggering "
        "program for unbounded internal tables before increasing parameters.",
        "SAP Note 941735",
    ),
    Rule(
        "shm_sem",
        r"ShmCreate.*fail|ShmProtect|SemRq|SemRel.*fail|sem.*timeout",
        Severity.WARNING,
        "Shared memory / semaphore problem",
        "Check 'sappfpar check pf=<profile>', kernel.sem/shm* sysctl values and stale IPC objects "
        "('cleanipc <NN> remove' only with the instance stopped).",
    ),
    Rule(
        "network",
        r"NiPConnect2|NIECONN_REFUSED|NIEHOST_UNKNOWN|NiHLGetNodeAddr|Connection refused",
        Severity.WARNING,
        "Network / name resolution error between SAP components",
        "Verify hostname resolution (getent hosts), firewall for 32NN/33NN/36NN, niping -c -H <host>.",
    ),
    Rule(
        "gateway",
        r"CPIC-CALL|CMRCV|reginfo|secinfo|GW_.*denied|gw/acl",
        Severity.WARNING,
        "Gateway / RFC communication error",
        "Check SMGW logs, reginfo/secinfo ACLs, SM59 destination of the caller.",
    ),
    Rule(
        "timeout",
        r"TIME_OUT|rdisp/max_wprun_time|timeout.*exceeded",
        Severity.WARNING,
        "Dialog step exceeded max runtime",
        "Identify the program in ST22, check ST05/SAT trace; long-running reports belong in background (SM36).",
    ),
    Rule(
        "license",
        r"[Ll]icen[sc]e.*(expired|invalid|not valid)|SLIC",
        Severity.CRITICAL,
        "SAP license problem",
        "Check SLICENSE / 'saplikey -show' and the hardware key ('saplikey -get').",
    ),
    Rule(
        "ssl",
        r"SSL.*(fail|error)|PSE.*(expired|not found)|SAPSSLS\.pse",
        Severity.WARNING,
        "SSL / PSE problem (ICM or SNC)",
        "Check STRUST for expired certificates and the PSE files in $(DIR_INSTANCE)/sec.",
    ),
    Rule(
        "generic_error",
        r"\*\*\* ERROR =>",
        Severity.WARNING,
        "Generic kernel error lines",
        "Read the surrounding lines; correlate the timestamp with the other traces.",
    ),
]

TRACE_GLOBS = [
    "dev_w*",
    "dev_disp*",
    "dev_icm*",
    "dev_ms*",
    "dev_rd*",
    "dev_enq*",
    "sapstart.log",
    "sapstartsrv.log",
    "dev_sapstart*",
]


@dataclass
class Hit:
    rule: Rule
    file: str
    count: int = 0
    first_line: int = 0
    samples: list[str] = field(default_factory=list)


def scan_file(path: Path, rules: list[Rule] = RULES, max_samples: int = 3) -> dict[str, Hit]:
    compiled = [(r, re.compile(r.pattern)) for r in rules]
    hits: dict[str, Hit] = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return hits
    for no, line in enumerate(lines, 1):
        for rule, rx in compiled:
            if rx.search(line):
                h = hits.setdefault(rule.id, Hit(rule, path.name, first_line=no))
                h.count += 1
                if len(h.samples) < max_samples:
                    h.samples.append(f"{path.name}:{no}: {line.strip()[:200]}")
                break  # one rule per line: rules are ordered by specificity
    return hits


def scan_workdir(workdir: str | Path) -> list[Hit]:
    wd = Path(workdir)
    files = sorted({p for g in TRACE_GLOBS for p in wd.glob(g) if p.is_file()})
    hits: list[Hit] = []
    for f in files:
        hits.extend(scan_file(f).values())
    return hits


# ----------------------------------------------------- availability.log

_AVAIL_RX = re.compile(
    r"^(Available|Unavailable)\s+(\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2})\s*-\s*(\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2})"
)


def parse_available_log(path: Path) -> dict[str, Any] | None:
    """Compute availability from the instance's available.log."""
    if not path.exists():
        return None
    up = down = 0.0
    outages: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _AVAIL_RX.match(line.strip())
        if not m:
            continue
        start = datetime.strptime(m.group(2), "%d.%m.%Y %H:%M:%S")
        end = datetime.strptime(m.group(3), "%d.%m.%Y %H:%M:%S")
        secs = max((end - start).total_seconds(), 0)
        if m.group(1) == "Available":
            up += secs
        else:
            down += secs
            outages.append({"from": start.isoformat(), "to": end.isoformat(), "minutes": round(secs / 60, 1)})
    total = up + down
    if total == 0:
        return None
    return {
        "availability_pct": round(100 * up / total, 3),
        "up_hours": round(up / 3600, 1),
        "down_minutes": round(down / 60, 1),
        "outages": outages,
    }


def run(workdir: str | Path) -> list[Finding]:
    wd = Path(workdir)
    if not wd.is_dir():
        return [Finding("triage", Severity.UNKNOWN, f"Work directory {wd} not found")]
    findings: list[Finding] = []
    merged: dict[str, list[Hit]] = {}
    for h in scan_workdir(wd):
        merged.setdefault(h.rule.id, []).append(h)

    for rule in RULES:  # keep rule order = priority order
        hs = merged.get(rule.id)
        if not hs:
            continue
        total = sum(h.count for h in hs)
        files = ", ".join(sorted({h.file for h in hs}))
        samples = [s for h in hs for s in h.samples][:5]
        findings.append(
            Finding(
                f"triage:{rule.id}",
                rule.severity,
                f"{rule.title}: {total} hit(s) in {files}",
                rule.recommendation,
                rule.reference,
                {"samples": samples, "count": total},
            )
        )

    avail = parse_available_log(wd / "available.log")
    if avail:
        pct = avail["availability_pct"]
        sev = Severity.OK if pct >= 99.5 else Severity.WARNING if pct >= 98 else Severity.CRITICAL
        findings.append(
            Finding(
                "availability",
                sev,
                f"Instance availability {pct}% ({len(avail['outages'])} outage(s), "
                f"{avail['down_minutes']} min down) according to available.log",
                "Correlate outage windows with sapstart.log and the traces above.",
                data=avail,
            )
        )
    if not findings:
        findings.append(Finding("triage", Severity.OK, "No known error signatures found in the work directory"))
    return findings
