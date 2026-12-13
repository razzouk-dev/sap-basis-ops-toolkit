"""End-to-end: CLI and exporter against the mock sapstartsrv over real HTTP.

The mock binds to port 0, so the OS assigns a free port. This avoids clashes
with reserved port ranges (e.g. Hyper-V exclusions on Windows runners).
"""

from collections.abc import Iterator

import pytest

from sapbasis.cli import main
from sapbasis.exporter import collect, render_metrics
from sapbasis.sapcontrol import SapControlClient

from .mock_sapstartsrv import start_background


@pytest.fixture
def busy_port() -> Iterator[int]:
    srv = start_background(0, "busy")
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def ok_port() -> Iterator[int]:
    srv = start_background(0, "ok")
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_cli_health_busy_is_critical(busy_port: int, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["health", "--host", "127.0.0.1", "--port", str(busy_port)])
    out = capsys.readouterr().out
    assert rc == 2
    assert "icman" in out and "ZFI_OPEN_ITEMS_REPORT" in out


def test_cli_health_ok_scenario(ok_port: int, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["health", "--host", "127.0.0.1", "--port", str(ok_port), "-f", "json"])
    out = capsys.readouterr().out
    # ok scenario has no GetQueueStatistic -> SOAP fault -> UNKNOWN for queues only
    assert rc == 3
    assert '"overall": "UNKNOWN"' in out
    assert "CRITICAL" not in out


def test_cli_health_unreachable(capsys: pytest.CaptureFixture[str]) -> None:
    srv = start_background(0, "ok")
    port = srv.server_address[1]
    srv.shutdown()
    srv.server_close()  # port is now closed
    rc = main(["health", "--host", "127.0.0.1", "--port", str(port), "--timeout", "2"])
    assert rc == 2
    assert "cannot reach" in capsys.readouterr().out


def test_cli_capture(busy_port: int, tmp_path, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    rc = main(["capture", "--host", "127.0.0.1", "--port", str(busy_port), "--out", str(tmp_path)])
    assert rc == 1  # mock does not implement GetVersionInfo / GetInstanceProperties
    assert (tmp_path / "GetProcessList.xml").read_bytes().startswith(b"<?xml")


def test_exporter_metrics(busy_port: int) -> None:
    text = "\n".join(collect("A4H_D00", SapControlClient("127.0.0.1", port=busy_port)))
    assert 'sap_up{instance="A4H_D00"} 1' in text
    assert 'sap_process_state{instance="A4H_D00",process="icman"} 3' in text
    assert 'sap_dispatcher_queue_now{instance="A4H_D00",queue="ABAP/DIA"} 23' in text
    assert 'sap_workprocesses{instance="A4H_D00",type="DIA",status="Run"} 3' in text


def test_exporter_down() -> None:
    srv = start_background(0, "ok")
    port = srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    text = render_metrics([("X", SapControlClient("127.0.0.1", port=port, timeout=2))])
    assert "# TYPE sap_up gauge" in text
    assert 'sap_up{instance="X"} 0' in text
