# Runbook 02 – Systemkopie, Upgrade und Migration

Übersicht über die drei häufigsten Projekttypen im SAP-Basis-Umfeld und die Werkzeuge dafür.

| Vorhaben | Werkzeug | Typisches Beispiel |
|---|---|---|
| Homogene Systemkopie (gleiche DB + OS) | DB-Backup/Restore + SWPM „System Copy“ | PRD → QAS-Refresh |
| Heterogene Systemkopie (OS- oder DB-Wechsel) | SWPM Export/Import (R3load) | Windows/SQL Server → Linux/HANA |
| Release-Upgrade / Support Packages | SUM (Software Update Manager) | ABAP Platform 2021 → 2023 |
| Upgrade + DB-Migration in einem Schritt | SUM mit DMO (Database Migration Option) | ECC auf anyDB → S/4HANA |
| Umzug in die Cloud | SWPM/SUM DMO bzw. DB-Replikation (z. B. HSR) | On-Premise → Azure/AWS/GCP |

## A. Homogene Systemkopie (QAS-Refresh aus PRD)

**Vorher sichern (auf dem Zielsystem, das überschrieben wird):**
- RFC-Destinationen (SM59), Partnerprofile (WE20), logische Systeme (BD54)
- STMS-Konfiguration, Benutzer/Rollen (z. B. per Export mit SCC8 / Client-Export)
- Lizenz (`saplikey -show`), Hostnamen-spezifische Profile

**Ablauf:**
1. Online-Backup PRD → Restore auf QAS-DB-Host (DB-Tools, z. B. HANA Studio/`hdbsql RECOVER DATA`)
2. SWPM → *System Copy → Target System → Database Instance (Backup/Restore Method)*
3. Post-Copy-Automation bzw. manuelle Nacharbeiten:
   - **BDLS** (logische Systemnamen umsetzen)
   - **SM37**: produktive Jobs auf *released → scheduled* zurücksetzen (BTCTRNS1 vor dem Start setzen)
   - **SM59 / WE20 / SMQS**: Ziele auf QAS-Partner umbiegen, keine Verbindungen nach PRD
   - **SCC4**: Mandantenrollen, Änderbarkeit
   - **STMS**: Transportdomäne neu einbinden
   - **SLICENSE**: Lizenz einspielen
   - **SICK / SGEN**: Konsistenz prüfen, Loads generieren
4. Abnahme mit `sapbasis health` + `sapbasis triage` und Freigabe an die Fachbereiche

## B. Upgrade mit SUM

1. **Planung**: Maintenance Planner erzeugt Stack-XML; PAM- und Add-on-Kompatibilität prüfen; SUM-Guide und zentrale Upgrade-Note lesen.
2. **Uptime-Phasen** (System läuft): Extraktion, Konfiguration, Checks, Shadow-System.
3. **Downtime**: Umschaltung, Tabellenkonvertierungen, XPRAs.
4. **Nacharbeiten**: SPDD/SPAU-Anpassungen, Transporte, Regressionstests.
5. **Monitoring während des Laufs**: SUM-Logs unter `SUM/abap/log`, Fortschritt im SUM-UI; parallel `sapbasis health` gegen das Shadow-System.

## C. Migration nach SAP HANA / in die Cloud (DMO)

- **Benchmarking-Tool** in SUM zur Laufzeitschätzung der Migration
- Tabellen-Splitting und R3load-Prozesse auf CPU/Netz abstimmen
- Bei Cloud-Zielen: zertifizierte VM-Typen und Storage-Vorgaben beachten (siehe Runbook 04)
- **Downtime-optimiert**: *Downtime-optimized DMO* oder Replikation (HSR) prüfen

## Checkliste für jedes Projekt

- [ ] Scope, Systeme, Ansprechpartner, Downtime-Fenster mit Kunde abgestimmt
- [ ] Backups verifiziert (Restore-Test!)
- [ ] Preflight auf allen Zielhosts: `sapbasis preflight` bzw. `windows/Test-SapPreflight.ps1`
- [ ] Rückfallplan dokumentiert und Go/No-Go-Kriterien festgelegt
- [ ] Nach Abschluss: Health-Report (HTML) an den Kunden
