from pathlib import Path

from sapbasis import healthcheck as hc
from sapbasis.findings import Severity, overall
from sapbasis.sapcontrol import items, parse_response

FX = Path(__file__).parent / "fixtures"


def data(name, container):
    return items(parse_response("X", 200, (FX / name).read_bytes()), container)


def test_processes_green():
    f = hc.evaluate_processes(data("GetProcessList_ok.xml", "process"))
    assert overall(f) is Severity.OK


def test_processes_degraded():
    f = hc.evaluate_processes(data("GetProcessList_degraded.xml", "process"))
    assert overall(f) is Severity.CRITICAL
    msgs = " ".join(x.message for x in f)
    assert "icman" in msgs and "disp+work" in msgs


def test_empty_process_list_is_critical():
    assert overall(hc.evaluate_processes([])) is Severity.CRITICAL


def test_wp_ok():
    f = hc.evaluate_workprocesses(data("ABAPGetWPTable_ok.xml", "workprocess"))
    assert overall(f) is Severity.OK
    assert "1/4 dialog" in f[0].message


def test_wp_busy_detects_problems():
    f = hc.evaluate_workprocesses(data("ABAPGetWPTable_busy.xml", "workprocess"))
    checks = {x.check for x in f}
    assert {"long_runner", "wp_hold", "wp_errors"} <= checks
    assert overall(f) is Severity.CRITICAL  # 100% DIA busy + BTC > 1h
    long = [x for x in f if x.check == "long_runner"]
    assert any("ZFI_OPEN_ITEMS_REPORT" in x.message and "BSEG" in x.message for x in long)


def test_thresholds_override():
    wps = data("ABAPGetWPTable_ok.xml", "workprocess")
    f = hc.evaluate_workprocesses(wps, {"dia_busy_warn_pct": 20, "dia_busy_crit_pct": 99})
    assert f[0].severity is Severity.WARNING


def test_queue_backlog():
    f = hc.evaluate_queues(data("GetQueueStatistic_backlog.xml", "queue"))
    assert len(f) == 1 and f[0].severity is Severity.WARNING and "ABAP/DIA" in f[0].message


def test_instances_ok():
    f = hc.evaluate_instances(data("GetSystemInstanceList_ok.xml", "instance"))
    assert overall(f) is Severity.OK
