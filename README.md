# SAP Basis Ops Toolkit

[![CI](https://github.com/razzouk-dev/sap-basis-ops-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/razzouk-dev/sap-basis-ops-toolkit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%E2%80%93%203.13-blue)
![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows-lightgrey)
![Typed](https://img.shields.io/badge/mypy-strict-informational)
![Coverage](https://img.shields.io/badge/coverage-%E2%89%A580%25-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

Werkzeuge und Runbooks für den **technischen Betrieb von SAP-NetWeaver- und SAP-ABAP-Platform-Systemen** auf **Linux und Windows**, **On-Premise und in der Cloud**.

Das Projekt bildet die tägliche Arbeit einer SAP-Basis-Administration im **2nd- und 3rd-Level-Support** ab: Server für eine Installation vorbereiten, laufende Systeme überwachen, Störungen analysieren, Wartung und Upgrades planen und wiederkehrende Aufgaben automatisieren.

> **Hinweis:** Dies ist ein Lern- und Portfolio-Projekt. Getestet wird es gegen ein echtes SAP-System, die kostenlose **SAP ABAP Cloud Developer Trial** (AS ABAP auf SAP HANA, SID `A4H`) in Docker. Die Runbooks fassen Herstellerdokumentation und SAP Notes zusammen. Grenzwerte und Note-Nummern geben den Stand bei der Erstellung wieder und müssen vor einem Kundeneinsatz mit der aktuellen Note-Version abgeglichen werden.

---

## Inhaltsverzeichnis

1. [Funktionen im Überblick](#1-funktionen-im-überblick)
2. [Architektur](#2-architektur)
3. [Voraussetzungen](#3-voraussetzungen)
4. [Installation](#4-installation)
5. [Schnellstart in 2 Minuten](#5-schnellstart-in-2-minuten)
6. [Befehle im Detail](#6-befehle-im-detail)
7. [Windows-Werkzeuge (PowerShell)](#7-windows-werkzeuge-powershell)
8. [Automatisierung mit Ansible](#8-automatisierung-mit-ansible)
9. [Monitoring mit Prometheus und Grafana](#9-monitoring-mit-prometheus-und-grafana)
10. [Lab: echtes SAP-System in Docker](#10-lab-echtes-sap-system-in-docker)
11. [Runbooks](#11-runbooks)
12. [Konfiguration](#12-konfiguration)
13. [Qualitätssicherung: Tests und CI](#13-qualitätssicherung-tests-und-ci)
14. [Projektstruktur](#14-projektstruktur)
15. [Datenherkunft](#15-datenherkunft)
16. [Sicherheit](#16-sicherheit)
17. [Fehlerbehebung](#17-fehlerbehebung)
18. [Roadmap](#18-roadmap)
19. [Quellen und verwandte Projekte](#19-quellen-und-verwandte-projekte)
20. [Lizenz und Autor](#20-lizenz-und-autor)

---

## 1. Funktionen im Überblick

| Bereich | Werkzeug | Was es macht |
|---|---|---|
| **Installation vorbereiten (Linux)** | `sapbasis preflight` | Prüft Betriebssystem, CPU, RAM, Swap, Kernel-Parameter, Open-File-Limits, `uuidd`, Hostname, Namensauflösung, Plattenplatz, freie SAP-Ports und Zeitsynchronisation. Jede Prüfung nennt die zugrunde liegende SAP Note. |
| **Installation vorbereiten (Windows)** | `windows/Test-SapPreflight.ps1` | Prüft Windows-Server-Version, RAM, Auslagerungsdatei, Energieplan, Hostname, DNS, Laufwerk, Ports, Firewall-Regeln und Zeitdienst. |
| **Systemzustand prüfen** | `sapbasis health` | Fragt über die SAPControl-Schnittstelle (sapstartsrv, Port `5<NN>13`) Prozesse, alle Instanzen des Systems, die ABAP-Workprozesse (wie SM50) und die Dispatcher-Warteschlangen ab und bewertet sie. |
| **Störungen analysieren** | `sapbasis triage` | Durchsucht das Work-Verzeichnis einer Instanz (`dev_w*`, `dev_disp`, `dev_icm` …) nach bekannten Fehlermustern, sortiert nach Priorität, gibt konkrete nächste Schritte aus und berechnet die Verfügbarkeit aus `available.log`. |
| **Nachweise sammeln** | `sapbasis capture` | Speichert rohe XML-Antworten eines echten Systems, als Testdaten oder als Nachweis im Ticket. |
| **Dauerhaftes Monitoring** | `sapbasis exporter` | Prometheus-Metriken, fertige Alarmregeln und ein Grafana-Dashboard. |
| **Instanzstatus unter Windows** | `windows/Get-SapInstanceStatus.ps1` | PowerShell-Gegenstück zu `sapcontrol -function GetProcessList` für mehrere Server, optional mit Workprozessen und JSON-Ausgabe. |
| **Automatisierung** | `ansible/playbooks/*` | Linux für SAP vorbereiten, Gesamtsystem kontrolliert starten/stoppen, Checks auf vielen Hosts ausführen und Reports einsammeln. |
| **Wissen** | `docs/runbooks/*` | Kernel-Update, Systemkopie, Upgrade mit SUM, Migration mit DMO, Incident-Analyse, Betrieb in Azure/AWS/GCP. |

**Gemeinsame Eigenschaften aller Python-Befehle**

- Ausgabe als `text`, `json`, `md` (direkt ins Ticket) oder `html` (für Kundenberichte)
- Exit-Codes nach Nagios/Icinga-Konvention: `0` OK, `1` WARNING, `2` CRITICAL, `3` UNKNOWN. Jeder Befehl taugt damit als Monitoring-Check, als Ansible-Bedingung oder als CI-Gate.
- Nur zwei Laufzeit-Abhängigkeiten (`requests`, `PyYAML`), damit es auch auf abgesicherten Jump-Hosts läuft
- Vollständig typisiert (`mypy --strict`), Logging mit `-v` / `-vv`
- Für die meisten Prüfungen kein Root-Zugriff nötig

---

## 2. Architektur

```mermaid
flowchart LR
    subgraph Admin["Admin-Workstation / Jump-Host"]
        CLI["sapbasis CLI<br/>preflight · health · triage · capture"]
        EXP["sapbasis exporter<br/>:9680/metrics"]
        PS["PowerShell<br/>Test-SapPreflight · Get-SapInstanceStatus"]
        ANS["Ansible<br/>prepare · start/stop · checks"]
    end
    subgraph SAP["SAP-System (z. B. A4H)"]
        SS["sapstartsrv<br/>SOAP :5NN13 / :5NN14"]
        DW["disp+work · gwrd · icman"]
        WD[("/usr/sap/SID/DNN/work<br/>dev_* · available.log")]
        OS["Linux / Windows Host"]
    end
    CLI -- SOAP --> SS
    EXP -- SOAP --> SS
    PS -- SOAP --> SS
    SS --- DW
    CLI -- liest --> WD
    CLI -- prüft --> OS
    ANS -- SSH --> OS
    EXP --> PROM["Prometheus + Alerts"] --> GRAF["Grafana-Dashboard"]
```

**Warum SAPControl?** Der Dienst `sapstartsrv` läuft auf jeder SAP-Instanz, auch wenn die Instanz selbst gestoppt ist. Es ist dieselbe Schnittstelle, die `sapcontrol`, die SAP MMC und der Software Update Manager (SUM) verwenden. Das Toolkit braucht deshalb weder SAP GUI noch RFC-Bibliotheken noch einen Benutzer im SAP-Mandanten.

**Aufbau des Python-Pakets**

```
sapcontrol.py  ──►  healthcheck.py ──┐
(SOAP-Client)       (Bewertung)      │
                                     ├──► findings.py ──► report.py ──► text / json / md / html
preflight_linux.py ──────────────────┤    (Ergebnis-     (Ausgabe)
triage.py ───────────────────────────┘     modell)
exporter.py  ──►  Prometheus-Format
```

Die Bewertungsfunktionen sind reine Funktionen (Daten rein, Ergebnisse raus). Dadurch lassen sie sich ohne laufendes SAP-System testen.

---

## 3. Voraussetzungen

| Komponente | Version | Wofür |
|---|---|---|
| Python | 3.10 – 3.13 | alle `sapbasis`-Befehle |
| PowerShell | 5.1 oder 7.x | Windows-Skripte |
| Pester | 5.5 oder neuer | PowerShell-Tests (nur Entwicklung) |
| Ansible | 2.15 oder neuer (mit `ansible.posix`) | Playbooks |
| Docker / Docker Compose | aktuell | Lab-System, Monitoring-Stack |
| Netzwerk | TCP `5<NN>13` (HTTP) bzw. `5<NN>14` (HTTPS) zum SAP-Host | `health`, `capture`, `exporter` |

**Für das Lab-System (SAP ABAP Trial):** 4 CPU-Kerne, mindestens 16 GB RAM (32 GB empfohlen), ca. 150 GB freier Plattenplatz.

---

## 4. Installation

### Linux / macOS

```bash
git clone https://github.com/razzouk-dev/sap-basis-ops-toolkit.git
cd sap-basis-ops-toolkit
python3 -m venv .venv
source .venv/bin/activate
pip install -e .          # nur das Werkzeug
# oder für Entwicklung:
make install              # Werkzeug + ruff, mypy, pytest, pre-commit
sapbasis --version
```

### Windows

```powershell
git clone https://github.com/razzouk-dev/sap-basis-ops-toolkit.git
cd sap-basis-ops-toolkit
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
sapbasis --version
```

### Auf einem Kundensystem ohne Git

```bash
pip install --user "git+https://github.com/razzouk-dev/sap-basis-ops-toolkit.git"
sapbasis preflight
```

---

## 5. Schnellstart in 2 Minuten

```bash
# 1. Alle Prüfungen, die auch die CI ausführt
make check

# 2. Den eigenen Linux-Rechner als SAP-Host prüfen (echte Daten)
sapbasis preflight

# 3. Ein Beispiel-Incident analysieren
sapbasis triage examples/workdir_incident

# 4. Health-Check gegen einen simulierten sapstartsrv
make demo
```

---

## 6. Befehle im Detail

### 6.1 `preflight`: Linux vor der SAP-Installation prüfen

```bash
sapbasis preflight [--nr NN] [-c eigene_werte.yaml] [-f text|json|md|html] [-o datei]
```

| Prüfung | Grundlage | Bei Abweichung |
|---|---|---|
| Distribution (SLES, SLES for SAP, RHEL) | SAP Note 2369910 | WARNING |
| CPU-Kerne, RAM | Konfiguration | WARNING |
| Swap-Größe abhängig vom RAM | SAP Note 1597355 | WARNING |
| `vm.max_map_count`, `kernel.sem`, `kernel.shm*` | SAP Notes 2578899 / 2772999 / 3108316 | WARNING |
| `nofile`-Limit für Gruppe `sapsys` | SAP Notes 2772999 / 3108316 | WARNING |
| `uuidd` läuft | SAP Note 1391070 | CRITICAL |
| Hostname max. 13 Zeichen, erlaubte Zeichen | SAP Note 611361 | CRITICAL |
| Hostname zeigt nicht auf `127.x` | SAP Note 611361 | WARNING |
| Freier Platz in `/usr/sap`, `/sapmnt`, `/tmp` | Konfiguration | WARNING |
| Ports `32NN`, `33NN`, `36NN`, `5NN13`, `5NN14`, `80NN`, `443NN` frei | SAP-Portbelegung | CRITICAL |
| NTP-Synchronisation | Betriebsanforderung | WARNING |

**Echte Ausgabe** auf einem Ubuntu-24.04-Rechner (gekürzt). Das Ergebnis stimmt: Ubuntu ist für produktive SAP-Systeme nicht freigegeben, und der Rechner ist nicht vorbereitet.

```
== SAP Linux Preflight ==  overall: CRITICAL
[CRIT] uuidd                  uuidd is not running - SAP GUID generation would be unsafe
       -> Install package 'uuidd' and run 'systemctl enable --now uuidd.socket'.
       ref: SAP Note 1391070
[WARN] os                     Ubuntu 24.04.5 LTS (ID=ubuntu) is not SLES/SLES for SAP/RHEL - not supported for productive SAP
[WARN] swap                   Swap 0.0 GB, recommended 15.7 GB for 7.8 GB RAM
       ref: SAP Note 1597355
[WARN] sysctl                 vm.max_map_count = 65530 (minimum 2147483647)
[WARN] sysctl                 kernel.shmmni = 4096 (minimum 32768)
[WARN] limits                 No 'nofile' limit for @sapsys configured
[OK  ] sysctl                 kernel.sem = 32000 1024000000 500 32000 (minimum 1250 256000 100 8192)
[OK  ] ports                  All SAP ports for instance 00 are free: [3200, 3300, 3600, 50013, 50014, 8000, 44300]
```

Vollständiger Report: [`docs/sample-reports/preflight_real_ubuntu_sandbox.md`](docs/sample-reports/preflight_real_ubuntu_sandbox.md). Die fehlenden Einstellungen setzt das Playbook [`linux_prepare_sap.yml`](ansible/playbooks/linux_prepare_sap.yml) mit denselben Werten.

---

### 6.2 `health`: laufende SAP-Instanz prüfen

```bash
sapbasis health --host <host> --nr <NN> [--port P] [--user <sid>adm] [--ask-password] [--https] [--insecure] [--timeout 15]
```

Das Passwort kommt aus der Umgebungsvariable `SAPCONTROL_PASSWORD` oder interaktiv über `--ask-password`, nie über die Kommandozeile. `--port` überschreibt den aus der Instanznummer berechneten Port, z. B. bei einem SSH-Tunnel (`ssh -L 15013:saphost:50013 jump`).

| Abfrage (SAPControl) | Entspricht | Bewertung |
|---|---|---|
| `GetProcessList` | `sapcontrol -function GetProcessList` | Prozess nicht GREEN → WARNING (gelb) bzw. CRITICAL (rot/grau) |
| `GetSystemInstanceList` | SM51 | Jede Instanz nicht GREEN |
| `ABAPGetWPTable` | SM50 | Auslastung der Dialog-WPs (70 % / 90 %), Langläufer (10 / 60 min), HOLD mit Grund, abgestürzte WPs, fehlende WP-Typen |
| `GetQueueStatistic` | `dpmon` | Wartende Anfragen in der Dispatcher-Queue (10 / 50) |

**Beispielausgabe** (Szenario „busy“ des Mock-Servers):

```
== SAP Health Check 127.0.0.1:50013 (instance 00) ==  overall: CRITICAL
[CRIT] processes              Process icman (ICM) is Stopped
       -> Check work directory trace dev_icm and sapstart.log; restart only after root cause is known.
[CRIT] workprocesses          4/4 dialog work processes busy (100%)
       -> Analyse SM50/SM66 for long runners and locks (SM12), check users in SM04; ...
[CRIT] long_runner            WP 0 (DIA) runs 4210s: program ZFI_OPEN_ITEMS_REPORT, user JSMITH, client 100, action Sequential Read BSEG
[WARN] wp_hold                WP 2 (DIA) on HOLD, reason 'RFC'
       -> Reason RFC/CPIC -> check SM58/SMGW; PRIV -> memory (ST02); SLEEP/LOCK -> SM12.
[WARN] dispatcher_queue       Dispatcher queue ABAP/DIA: 23 requests waiting (high 41, max 14000)
[OK  ] instances              All 2 instances of the system are GREEN
```

> `ABAPGetWPTable` ist standardmäßig geschützt (Profilparameter `service/protectedwebmethods`). Ohne `<sid>adm`-Zugangsdaten meldet das Toolkit dafür UNKNOWN und prüft den Rest weiter.

---

### 6.3 `triage`: Fehlerprotokolle analysieren

```bash
sapbasis triage /usr/sap/<SID>/D<NN>/work [-f md]
```

Durchsuchte Dateien: `dev_w*`, `dev_disp*`, `dev_icm*`, `dev_ms*`, `dev_rd*`, `dev_enq*`, `sapstart.log`, `sapstartsrv.log`, `available.log`.

| Regel (Priorität) | Beispiele für Treffer | Nächste Schritte |
|---|---|---|
| `db_connect` | `SQL error -10709`, `ThHdlReconnect`, `ORA-12541` | DB-Status, `hdbuserstore LIST`, Netz zur DB |
| `sigsegv` | `SIGSEGV`, `core dumped` | C-Stack sichern, Kernel-Patch-Level, SAP Notes |
| `dead_wp` | `DpHdlDeadWp` | `dev_w<N>` des abgestürzten WP lesen |
| `memory` | `TSV_TNEW_PAGE_ALLOC_FAILED`, `heaplimit`, `PRIV mode` | ST02, ST22, verursachendes Programm |
| `shm_sem` | `ShmCreate` fehlgeschlagen, `SemRq` | `sappfpar check`, Kernel-Parameter, `cleanipc` |
| `network` | `NiPConnect2`, `NIECONN_REFUSED` | Namensauflösung, Firewall, `niping` |
| `gateway` | `CPIC-CALL`, `reginfo`, `secinfo` | SMGW, ACL-Dateien, SM59 |
| `timeout` | `TIME_OUT`, `rdisp/max_wprun_time` | ST22, Trace, Hintergrundverarbeitung |
| `license` | abgelaufene oder ungültige Lizenz | SLICENSE, `saplikey -show` |
| `ssl` | abgelaufenes Zertifikat, PSE fehlt | STRUST, PSE-Dateien |
| `generic_error` | `*** ERROR =>` | Kontext lesen, Zeitstempel abgleichen |

**Beispielausgabe:**

```
== SAP Incident Triage examples/workdir_incident ==  overall: CRITICAL
[CRIT] triage:db_connect      Database connection lost / refused: 3 hit(s) in dev_w0
       | dev_w0:10: C  *** ERROR => SQL error -10709: Connection failed (... Connection refused {vhcala4hci:30213})
[CRIT] triage:sigsegv         Work process crashed (signal / core): 2 hit(s) in dev_w6
[WARN] triage:dead_wp         Work process died and was restarted by the dispatcher: 1 hit(s) in dev_disp
[WARN] triage:memory          Memory exhaustion (extended/heap/roll memory): 2 hit(s) in dev_w0
[WARN] triage:ssl             SSL / PSE problem (ICM or SNC): 1 hit(s) in dev_icm
[OK  ] availability           Instance availability 99.821% (2 outage(s), 32.2 min down) according to available.log
```

Neue Regeln kommen in `RULES` in [`src/sapbasis/triage.py`](src/sapbasis/triage.py), siehe [CONTRIBUTING.md](CONTRIBUTING.md). So wird Wissen aus gelösten Tickets wiederverwendbarer Code.

---

### 6.4 `capture`: echte SOAP-Antworten mitschneiden

```bash
sapbasis capture --host <host> --nr <NN> --user <sid>adm --out data/captures
```

Speichert die rohen XML-Antworten von `GetProcessList`, `GetSystemInstanceList`, `ABAPGetWPTable`, `GetQueueStatistic`, `GetVersionInfo` und `GetInstanceProperties`. Nutzen: echte Testdaten für `tests/fixtures/`, Nachweis im Ticket oder Change, Vorher/Nachher-Vergleich beim Kernel-Update.

---

### 6.5 `exporter`: Prometheus-Metriken

```bash
cp monitoring/targets.example.yml monitoring/targets.yml
export A4H_ADM_PW='...'
sapbasis exporter -c monitoring/targets.yml --port 9680
curl http://localhost:9680/metrics
curl http://localhost:9680/healthz
```

| Metrik | Bedeutung |
|---|---|
| `sap_up` | 1, wenn sapstartsrv antwortet |
| `sap_process_state{process}` | 0 GREEN, 1 YELLOW, 2 RED, 3 GRAY |
| `sap_workprocesses{type,status}` | Anzahl Workprozesse je Typ (DIA, BTC, UPD, SPO, UP2) und Status |
| `sap_wp_runtime_seconds{wp,type}` | Laufzeit der aktuellen Anfrage pro Workprozess |
| `sap_dispatcher_queue_now{queue}` / `_high` | aktuelle bzw. maximale Länge der Warteschlange |
| `sap_scrape_duration_seconds` | Dauer der Abfrage |

---

## 7. Windows-Werkzeuge (PowerShell)

Beide Skripte laufen unter Windows PowerShell 5.1 und PowerShell 7, sind mit PSScriptAnalyzer geprüft und mit Pester getestet. Jede Prüfung ist gekapselt: Fehlt eine Berechtigung oder ein Cmdlet, wird nur diese Prüfung UNKNOWN, die anderen laufen weiter.

### `Test-SapPreflight.ps1`

```powershell
.\windows\Test-SapPreflight.ps1 -InstanceNumber 00 -SapDrive D -MinRamGB 16 -JsonPath .\reports\preflight.json
Get-Help .\windows\Test-SapPreflight.ps1 -Full
```

| Prüfung | Grundlage |
|---|---|
| Windows-Server-Version (ab 2019), kein Client-Betriebssystem | PAM |
| CPU, RAM | Sizing |
| Auslagerungsdatei: feste Größe, mindestens RAM-Größe | SAP Note 1518419 |
| Energieplan „High/Ultimate performance“ (sprachunabhängig über GUID) | Performance |
| Hostname max. 13 Zeichen, DNS-Auflösung nicht auf Loopback | SAP Note 611361 |
| Freier Platz und Dateisystem (NTFS/ReFS) auf dem SAP-Laufwerk | Installation Guide |
| SAP-Ports frei, Firewall-Regeln vorhanden | SAP-Portbelegung |
| Windows-Zeitdienst läuft | Betrieb |

Exit-Code `0/1/2/3` wie bei den Python-Befehlen. Am besten als Administrator ausführen.

### `Get-SapInstanceStatus.ps1`

```powershell
# Prozessliste mehrerer Server
.\windows\Get-SapInstanceStatus.ps1 -ComputerName sapapp01,sapapp02 -InstanceNumber 00

# zusätzlich Workprozesse (geschützte Methode, braucht <sid>adm), Ausgabe als JSON
$cred = Get-Credential a4hadm
.\windows\Get-SapInstanceStatus.ps1 -ComputerName vhcala4hci -Credential $cred -WorkProcesses -AsJson

# über einen SSH-Tunnel oder per HTTPS
.\windows\Get-SapInstanceStatus.ps1 -ComputerName localhost -Port 15013
.\windows\Get-SapInstanceStatus.ps1 -ComputerName sapapp01 -UseHttps
```

---

## 8. Automatisierung mit Ansible

```bash
cp ansible/inventory.example.ini ansible/inventory.ini   # Hosts eintragen
cd ansible
```

| Playbook | Zweck | Beispiel |
|---|---|---|
| `linux_prepare_sap.yml` | OS-Prüfung, `uuidd`, Kernel-Parameter, Limits, Gruppe `sapsys`, `/etc/hosts`, Verzeichnisse, optional Swap-Datei, `chronyd` | `ansible-playbook -i inventory.ini playbooks/linux_prepare_sap.yml --check --diff` |
| `sap_start_stop.yml` | Gesamtsystem stoppen/starten mit `StopSystem ALL` / `StartSystem ALL` und warten, bis alle Instanzen GRAY bzw. GREEN sind | `ansible-playbook -i inventory.ini playbooks/sap_start_stop.yml -e sap_action=restart -l sapapp01*` |
| `run_toolkit_checks.yml` | Toolkit auf alle Hosts kopieren, Preflight und Triage ausführen, HTML-Reports nach `reports/<host>/` holen | `ansible-playbook -i inventory.ini playbooks/run_toolkit_checks.yml` |

Mit `--check --diff` zeigt `linux_prepare_sap.yml` zuerst nur, was es ändern würde. Für produktive Umgebungen sind die offiziellen Werkzeuge vorzuziehen: `saptune` (SLES) bzw. die RHEL System Roles `sap_general_preconfigure` / `sap_netweaver_preconfigure`.

---

## 9. Monitoring mit Prometheus und Grafana

```bash
sapbasis exporter -c monitoring/targets.yml          # 1. Exporter auf dem Host
docker compose -f monitoring/docker-compose.yml up -d # 2. Prometheus + Grafana
```

- Prometheus: <http://localhost:9090>
- Grafana: <http://localhost:3000> (beim ersten Login `admin` / `admin`). Datenquelle und das Dashboard **„SAP Basis – Instance Overview“** im Ordner *SAP* werden automatisch eingerichtet.

**Dashboard:** Erreichbarkeit, Anzahl nicht-grüner Prozesse, Auslastung der Dialog-Workprozesse, DIA-Queue, Workprozesse nach Typ/Status, Queue-Verlauf, längste Laufzeit je WP-Typ, Prozessstatus über Zeit. Filter nach Instanz.

**Alarmregeln** ([`monitoring/alerts.yml`](monitoring/alerts.yml)):

| Alarm | Bedingung | Schwere |
|---|---|---|
| `SapStartsrvDown` | sapstartsrv 2 Minuten nicht erreichbar | critical |
| `SapProcessNotGreen` | ein Prozess 5 Minuten nicht GREEN | critical |
| `SapDialogWorkProcessesExhausted` | mehr als 90 % der Dialog-WPs belegt, 5 Minuten lang | warning |
| `SapDispatcherQueueBacklog` | mehr als 10 Anfragen in der DIA-Queue, 3 Minuten lang | warning |
| `SapLongRunningWorkProcess` | Dialog-WP läuft länger als 10 Minuten | warning |

---

## 10. Lab: echtes SAP-System in Docker

Das Lab nutzt die kostenlose **SAP ABAP Cloud Developer Trial** (SID `A4H`, Instanz `00`, Hostname `vhcala4hci`). Dokumentation: [SAP-docs/abap-platform-trial-image](https://github.com/SAP-docs/abap-platform-trial-image).

| Schritt | Befehl |
|---|---|
| 1. Tag wählen | `cd lab && cp .env.example .env`, dann `A4H_TAG` auf einen aktuellen Tag von [Docker Hub](https://hub.docker.com/r/sapse/abap-cloud-developer-trial/tags) setzen |
| 2. Starten (Lizenzbedingungen beachten) | `docker compose up` – der erste Start dauert 10–30 Minuten |
| 3. Passwort für `a4hadm` setzen (nur Lab) | `docker exec -it a4h passwd a4hadm` |
| 4. Echte Daten sammeln | `A4H_ADM_PW='…' ./lab/collect_live_data.sh` |
| 5. Sauber stoppen | `docker compose stop` (SAP und HANA brauchen Zeit, `stop_grace_period` ist 2 h) |

Die Compose-Datei gibt zusätzlich `50013/50014` (sapstartsrv) frei, damit das Toolkit zugreifen kann.

**Ergebnis in `data/live/<Zeitstempel>/`:**

| Datei | Inhalt |
|---|---|
| `sapcontrol_*.txt` | Ausgabe von `sapcontrol` direkt im Container (Referenz) |
| `soap/*.xml` | rohe SOAP-Antworten über Port 50013 |
| `health.html`, `health.json` | Health-Report |
| `work/` + `triage.html` | Work-Verzeichnis und Analyse der echten Traces |
| `os_facts.txt` | OS-Version, Speicher, Dateisysteme, Kernel-Parameter des Containers |

**Übungsideen:** Instanz mit `sapcontrol -nr 00 -function Stop` stoppen und `sapbasis health` beobachten · Workprozesse mit einem Langläufer-Report (SE38) belegen und die Alarme in Grafana verfolgen · Kernel-Version vorher/nachher mit `capture` dokumentieren · Lab auf einer Cloud-VM betreiben (Runbook 04).

---

## 11. Runbooks

| Runbook | Inhalt |
|---|---|
| [01 – Kernel-Update](docs/runbooks/01-kernel-update.md) | Vorbereitung, Stopp, Backup, `SAPCAR`, `saproot.sh`, Start, Tests, Rollback |
| [02 – Systemkopie, Upgrade, Migration](docs/runbooks/02-system-copy-upgrade-migration.md) | Homogene/heterogene Kopie mit SWPM, Nacharbeiten (BDLS, SM37, SM59, STMS …), Upgrade mit SUM, Migration mit DMO |
| [03 – Incident-Analyse](docs/runbooks/03-incident-triage.md) | Erstaufnahme, automatische Diagnose, Entscheidungsbaum, Eskalation an SAP, Ticket-Vorlage |
| [04 – Cloud-Betrieb](docs/runbooks/04-cloud-operations.md) | Support-Notes für Azure/AWS/GCP, On-Premise vs. Cloud, Hochverfügbarkeit, Kosten, Sicherheit |

---

## 12. Konfiguration

### Linux-Preflight: [`src/sapbasis/linux_preflight.yaml`](src/sapbasis/linux_preflight.yaml)

```yaml
supported_os_ids: [sles, sles_sap, rhel]
min_cpu: 2
min_ram_gb: 16
sysctl:
  vm.max_map_count: {min: 2147483647}
  kernel.sem:       {min: [1250, 256000, 100, 8192]}
limits: {group: sapsys, nofile_min: 65536}
hostname_max_len: 13
filesystems:
  /usr/sap: {min_free_gb: 20}
instance_nr: "00"
```

Eigene Werte pro Kunde oder Systemtyp: Datei kopieren und mit `sapbasis preflight -c kunde_x.yaml` verwenden.

### Health-Grenzwerte: `DEFAULT_THRESHOLDS` in [`src/sapbasis/healthcheck.py`](src/sapbasis/healthcheck.py)

| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `dia_busy_warn_pct` / `dia_busy_crit_pct` | 70 / 90 | Auslastung Dialog-WPs in % |
| `wp_runtime_warn_s` / `wp_runtime_crit_s` | 600 / 3600 | Laufzeit eines WP in Sekunden |
| `queue_now_warn` / `queue_now_crit` | 10 / 50 | wartende Anfragen |

### Umgebungsvariablen

| Variable | Verwendung |
|---|---|
| `SAPCONTROL_PASSWORD` | Passwort für `--user` bei `health` / `capture` |
| `A4H_ADM_PW` | Passwort im Lab-Skript und in `targets.yml` (`password_env`) |
| `A4H_TAG` | Docker-Tag der SAP-Testversion (`lab/.env`) |

---

## 13. Qualitätssicherung: Tests und CI

```bash
make lint        # ruff (Lint + Format), shellcheck
make typecheck   # mypy --strict
make cov         # pytest mit Coverage, Gate 80 %
make check       # alles zusammen
```

```powershell
Invoke-Pester -Path tests/powershell -Output Detailed   # PowerShell-Tests
```

| Testdatei | Was getestet wird |
|---|---|
| `test_sapcontrol.py` | Portberechnung und -Override, SOAP-Parsing, XML-Escaping, SOAP Fault, HTTP 401, Nicht-XML-Antworten |
| `test_healthcheck.py` | Bewertung von Prozessen, Instanzen, Workprozessen, Queues, eigene Grenzwerte |
| `test_preflight_triage.py` | Swap-Tabelle, Kernel-Parameter, Hostname-Regeln, Port-Konflikte, Limits, Triage-Regeln, Verfügbarkeit, alle Ausgabeformate |
| `test_exporter_preflight_io.py` | Datei-Leser des Preflights, Exporter-HTTP-Endpunkte (`/metrics`, `/healthz`, 404) |
| `test_integration.py` | Ende-zu-Ende über echtes HTTP gegen `tests/mock_sapstartsrv.py`: CLI-Exit-Codes, nicht erreichbarer Host, Capture, Exporter |
| `tests/powershell/*.Tests.ps1` | Pester: beide PowerShell-Skripte gegen den Mock bzw. auf dem echten Windows-Host |

Die Tests holen sich freie Ports vom Betriebssystem (Port 0). So gibt es keine Konflikte mit belegten oder reservierten Ports, auch nicht auf Windows-Runnern.

**GitHub Actions** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):

| Job | Inhalt |
|---|---|
| Lint | `ruff check`, `ruff format --check`, `mypy --strict`, `shellcheck` |
| Tests | `pytest` auf **Linux und Windows** × **Python 3.10 und 3.13**, Coverage-Gate 80 % (Linux) |
| PowerShell | PSScriptAnalyzer, Pester 5 (Testergebnis als Artefakt), echter Preflight des Windows-Runners |
| Ansible | Syntax-Check aller Playbooks |
| Reports | echter Linux-Preflight auf dem Runner, Ergebnis in der Job-Zusammenfassung und als Artefakt |

Dazu: Dependabot für Python-Pakete und Actions, pre-commit-Hooks, Issue- und PR-Vorlagen.

---

## 14. Projektstruktur

```
sap-basis-ops-toolkit/
├── src/sapbasis/                 Python-Paket (typisiert, py.typed)
│   ├── cli.py                    Befehlszeile (preflight, health, triage, capture, exporter)
│   ├── sapcontrol.py             SOAP-Client für sapstartsrv
│   ├── healthcheck.py            Bewertung der Instanzdaten
│   ├── preflight_linux.py        Linux-Prüfungen
│   ├── linux_preflight.yaml      Sollwerte mit SAP-Note-Verweisen
│   ├── triage.py                 Fehlermuster und Verfügbarkeit
│   ├── exporter.py               Prometheus-Exporter
│   ├── findings.py               Ergebnismodell und Schweregrade
│   └── report.py                 Ausgabe als text / json / md / html
├── windows/                      Test-SapPreflight.ps1, Get-SapInstanceStatus.ps1, Analyzer-Settings
├── ansible/                      Inventory-Beispiel und Playbooks
├── lab/                          Docker-Lab (ABAP Trial A4H) und Datensammler
├── monitoring/                   Prometheus, Alarmregeln, Grafana-Provisioning und Dashboard
├── docs/
│   ├── runbooks/                 01–04
│   └── sample-reports/           echte und Beispiel-Reports
├── examples/workdir_incident/    nachgebautes Incident-Szenario
├── tests/                        pytest, Fixtures, Mock-sapstartsrv, Pester-Tests
├── .github/                      CI, Dependabot, Issue- und PR-Vorlagen
├── pyproject.toml · Makefile · .pre-commit-config.yaml · .editorconfig
└── CHANGELOG.md · CONTRIBUTING.md · SECURITY.md · LICENSE
```

---

## 15. Datenherkunft

| Daten | Herkunft |
|---|---|
| `docs/sample-reports/preflight_real_ubuntu_sandbox.*` | **echt**, live von einem Ubuntu-Host ausgelesen (`/proc`, `/etc`, Netzwerk-Stack) |
| CI-Artefakte (Linux und Windows) | **echt**, bei jedem Push auf GitHub-Runnern erzeugt |
| `data/live/` (nach `collect_live_data.sh`) | **echt**, aus dem laufenden SAP-System A4H |
| `tests/fixtures/*.xml` | im Antwortformat von sapstartsrv nachgebaut; mit `sapbasis capture` durch echte Mitschnitte ersetzbar |
| `examples/workdir_incident/` | nachgebautes Incident-Szenario im Format echter SAP-Traces |
| `docs/sample-reports/health_mock_busy_scenario.html` | Health-Check gegen den Mock-Server |

---

## 16. Sicherheit

- **Keine Passwörter in Dateien oder auf der Kommandozeile.** Zugangsdaten nur über Umgebungsvariablen oder interaktive Eingabe.
- **HTTPS bevorzugen:** `--https` bzw. `-UseHttps` nutzt Port `5<NN>14`; `--insecure` nur im Lab.
- **Geschützte Methoden:** `service/protectedwebmethods` nicht abschwächen, sondern mit `<sid>adm` oder einem technischen Benutzer der Gruppe `sapsys` arbeiten.
- **Ports nicht öffentlich freigeben:** sapstartsrv, Dispatcher und Gateway nur im internen Netz bzw. über VPN/SSH-Tunnel.
- **Vor dem Commit prüfen:** Traces und Mitschnitte enthalten Hostnamen, IPs und Benutzer. `data/` und `reports/` stehen deshalb in `.gitignore`.
- Die Python-Befehle lesen nur. Änderungen am System macht ausschließlich `linux_prepare_sap.yml`, auf Wunsch zuerst im Prüfmodus.

Schwachstellen bitte vertraulich melden, siehe [SECURITY.md](SECURITY.md).

---

## 17. Fehlerbehebung

| Meldung | Ursache | Lösung |
|---|---|---|
| `cannot reach http://host:50013/SAPControl` | sapstartsrv läuft nicht, falsche Instanznummer oder Firewall | `sapcontrol -nr NN -function GetProcessList` auf dem Host; Port `5NN13` prüfen; ggf. `--port` |
| `HTTP 401 - method is protected` | geschützte Web-Methode | `--user <sid>adm` und `SAPCONTROL_PASSWORD` setzen |
| `SOAP fault: Invalid Credentials` | falsches Passwort | Passwort prüfen; im Lab `docker exec -it a4h passwd a4hadm` |
| `No work process data` | Instanz ohne ABAP-Stack (z. B. ASCS) | Health-Check gegen die Dialog-Instanz richten |
| `sysctl: not readable` | Container ohne Zugriff auf `/proc/sys` | Preflight auf dem Host statt im Container ausführen |
| `Linux preflight cannot run on win32` | Preflight unter Windows gestartet | `windows/Test-SapPreflight.ps1` verwenden |
| PowerShell 7: Fehler zu unverschlüsselter Authentifizierung | Basic-Auth über HTTP | Skript setzt das automatisch; sonst `-UseHttps` verwenden |
| Lab startet nicht, Hostname-Fehler | Container-Hostname ist nicht `vhcala4hci` | `hostname: vhcala4hci` in der Compose-Datei beibehalten |
| Lab bricht wegen Speicher ab | zu wenig RAM für Docker | Docker mindestens 16 GB zuweisen (WSL2: `.wslconfig` mit `memory=24GB`) |

Mehr Details zeigt `sapbasis -vv <befehl>`.

---

## 18. Roadmap

- [x] Grafana-Dashboard und Provisioning
- [x] Pester-Tests für die PowerShell-Skripte
- [ ] SAP-HANA-Prüfungen (Speicher, Backups, Log-Volumes) über `hdbsql`
- [ ] Zertifikatsablauf der PSE-Dateien direkt prüfen (`sapgenpse`)
- [ ] Terraform-Beispiel für eine SAP-Lab-VM in Azure
- [ ] Echte Fixtures aus dem A4H-Lab statt nachgebauter Antworten
- [ ] Veröffentlichung als Paket auf PyPI

---

## 19. Quellen und verwandte Projekte

- [SUSE/sap_host_exporter](https://github.com/SUSE/sap_host_exporter): produktionsreifer Prometheus-Exporter in Go für dieselbe SAPControl-Schnittstelle
- [SAP-docs/abap-platform-trial-image](https://github.com/SAP-docs/abap-platform-trial-image): Dokumentation zum Lab-System
- SAP Notes (Zugang über SAP for Me): 2369910, 2578899, 2772999, 3108316, 1597355, 1391070, 611361, 1518419, 1928533, 1656099, 2456432

---

## 20. Lizenz und Autor

[MIT](LICENSE) · Änderungen: [CHANGELOG.md](CHANGELOG.md)

SAP, SAP NetWeaver, SAP HANA und ABAP sind Marken der SAP SE. Dieses Projekt steht in keiner Verbindung zur SAP SE und wird nicht von ihr unterstützt.

**Autor:** Noreddine Razzouk · [GitHub: razzouk-dev](https://github.com/razzouk-dev) · Kontakt: siehe GitHub-Profil
