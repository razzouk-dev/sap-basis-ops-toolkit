"""Linux preflight check before installing SAP NetWeaver / ABAP Platform.

Reads live values from /proc, /etc and the network stack - no root needed for
most checks. Every check returns Findings with the SAP Note it is based on,
so the output can be attached directly to an installation protocol.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml

from .findings import Finding, Severity

Config = dict[str, Any]


def load_config(path: str | os.PathLike[str] | None = None) -> Config:
    """Load target values; default is the YAML shipped inside the package."""
    if path:
        text = Path(path).read_text(encoding="utf-8")
    else:
        text = files("sapbasis").joinpath("linux_preflight.yaml").read_text(encoding="utf-8")
    cfg: Config = yaml.safe_load(text)
    return cfg


# ----------------------------------------------------------- data readers


def read_os_release(path: str = "/etc/os-release") -> dict[str, str]:
    data: dict[str, str] = {}
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k] = v.strip().strip('"')
    except OSError:
        pass
    return data


def read_meminfo(path: str = "/proc/meminfo") -> dict[str, int]:
    out: dict[str, int] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"(\w+):\s+(\d+)", line)
        if m:
            out[m.group(1)] = int(m.group(2))  # kB
    return out


def read_sysctl(key: str) -> str | None:
    p = Path("/proc/sys") / key.replace(".", "/")
    try:
        return p.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def listening_ports() -> set[int]:
    ports: set[int] = set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            for line in Path(f).read_text(encoding="utf-8").splitlines()[1:]:
                cols = line.split()
                if len(cols) > 3 and cols[3] == "0A":  # TCP_LISTEN
                    ports.add(int(cols[1].rsplit(":", 1)[1], 16))
        except OSError:
            continue
    return ports


# ------------------------------------------------------------- checks


def check_os(osr: dict[str, str], cfg: Config) -> list[Finding]:
    os_id = osr.get("ID", "unknown")
    pretty = osr.get("PRETTY_NAME", os_id)
    if os_id in cfg["supported_os_ids"]:
        return [
            Finding(
                "os",
                Severity.OK,
                f"{pretty} is an SAP-supported Linux distribution",
                "Check the exact release in the SAP Product Availability Matrix (PAM).",
                "SAP Note 2369910",
            )
        ]
    return [
        Finding(
            "os",
            Severity.WARNING,
            f"{pretty} (ID={os_id}) is not SLES/SLES for SAP/RHEL - not supported for productive SAP",
            "Use only for lab/training. Productive systems need SLES for SAP or RHEL for SAP.",
            "SAP Note 2369910",
            {"id": os_id, "version": osr.get("VERSION_ID")},
        )
    ]


def check_cpu_ram(meminfo: dict[str, int], cfg: Config, cpu_count: int | None = None) -> list[Finding]:
    cpus = cpu_count or os.cpu_count() or 0
    ram_gb = round(meminfo.get("MemTotal", 0) / 1024 / 1024, 1)
    out = [
        Finding(
            "cpu",
            Severity.OK if cpus >= cfg["min_cpu"] else Severity.WARNING,
            f"{cpus} CPU cores (minimum {cfg['min_cpu']})",
            data={"cpus": cpus},
        )
    ]
    sev = Severity.OK if ram_gb >= cfg["min_ram_gb"] else Severity.WARNING
    out.append(
        Finding(
            "ram",
            sev,
            f"{ram_gb} GB RAM (minimum {cfg['min_ram_gb']} GB for this profile)",
            "" if sev is Severity.OK else "Size the host with SAP Quick Sizer / sizing guide.",
            data={"ram_gb": ram_gb},
        )
    )
    return out


def recommended_swap_gb(ram_gb: float, table: list[dict[str, Any]]) -> float:
    for row in table:
        if ram_gb < row["ram_below_gb"]:
            val = row["swap_gb"]
            return round(2 * ram_gb, 1) if val == "2x" else float(val)
    return float(table[-1]["swap_gb"])


def check_swap(meminfo: dict[str, int], cfg: Config) -> list[Finding]:
    ram_gb = meminfo.get("MemTotal", 0) / 1024 / 1024
    swap_gb = round(meminfo.get("SwapTotal", 0) / 1024 / 1024, 1)
    rec = recommended_swap_gb(ram_gb, cfg["swap_table"])
    sev = Severity.OK if swap_gb >= rec else Severity.WARNING
    return [
        Finding(
            "swap",
            sev,
            f"Swap {swap_gb} GB, recommended {rec} GB for {ram_gb:.1f} GB RAM",
            "" if sev is Severity.OK else "Add a swap partition/file (mkswap, swapon, /etc/fstab).",
            "SAP Note 1597355",
            {"swap_gb": swap_gb, "recommended_gb": rec},
        )
    ]


def _ints(value: str) -> list[int]:
    return [int(x) for x in value.split()]


def check_sysctl(cfg: Config, reader: Callable[[str], str | None] = read_sysctl) -> list[Finding]:
    out: list[Finding] = []
    for key, rule in cfg["sysctl"].items():
        current = reader(key)
        if current is None:
            out.append(Finding("sysctl", Severity.UNKNOWN, f"{key}: not readable (container/namespace?)"))
            continue
        cur, want = _ints(current), rule["min"]
        want = want if isinstance(want, list) else [want]
        ok = len(cur) >= len(want) and all(c >= w for c, w in zip(cur, want, strict=False))
        out.append(
            Finding(
                "sysctl",
                Severity.OK if ok else Severity.WARNING,
                f"{key} = {current} (minimum {' '.join(map(str, want))})",
                ""
                if ok
                else "Set in /etc/sysctl.d/sap.conf (or via saptune / tuned 'sap-netweaver' profile) and run 'sysctl --system'.",
                "SAP Notes 2578899 / 2772999 / 3108316",
            )
        )
    return out


def check_limits(
    cfg: Config, limits_dir: str = "/etc/security/limits.d", limits_file: str = "/etc/security/limits.conf"
) -> list[Finding]:
    group, need = cfg["limits"]["group"], cfg["limits"]["nofile_min"]
    found: str | None = None
    candidates = [Path(limits_file)]
    if Path(limits_dir).is_dir():
        candidates += sorted(Path(limits_dir).glob("*.conf"))
    for f in candidates:
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) == 4 and parts[0] == f"@{group}" and parts[2] == "nofile" and parts[1] in ("hard", "-"):
                    found = parts[3]
        except OSError:
            continue
    if found is None:
        return [
            Finding(
                "limits",
                Severity.WARNING,
                f"No 'nofile' limit for @{group} configured",
                f"Create /etc/security/limits.d/99-sap.conf with '@{group} hard nofile {need}' and soft accordingly.",
                "SAP Notes 2772999 / 3108316",
            )
        ]
    ok = found == "unlimited" or int(found) >= need
    return [
        Finding(
            "limits",
            Severity.OK if ok else Severity.WARNING,
            f"@{group} hard nofile = {found} (minimum {need})",
            reference="SAP Notes 2772999 / 3108316",
        )
    ]


def check_uuidd() -> list[Finding]:
    sockets = ["/run/uuidd/request", "/var/run/uuidd/request"]
    if any(Path(s).exists() for s in sockets):
        return [Finding("uuidd", Severity.OK, "uuidd socket present", reference="SAP Note 1391070")]
    if shutil.which("systemctl"):
        r = subprocess.run(["systemctl", "is-active", "uuidd.socket"], capture_output=True, text=True)
        if r.stdout.strip() == "active":
            return [Finding("uuidd", Severity.OK, "uuidd.socket is active", reference="SAP Note 1391070")]
    return [
        Finding(
            "uuidd",
            Severity.CRITICAL,
            "uuidd is not running - SAP GUID generation would be unsafe",
            "Install package 'uuidd' and run 'systemctl enable --now uuidd.socket'.",
            "SAP Note 1391070",
        )
    ]


def check_hostname(cfg: Config, hostname: str | None = None) -> list[Finding]:
    full = hostname or socket.gethostname()
    short = full.split(".")[0]
    out: list[Finding] = []
    ok_len = len(short) <= cfg["hostname_max_len"]
    ok_chars = re.fullmatch(r"[A-Za-z0-9-]+", short) is not None and not short[0].isdigit()
    out.append(
        Finding(
            "hostname",
            Severity.OK if ok_len and ok_chars else Severity.CRITICAL,
            f"Short hostname '{short}' ({len(short)} chars, max {cfg['hostname_max_len']}, "
            f"allowed: letters, digits, '-'; no leading digit)",
            "" if ok_len and ok_chars else "Use a virtual hostname (SAPINST_USE_HOSTNAME) that complies.",
            "SAP Note 611361",
        )
    )
    try:
        addrs = {str(ai[4][0]) for ai in socket.getaddrinfo(full, None)}
        loop = all(a.startswith("127.") or a == "::1" for a in addrs)
        out.append(
            Finding(
                "name_resolution",
                Severity.WARNING if loop else Severity.OK,
                f"{full} resolves to {', '.join(sorted(addrs))}",
                "Hostname must resolve to the real (non-loopback) IP in /etc/hosts and DNS." if loop else "",
                "SAP Note 611361",
            )
        )
    except socket.gaierror:
        out.append(
            Finding(
                "name_resolution",
                Severity.CRITICAL,
                f"{full} cannot be resolved",
                "Add the host to DNS and /etc/hosts (IP FQDN short).",
                "SAP Note 611361",
            )
        )
    return out


def check_filesystems(cfg: Config) -> list[Finding]:
    out: list[Finding] = []
    for mount, rule in cfg["filesystems"].items():
        path = Path(mount)
        probe = path if path.exists() else path.parent
        usage = shutil.disk_usage(probe)
        free_gb = round(usage.free / 1024**3, 1)
        sev = Severity.OK if free_gb >= rule["min_free_gb"] else Severity.WARNING
        note = "" if path.exists() else f" ({mount} does not exist yet, measured on {probe})"
        out.append(
            Finding(
                "filesystem",
                sev,
                f"{mount}: {free_gb} GB free (minimum {rule['min_free_gb']} GB){note}",
                "" if sev is Severity.OK else "Extend the logical volume (lvextend -r) before installation.",
                data={"mount": mount, "free_gb": free_gb},
            )
        )
    return out


def check_ports(cfg: Config, listening: set[int] | None = None) -> list[Finding]:
    nr = cfg["instance_nr"]
    ports = [int(p.replace("NN", nr)) for p in cfg["ports"]]
    busy = sorted(set(ports) & (listening if listening is not None else listening_ports()))
    if busy:
        return [
            Finding(
                "ports",
                Severity.CRITICAL,
                f"Ports needed for instance {nr} already in use: {busy}",
                "Choose another instance number or stop the conflicting service (ss -ltnp).",
                data={"busy": busy},
            )
        ]
    return [Finding("ports", Severity.OK, f"All SAP ports for instance {nr} are free: {ports}")]


def check_time_sync() -> list[Finding]:
    if shutil.which("timedatectl"):
        r = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True)
        if r.stdout.strip() == "yes":
            return [Finding("time_sync", Severity.OK, "System clock is NTP-synchronised")]
        if r.returncode == 0:
            return [
                Finding(
                    "time_sync",
                    Severity.WARNING,
                    "System clock is NOT NTP-synchronised",
                    "Enable chronyd; all hosts of an SAP system must share the same time.",
                )
            ]
    return [Finding("time_sync", Severity.UNKNOWN, "Cannot determine NTP status (no systemd/timedatectl)")]


def run(cfg: Config | None = None) -> list[Finding]:
    if not sys.platform.startswith("linux"):
        return [
            Finding(
                "platform",
                Severity.UNKNOWN,
                f"Linux preflight cannot run on {sys.platform}",
                "Use windows/Test-SapPreflight.ps1 on Windows hosts.",
            )
        ]
    cfg = cfg or load_config()
    meminfo = read_meminfo()
    findings: list[Finding] = []
    findings += check_os(read_os_release(), cfg)
    findings += check_cpu_ram(meminfo, cfg)
    findings += check_swap(meminfo, cfg)
    findings += check_sysctl(cfg)
    findings += check_limits(cfg)
    findings += check_uuidd()
    findings += check_hostname(cfg)
    findings += check_filesystems(cfg)
    findings += check_ports(cfg)
    findings += check_time_sync()
    findings.append(
        Finding(
            "kernel",
            Severity.OK,
            f"Kernel {platform.release()} ({platform.machine()})",
            data={"kernel": platform.release(), "arch": platform.machine()},
        )
    )
    return findings
