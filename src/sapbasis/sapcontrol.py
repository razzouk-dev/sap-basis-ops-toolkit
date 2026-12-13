"""Minimal SOAP client for the SAP start service (sapstartsrv / SAPControl).

sapstartsrv exposes a SOAP web service on every SAP instance:

* HTTP  : port ``5<NN>13`` (NN = instance number, e.g. 50013 for instance 00)
* HTTPS : port ``5<NN>14``

This is the same interface used by ``sapcontrol -function ...``, the SAP MMC
and the Software Update Manager. Only the standard library XML parser plus
``requests`` is used, so the client also runs on hardened jump hosts.

Protected web methods (profile parameter ``service/protectedwebmethods``)
require HTTP basic authentication with ``<sid>adm`` or another OS user of the
``sapsys`` group.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

import requests

log = logging.getLogger(__name__)

SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
SAPCONTROL_NS = "urn:SAPControl"

_ENVELOPE = (
    '<?xml version="1.0" encoding="utf-8"?>'
    f'<SOAP-ENV:Envelope xmlns:SOAP-ENV="{SOAP_ENV}" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xmlns:xs="http://www.w3.org/2001/XMLSchema">'
    "<SOAP-ENV:Body>"
    '<ns1:{method} xmlns:ns1="' + SAPCONTROL_NS + '">{params}</ns1:{method}>'
    "</SOAP-ENV:Body></SOAP-ENV:Envelope>"
)

Row = dict[str, str]


class SapControlError(RuntimeError):
    """Transport error, HTTP error or SOAP fault returned by sapstartsrv."""


def default_port(instance_nr: str, https: bool = False) -> int:
    """Return the sapstartsrv port for an instance number (00-99)."""
    nr = int(instance_nr)
    if not 0 <= nr <= 99:
        raise ValueError(f"instance number must be 00-99, got {instance_nr!r}")
    return int(f"5{nr:02d}{14 if https else 13}")


@dataclass
class SapControlClient:
    """Client for one SAP instance.

    ``port`` overrides the port derived from the instance number, e.g. when
    sapstartsrv is reached through an SSH tunnel or a Docker port mapping.
    """

    host: str
    instance_nr: str = "00"
    user: str | None = None
    password: str | None = field(default=None, repr=False)
    https: bool = False
    verify_tls: bool | str = True
    timeout: float = 15.0
    port: int | None = None
    session: requests.Session = field(default_factory=requests.Session, repr=False)
    last_raw: bytes = field(default=b"", repr=False)

    @property
    def effective_port(self) -> int:
        return self.port if self.port else default_port(self.instance_nr, self.https)

    @property
    def url(self) -> str:
        scheme = "https" if self.https else "http"
        return f"{scheme}://{self.host}:{self.effective_port}/SAPControl"

    # ------------------------------------------------------------------ core
    def call(self, method: str, **params: object) -> ET.Element:
        """Call a SAPControl web method and return its ``<...Response>`` element."""
        body = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in params.items())
        payload = _ENVELOPE.format(method=method, params=body)
        auth = (self.user, self.password or "") if self.user else None
        log.debug("POST %s %s", self.url, method)
        try:
            resp = self.session.post(
                self.url,
                data=payload.encode("utf-8"),
                headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'},
                auth=auth,
                timeout=self.timeout,
                verify=self.verify_tls,
            )
        except requests.RequestException as exc:
            raise SapControlError(f"{method}: cannot reach {self.url}: {exc}") from exc
        self.last_raw = resp.content
        return parse_response(method, resp.status_code, resp.content)

    # ------------------------------------------------------- typed helpers
    def get_process_list(self) -> list[Row]:
        return items(self.call("GetProcessList"), "process")

    def get_system_instance_list(self) -> list[Row]:
        return items(self.call("GetSystemInstanceList", timeout=0), "instance")

    def abap_get_wp_table(self) -> list[Row]:
        return items(self.call("ABAPGetWPTable", activeOnly="false"), "workprocess")

    def get_queue_statistic(self) -> list[Row]:
        return items(self.call("GetQueueStatistic"), "queue")

    def get_version_info(self) -> list[Row]:
        return items(self.call("GetVersionInfo"), "version")


# ---------------------------------------------------------------- parsing


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_response(method: str, status: int, content: bytes) -> ET.Element:
    """Parse a raw SOAP response; raise :class:`SapControlError` on faults."""
    if status == 401:
        raise SapControlError(f"{method}: HTTP 401 - method is protected (service/protectedwebmethods); use <sid>adm credentials")
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise SapControlError(f"{method}: HTTP {status}, response is not XML") from exc

    body = next((el for el in root if _local(el.tag) == "Body"), None)
    if body is None or len(body) == 0:
        raise SapControlError(f"{method}: SOAP body missing")
    first = body[0]
    if _local(first.tag) == "Fault":
        text = " ".join(t.strip() for t in first.itertext() if t.strip())
        raise SapControlError(f"{method}: SOAP fault: {text}")
    if status >= 400:
        raise SapControlError(f"{method}: HTTP {status}")
    return first


def items(response: ET.Element, container: str) -> list[Row]:
    """Flatten ``<container><item><a>..</a></item>...</container>`` into dicts."""
    result: list[Row] = []
    for child in response:
        if _local(child.tag) != container:
            continue
        for item in child:
            result.append({_local(f.tag): (f.text or "").strip() for f in item})
    return result
