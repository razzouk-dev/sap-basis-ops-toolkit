# Runbook 01 – SAP-Kernel-Update (Linux, AS ABAP)

| | |
|---|---|
| **Ziel** | Kernel einer SAP-NetWeaver-/ABAP-Platform-Instanz auf ein neues Patch-Level heben |
| **Dauer** | ca. 30–60 min Downtime pro System |
| **Rolle** | SAP Basis (2nd/3rd Level) |
| **Voraussetzung** | Wartungsfenster, Backup, Zugang `<sid>adm` + root, Downloads aus *SAP for Me → Software Downloads* |

## 1. Vorbereitung (ohne Downtime)

1. Aktuellen Stand dokumentieren:
   ```bash
   su - <sid>adm
   disp+work -v | grep -E "kernel release|patch number|compiled for"
   sapcontrol -nr <NN> -function GetVersionInfo
   ```
2. Ziel-Kernel prüfen: Release-Hinweise und bekannte Probleme in den SAP Notes zum Kernel-Patch lesen; PAM für OS-/DB-Kompatibilität prüfen.
3. Archive laden: `SAPEXE_<patch>.SAR` und `SAPEXEDB_<patch>.SAR` (DB-spezifisch, z. B. HDB) – plus ggf. aktuelles `SAPCAR`.
4. Signatur prüfen:
   ```bash
   SAPCAR -tvf SAPEXE_<patch>.SAR      # Inhalt listen
   ```
5. Preflight mit dem Toolkit (Dateisysteme, IPC-Limits):
   ```bash
   python3 -m sapbasis preflight --nr <NN>
   ```

## 2. Durchführung (Downtime)

```bash
su - <sid>adm
# 1) System kontrolliert stoppen (alle Instanzen, inkl. ASCS)
sapcontrol -nr <NN> -function StopSystem ALL
sapcontrol -nr <NN> -function GetSystemInstanceList      # alle GRAY?

# 2) sapstartsrv stoppen - er ist Teil des Kernels und hält Dateien offen
sapcontrol -nr <NN> -function StopService

# 3) Backup des Kernel-Verzeichnisses
cd /usr/sap/<SID>/SYS/exe/uc/linuxx86_64
tar czf /backup/kernel_$(date +%F).tgz .

# 4) Neuen Kernel entpacken
SAPCAR -xvf /stage/SAPEXE_<patch>.SAR   -R /usr/sap/<SID>/SYS/exe/uc/linuxx86_64
SAPCAR -xvf /stage/SAPEXEDB_<patch>.SAR -R /usr/sap/<SID>/SYS/exe/uc/linuxx86_64

# 5) Als root: Berechtigungen setzen (saproot.sh liegt im Kernel)
exit
cd /usr/sap/<SID>/SYS/exe/uc/linuxx86_64 && ./saproot.sh <SID>

# 6) Wieder als <sid>adm: Dienst + System starten
su - <sid>adm
sapcontrol -nr <NN> -function StartService <SID>
sapcontrol -nr <NN> -function StartSystem ALL
```

Mit Ansible für mehrere Systeme: `ansible/playbooks/sap_start_stop.yml -e sap_action=stop|start`.

## 3. Nacharbeiten / Test

- [ ] `disp+work -v` zeigt den neuen Patch-Level
- [ ] `python3 -m sapbasis health --host <host> --nr <NN>` → OK
- [ ] SM51 / SM50: alle Server und Workprozesse aktiv
- [ ] SM21 (Systemlog) und ST22 (Dumps) seit Start ohne neue Fehler
- [ ] `sapbasis triage /usr/sap/<SID>/D<NN>/work` → keine CRITICAL-Treffer
- [ ] Ticket/Change mit Vorher-/Nachher-Version dokumentieren

## 4. Rollback

System stoppen, `StopService`, Kernel-Verzeichnis aus dem Backup zurückspielen, `saproot.sh`, Start. Ursache über die `dev_*`-Traces analysieren (Runbook 03).
