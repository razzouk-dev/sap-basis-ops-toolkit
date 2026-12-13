# Mitwirken

## Entwicklungsumgebung

```bash
python3 -m venv .venv && source .venv/bin/activate
make install      # Paket + Entwicklungswerkzeuge + pre-commit-Hook
make check        # ruff, mypy, pytest mit Coverage
```

PowerShell-Tests (Pester 5):

```powershell
Install-Module Pester -MinimumVersion 5.5.0 -Scope CurrentUser
Invoke-Pester -Path tests/powershell -Output Detailed
```

## Neue Triage-Regel hinzufügen

1. Eintrag in `RULES` in `src/sapbasis/triage.py` (spezifische Regeln vor allgemeinen)
2. Beispielzeile in `examples/workdir_incident/` oder als Test-Datei in `tests/`
3. Test in `tests/test_preflight_triage.py`
4. Wenn möglich SAP Note / KBA als `reference` angeben

## Neuer Preflight-Check

1. Funktion `check_<name>(cfg) -> list[Finding]` in `preflight_linux.py`, reine Logik von I/O trennen
2. Sollwert in `src/sapbasis/linux_preflight.yaml` mit Note-Verweis
3. In `run()` registrieren, Test schreiben

## Regeln

- Keine Kundendaten (Hostnamen, IPs, Benutzer, Mandanten) in Fixtures, Beispielen oder Issues
- Commit-Nachrichten im Imperativ, z. B. `Add triage rule for enqueue replication`
- CI muss grün sein, bevor gemergt wird
