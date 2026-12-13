"""Common result model used by every check in the toolkit.

Severities follow the Nagios/Icinga plugin convention, so the exit code of
each CLI command can be consumed directly by a monitoring system:
``0 = OK, 1 = WARNING, 2 = CRITICAL, 3 = UNKNOWN``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import IntEnum
from typing import Any


class Severity(IntEnum):
    OK = 0
    WARNING = 1
    CRITICAL = 2
    UNKNOWN = 3


@dataclass
class Finding:
    check: str
    severity: Severity
    message: str
    recommendation: str = ""
    reference: str = ""  # SAP Note / KBA / documentation pointer
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.name
        return d


def overall(findings: list[Finding]) -> Severity:
    """Worst severity wins; UNKNOWN only counts if nothing is WARNING or worse."""
    sev = {f.severity for f in findings}
    for s in (Severity.CRITICAL, Severity.WARNING, Severity.UNKNOWN):
        if s in sev:
            return s
    return Severity.OK


def to_int(value: object) -> int:
    """Parse integers from SAPControl fields, which may be empty strings."""
    try:
        return int(str(value).strip() or 0)
    except ValueError:
        return 0
