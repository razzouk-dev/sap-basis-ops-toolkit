"""Tests for file readers of the preflight and the exporter HTTP endpoint."""

import threading
from pathlib import Path

import requests

from sapbasis import preflight_linux as pf
from sapbasis.exporter import load_targets, make_server
from sapbasis.findings import Severity

from .mock_sapstartsrv import start_background

CFG = pf.load_config()


def test_read_os_release(tmp_path: Path) -> None:
    f = tmp_path / "os-release"
    f.write_text('NAME="SLES"\nID="sles_sap"\nVERSION_ID="15.6"\nPRETTY_NAME="SUSE Linux Enterprise Server 15 SP6"\n')
    data = pf.read_os_release(str(f))
    assert data["ID"] == "sles_sap"
    assert pf.check_os(data, CFG)[0].severity is Severity.OK


def test_read_meminfo_and_sizing(tmp_path: Path) -> None:
    f = tmp_path / "meminfo"
    f.write_text("MemTotal:       65808852 kB\nSwapTotal:      67108860 kB\n")
    mem = pf.read_meminfo(str(f))
    assert mem["MemTotal"] == 65808852
    cpu, ram = pf.check_cpu_ram(mem, CFG, cpu_count=8)
    assert cpu.severity is Severity.OK and ram.severity is Severity.OK
    swap = pf.check_swap(mem, CFG)[0]
    # 65808852 kB = 62.8 GB RAM -> table row "below 64 GB" recommends 64 GB swap
    assert swap.data["recommended_gb"] == 64
    assert swap.severity is Severity.OK


def test_swap_too_small() -> None:
    mem = {"MemTotal": 16 * 1024 * 1024, "SwapTotal": 2 * 1024 * 1024}
    f = pf.check_swap(mem, CFG)[0]
    assert f.severity is Severity.WARNING and f.data["recommended_gb"] == 32


def test_filesystems_and_unreadable_sysctl(tmp_path: Path) -> None:
    cfg = {**CFG, "filesystems": {str(tmp_path): {"min_free_gb": 0}, str(tmp_path / "missing"): {"min_free_gb": 10**9}}}
    res = pf.check_filesystems(cfg)
    assert res[0].severity is Severity.OK
    assert res[1].severity is Severity.WARNING and "does not exist yet" in res[1].message
    assert pf.check_sysctl(CFG, lambda _k: None)[0].severity is Severity.UNKNOWN


def test_limits_missing_and_too_low(tmp_path: Path) -> None:
    d = tmp_path / "limits.d"
    d.mkdir()
    assert pf.check_limits(CFG, str(d), str(tmp_path / "x"))[0].severity is Severity.WARNING
    (d / "99-sap.conf").write_text("@sapsys hard nofile 1024\n")
    assert pf.check_limits(CFG, str(d), str(tmp_path / "x"))[0].severity is Severity.WARNING


def test_exporter_http_endpoint(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sap = start_background(0, "busy")
    cfg = tmp_path / "targets.yml"
    cfg.write_text(
        f"targets:\n  - {{name: LAB, host: 127.0.0.1, port: {sap.server_address[1]}, user: a4hadm, password_env: LAB_PW}}\n"
    )
    monkeypatch.setenv("LAB_PW", "secret")
    assert load_targets(cfg)[0][1].password == "secret"

    srv = make_server(cfg, port=0, bind="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert requests.get(f"{base}/healthz", timeout=5).text == "ok\n"
        r = requests.get(f"{base}/metrics", timeout=5)
        assert r.status_code == 200 and 'sap_up{instance="LAB"} 1' in r.text
        assert requests.get(f"{base}/other", timeout=5).status_code == 404
    finally:
        srv.shutdown()
        srv.server_close()
        sap.shutdown()
        sap.server_close()
