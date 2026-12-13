"""Render findings as console text, JSON, Markdown (tickets) or HTML (customer reports)."""

from __future__ import annotations

import html
import json
import platform
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from . import __version__
from .findings import Finding, Severity, overall

FORMATS = ("text", "json", "md", "html")

_LABEL = {Severity.OK: "OK  ", Severity.WARNING: "WARN", Severity.CRITICAL: "CRIT", Severity.UNKNOWN: "UNKN"}
_COLOR = {Severity.OK: "#1a7f37", Severity.WARNING: "#9a6700", Severity.CRITICAL: "#cf222e", Severity.UNKNOWN: "#57606a"}
_ORDER = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.UNKNOWN: 2, Severity.OK: 3}


def _sorted(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: _ORDER[f.severity])  # stable: keeps check order


def _meta(title: str) -> dict[str, str]:
    return {
        "title": title,
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "collector_host": platform.node(),
        "tool_version": __version__,
    }


def _samples(f: Finding) -> list[str]:
    s = f.data.get("samples", [])
    return [str(x) for x in s] if isinstance(s, list) else []


def to_text(findings: list[Finding], title: str) -> str:
    lines = [f"== {title} ==  overall: {overall(findings).name}"]
    for f in _sorted(findings):
        lines.append(f"[{_LABEL[f.severity]}] {f.check:<22} {f.message}")
        if f.severity is not Severity.OK:
            if f.recommendation:
                lines.append(f"       -> {f.recommendation}")
            if f.reference:
                lines.append(f"       ref: {f.reference}")
        lines.extend(f"       | {s}" for s in _samples(f)[:3])
    return "\n".join(lines)


def to_json(findings: list[Finding], title: str, raw: dict[str, Any] | None = None) -> str:
    doc = {**_meta(title), "overall": overall(findings).name, "findings": [f.to_dict() for f in findings], "raw": raw or {}}
    return json.dumps(doc, indent=2, ensure_ascii=False)


def _md(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def to_markdown(findings: list[Finding], title: str) -> str:
    m = _meta(title)
    out = [
        f"# {title}",
        "",
        f"*Generated {m['generated']} on `{m['collector_host']}` with sapbasis {m['tool_version']}"
        f" - overall status: **{overall(findings).name}***",
        "",
        "| Status | Check | Finding | Recommendation | Reference |",
        "|---|---|---|---|---|",
    ]
    for f in _sorted(findings):
        out.append(f"| {f.severity.name} | {_md(f.check)} | {_md(f.message)} | {_md(f.recommendation)} | {_md(f.reference)} |")
    return "\n".join(out) + "\n"


_CSS = """
body{font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;background:#f6f8fa;color:#1f2328}
header{background:#0b3954;color:#fff;padding:24px 32px}h1{margin:0;font-size:22px}.sub{opacity:.85}
main{padding:24px 32px;max-width:1300px}.tiles{display:flex;gap:12px;margin-bottom:20px;flex-wrap:wrap}
.t{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:12px 20px;min-width:110px}
.t b{display:block;font-size:26px}.t span{color:#57606a}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #d0d7de}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #eaeef2;vertical-align:top}th{background:#f0f3f6}
.b{color:#fff;border-radius:4px;padding:2px 8px;font-size:12px;font-weight:600}
pre{background:#f6f8fa;padding:6px;font-size:12px;white-space:pre-wrap;margin:6px 0 0}
footer{color:#57606a;font-size:12px;padding:0 32px 24px}
"""


def to_html(findings: list[Finding], title: str) -> str:
    m = _meta(title)
    e = html.escape
    counts = {s: sum(1 for f in findings if f.severity is s) for s in Severity}
    rows = []
    for f in _sorted(findings):
        samples = _samples(f)
        pre = f"<pre>{e(chr(10).join(samples))}</pre>" if samples else ""
        rows.append(
            f"<tr><td><span class='b' style='background:{_COLOR[f.severity]}'>{f.severity.name}</span></td>"
            f"<td><code>{e(f.check)}</code></td><td>{e(f.message)}{pre}</td>"
            f"<td>{e(f.recommendation)}</td><td>{e(f.reference)}</td></tr>"
        )
    tiles = "".join(f"<div class='t'><b style='color:{_COLOR[s]}'>{counts[s]}</b><span>{s.name}</span></div>" for s in _ORDER)
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{e(title)}</title><style>{_CSS}</style></head><body>"
        f"<header><h1>{e(title)}</h1><div class='sub'>Overall: <b>{overall(findings).name}</b>"
        f" &middot; generated {m['generated']} on {e(m['collector_host'])}</div></header>"
        f"<main><div class='tiles'>{tiles}</div><table><thead><tr><th>Status</th><th>Check</th>"
        "<th>Finding</th><th>Recommendation</th><th>Reference</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></main>"
        f"<footer>sap-basis-ops-toolkit {m['tool_version']}</footer></body></html>"
    )


def render(findings: list[Finding], fmt: str, title: str, raw: dict[str, Any] | None = None) -> str:
    renderers: dict[str, Callable[[], str]] = {
        "text": lambda: to_text(findings, title),
        "json": lambda: to_json(findings, title, raw),
        "md": lambda: to_markdown(findings, title),
        "html": lambda: to_html(findings, title),
    }
    if fmt not in renderers:
        raise ValueError(f"unknown format {fmt!r}, choose one of {FORMATS}")
    return renderers[fmt]()
