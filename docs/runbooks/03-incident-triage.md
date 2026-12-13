# Runbook 03 – Incident-Analyse im 2nd/3rd-Level-Support

Strukturierter Ablauf für Tickets wie *„System langsam“, „System nicht erreichbar“, „Dumps“*.

## 1. Erstaufnahme (5 Minuten)

| Frage | Warum |
|---|---|
| Welches System / Mandant / Instanz? | SID + Instanznummer bestimmen Ports und Pfade |
| Seit wann? Alle Benutzer oder nur einige? | Eingrenzung: global (DB, Netz) vs. lokal (Programm, Berechtigung) |
| Was wurde zuletzt geändert? | Transporte (STMS), Kernel-Patch, OS-Patch, Zertifikate |
| Business-Auswirkung? | Priorität (P1–P4) und Eskalation |

## 2. Automatische Erstdiagnose mit dem Toolkit

```bash
# Läuft die Instanz? Workprozesse, Queues
python3 -m sapbasis health --host <host> --nr <NN> --user <sid>adm --ask-password

# Was steht in den Traces?
python3 -m sapbasis triage /usr/sap/<SID>/D<NN>/work -f md   # Markdown direkt ins Ticket
```

Der Exit-Code (0/1/2) und der Markdown-Report gehen als erste Analyse ins Ticket.

## 3. Entscheidungsbaum

```
sapstartsrv nicht erreichbar ───► Host/OS prüfen (ping, ssh, df -h, dmesg), sapstartsrv starten
        │
Prozess nicht GREEN ────────────► dev_disp / dev_icm / dev_ms lesen ─► Ursache beheben ─► Neustart
        │
DIA-WPs > 90 % belegt ──────────► SM50/SM66: Langläufer? SM12: Sperren? SM13: Verbuchung?
        │                          DB-Last (ST04 / HANA-Cockpit)?
Queue-Rückstau ─────────────────► wie oben + Anzahl Benutzer (SM04), RFC-Last (SMGW)
        │
Triage: db_connect ─────────────► DB-Status, hdbuserstore LIST, Netz zur DB
Triage: memory ─────────────────► ST22-Dump analysieren, ST02, Programm des Verursachers
Triage: sigsegv ────────────────► C-Stack sichern, Kernel-Patch-Level, SAP Notes suchen
Triage: ssl ────────────────────► STRUST, Zertifikat erneuern
```

## 4. Eskalation an SAP (3rd Level)

Bei Kernel-Abstürzen, Datenbankfehlern ohne erkennbare Ursache oder Produktfehlern:
- Incident in *SAP for Me* mit passender Komponente (z. B. `BC-CST-DP`, `BC-CST-STS`, `HAN-DB`)
- Anhänge: relevante `dev_w*`, `dev_disp`, `sapstart.log`, Ausgabe von `disp+work -v`, Triage-Report
- Remote-Verbindung (*SAP Router / Service Connection*) vorbereiten

## 5. Abschluss

- Root Cause, Workaround und dauerhafte Lösung im Ticket dokumentieren
- Wiederkehrende Muster als neue Regel in `sapbasis/triage.py` (`RULES`) ergänzen → Wissen wird Code
- Monitoring-Lücke? → Alert in `monitoring/alerts.yml` ergänzen

## Ticket-Vorlage

```
Betroffen:     <SID> / Instanz <NN> / Host <host>
Beginn:        <Datum Uhrzeit>   Ende: <Datum Uhrzeit>
Symptom:       ...
Erstdiagnose:  sapbasis health = <OK/WARN/CRIT>, triage = <Top-Treffer>
Ursache:       ...
Maßnahme:      ...
Prävention:    ...
```
