# Changelog

Alle wichtigen Änderungen an diesem Projekt. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionierung nach [SemVer](https://semver.org/lang/de/).

## [1.1.0] – 2026-12-13

### Hinzugefügt
- `--port` für `health`, `capture` und PowerShell (`-Port`): Zugriff über SSH-Tunnel oder Docker-Portmapping
- `-v/-vv` Logging, `/healthz` im Exporter
- Pester-5-Tests für beide PowerShell-Skripte, PSScriptAnalyzer-Settings
- Grafana-Dashboard und Provisioning für den Monitoring-Stack
- Strikte Typprüfung (mypy `--strict`), Coverage-Gate 80 %, shellcheck
- Dependabot, pre-commit, Makefile, Issue- und PR-Vorlagen, CONTRIBUTING, SECURITY

### Geändert
- `src/`-Layout; Sollwerte (`linux_preflight.yaml`) liegen jetzt im Paket
- Mindestversion Python 3.10 (3.9 ist End-of-Life)
- CI: getrennte Jobs für Lint, Tests (Linux + Windows × Python 3.10/3.13), PowerShell, Ansible, Reports; `fail-fast` deaktiviert
- PowerShell: jede Prüfung isoliert (Fehler → UNKNOWN statt Abbruch), nur ASCII, PowerShell-7-kompatible Basic-Auth, HTTPS-Option
- Tests nutzen freie Ports vom Betriebssystem (keine Konflikte mit reservierten Portbereichen unter Windows)

### Behoben
- SOAP-Parameter werden XML-escaped
- Sortierung der Reports: CRITICAL → WARNING → UNKNOWN → OK
- Linux-Preflight auf Nicht-Linux-Systemen meldet UNKNOWN statt abzustürzen
- Konsolen-Ausgabe unter Windows bricht nicht mehr an Sonderzeichen ab

## [1.0.0] – 2026-12-13

### Hinzugefügt
- Erste Version: Linux-Preflight, Health-Check über SAPControl, Triage, Capture, Prometheus-Exporter, Windows-Skripte, Ansible-Playbooks, Docker-Lab, Runbooks
