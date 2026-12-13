from pathlib import Path

from sapbasis import preflight_linux as pf
from sapbasis import triage
from sapbasis.findings import Severity
from sapbasis.report import render

ROOT = Path(__file__).parent.parent
CFG = pf.load_config()


def test_swap_table():
    assert pf.recommended_swap_gb(16, CFG["swap_table"]) == 32
    assert pf.recommended_swap_gb(48, CFG["swap_table"]) == 64
    assert pf.recommended_swap_gb(200, CFG["swap_table"]) == 128


def test_sysctl_compare():
    values = {
        "vm.max_map_count": "65530",
        "kernel.shmmni": "32768",
        "kernel.sem": "32000\t1024000000\t500\t32000",
        "kernel.shmall": "1152921504606846720",
        "kernel.shmmax": "18446744073692774399",
    }
    f = {x.message.split(" =")[0]: x.severity for x in pf.check_sysctl(CFG, values.get)}
    assert f["vm.max_map_count"] is Severity.WARNING
    assert f["kernel.sem"] is Severity.OK
    assert f["kernel.shmmni"] is Severity.OK


def test_hostname_rules():
    assert pf.check_hostname(CFG, "vhcala4hci")[0].severity is Severity.OK
    assert pf.check_hostname(CFG, "very-long-hostname01")[0].severity is Severity.CRITICAL
    assert pf.check_hostname(CFG, "1sap")[0].severity is Severity.CRITICAL


def test_ports_conflict():
    f = pf.check_ports(CFG, listening={3200, 22})
    assert f[0].severity is Severity.CRITICAL and 3200 in f[0].data["busy"]
    assert pf.check_ports(CFG, listening={22})[0].severity is Severity.OK


def test_os_detection():
    assert pf.check_os({"ID": "sles", "PRETTY_NAME": "SLES 15 SP6"}, CFG)[0].severity is Severity.OK
    assert pf.check_os({"ID": "ubuntu"}, CFG)[0].severity is Severity.WARNING


def test_limits(tmp_path):
    d = tmp_path / "limits.d"
    d.mkdir()
    (d / "99-sap.conf").write_text("@sapsys hard nofile 1048576\n@sapsys soft nofile 1048576\n")
    f = pf.check_limits(CFG, str(d), str(tmp_path / "none.conf"))
    assert f[0].severity is Severity.OK


def test_triage_example_workdir():
    f = triage.run(ROOT / "examples" / "workdir_incident")
    ids = [x.check for x in f]
    assert ids[0] == "triage:db_connect"  # highest priority rule first
    for expected in ("triage:sigsegv", "triage:dead_wp", "triage:memory", "triage:network", "triage:ssl", "availability"):
        assert expected in ids
    avail = next(x for x in f if x.check == "availability")
    assert avail.data["outages"][0]["minutes"] == 30.6
    assert 99 < avail.data["availability_pct"] < 100


def test_reports_render():
    f = triage.run(ROOT / "examples" / "workdir_incident")
    for fmt in ("text", "json", "md", "html"):
        out = render(f, fmt, "Test")
        assert "db_connect" in out


def test_triage_missing_dir(tmp_path):
    f = triage.run(tmp_path / "nope")
    assert f[0].severity is Severity.UNKNOWN


def test_triage_clean_dir(tmp_path):
    (tmp_path / "dev_w0").write_text("M  all good\n", encoding="utf-8")
    f = triage.run(tmp_path)
    assert f[0].severity is Severity.OK


def test_render_unknown_format():
    import pytest

    with pytest.raises(ValueError):
        render([], "pdf", "x")


def test_preflight_on_non_linux(monkeypatch):
    monkeypatch.setattr(pf.sys, "platform", "win32")
    f = pf.run(CFG)
    assert f[0].severity is Severity.UNKNOWN
