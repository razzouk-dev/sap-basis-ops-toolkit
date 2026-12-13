# Runbook 04 – SAP-Basisbetrieb in der Cloud (Azure / AWS / Google Cloud)

Die Basis-Aufgaben bleiben gleich (Kernel, Upgrades, Monitoring), es ändern sich Infrastruktur, Hochverfügbarkeit und Support-Voraussetzungen.

## Support-Voraussetzungen (SAP Notes)

| Hyperscaler | Unterstützte Produkte und VM-Typen |
|---|---|
| Microsoft Azure | SAP Note 1928533 |
| Amazon Web Services | SAP Note 1656099 |
| Google Cloud | SAP Note 2456432 |

Nur **zertifizierte VM-Typen** verwenden und die Storage-Vorgaben des Anbieters (Premium SSD / io2 / Hyperdisk) für HANA-Volumes einhalten.

## On-Premise vs. Cloud

| Thema | On-Premise | Cloud |
|---|---|---|
| Sizing | Hardware-Kauf | VM-Typ wechseln (Resize), Reserved Instances |
| Hochverfügbarkeit | Cluster (Pacemaker / WSFC), Shared Storage | Pacemaker mit Fencing-Agent des Anbieters, Availability Zones, Load Balancer für virtuelle IPs |
| Backup | Backup-Server, Bänder | Anbieter-Backup (z. B. Azure Backup für HANA, AWS Backint Agent) |
| Netz | Eigenes LAN/Firewall | VNet/VPC, Network Security Groups, private Endpoints, kein Public IP für SAP |
| Monitoring | Solution Manager / Focused Run, Nagios | zusätzlich Azure Monitor for SAP, CloudWatch, Cloud Monitoring |

## Typische Tagesaufgaben

- VM-Start/Stopp in Wartungsfenstern automatisieren (Reihenfolge: DB → ASCS → App-Server; Stopp umgekehrt)
  → `ansible/playbooks/sap_start_stop.yml`
- Kosten: Nicht-Produktivsysteme nachts/am Wochenende stoppen
- Sicherheit: OS-Patches über Images/Patch-Management, SAP-Ports nur intern freigeben
- Monitoring der Instanzen über den Exporter: `sapbasis exporter -c monitoring/targets.yml`

## Lab in der Cloud nachbauen

Die ABAP-Testversion aus `lab/` läuft auch auf einer Cloud-VM mit 4 vCPU / 32 GB RAM (z. B. Azure `E4s_v5`, AWS `r6i.xlarge`, GCP `n2-highmem-4`) und 150–200 GB Disk. Docker installieren, `lab/docker-compose.yml` starten, Ports **nur** über VPN/SSH-Tunnel freigeben.
