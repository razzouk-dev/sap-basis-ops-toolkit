from pathlib import Path

import pytest

from sapbasis.sapcontrol import SapControlClient, SapControlError, items, parse_response

FX = Path(__file__).parent / "fixtures"


def load(name, method="X", status=200):
    return parse_response(method, status, (FX / name).read_bytes())


def test_port_calculation():
    assert SapControlClient("h", "00").effective_port == 50013
    assert SapControlClient("h", "01").effective_port == 50113
    assert SapControlClient("h", "12", https=True).effective_port == 51214
    assert SapControlClient("h", "00").url == "http://h:50013/SAPControl"
    assert SapControlClient("h", "00", port=12345).url == "http://h:12345/SAPControl"
    with pytest.raises(ValueError):
        _ = SapControlClient("h", "100").effective_port


def test_parse_process_list():
    procs = items(load("GetProcessList_ok.xml"), "process")
    assert [p["name"] for p in procs] == ["disp+work", "igswd_mt", "gwrd", "icman"]
    assert all(p["dispstatus"] == "SAPControl-GREEN" for p in procs)


def test_parse_wp_table():
    wps = items(load("ABAPGetWPTable_busy.xml"), "workprocess")
    assert len(wps) == 8
    assert wps[0]["Program"] == "ZFI_OPEN_ITEMS_REPORT"
    assert wps[0]["Time"] == "4210"


def test_soap_fault_raises():
    with pytest.raises(SapControlError, match="Invalid Credentials"):
        load("Fault_permission.xml", "ABAPGetWPTable", 500)


def test_http_401():
    with pytest.raises(SapControlError, match="protected"):
        parse_response("ABAPGetWPTable", 401, b"")


def test_client_call_with_fake_session():
    class Resp:
        status_code = 200
        content = (FX / "GetProcessList_ok.xml").read_bytes()

    class Session:
        def post(self, url, **kw):
            self.url, self.kw = url, kw
            return Resp()

    s = Session()
    c = SapControlClient("vhcala4hci", "00", user="a4hadm", password="x", session=s)
    assert len(c.get_process_list()) == 4
    assert s.url == "http://vhcala4hci:50013/SAPControl"
    assert b"<ns1:GetProcessList" in s.kw["data"]
    assert s.kw["auth"] == ("a4hadm", "x")
    assert c.last_raw.startswith(b"<?xml")


def test_parameters_are_xml_escaped():
    class Resp:
        status_code = 200
        content = (FX / "GetProcessList_ok.xml").read_bytes()

    class Session:
        def post(self, url, **kw):
            self.kw = kw
            return Resp()

    s = Session()
    SapControlClient("h", session=s).call("X", value="<a&b>")
    assert b"<value>&lt;a&amp;b&gt;</value>" in s.kw["data"]


def test_non_xml_response():
    with pytest.raises(SapControlError, match="not XML"):
        parse_response("X", 502, b"<html>bad gateway")
