# Sicherheit

## Sicherheitslücke melden

Bitte **kein öffentliches Issue** anlegen. Melde Schwachstellen vertraulich an mathwithabel@gmail.com
mit Beschreibung, betroffener Version und Schritten zur Reproduktion. Ich antworte innerhalb von 7 Tagen.

## Grundsätze des Toolkits

- Zugangsdaten nur über Umgebungsvariablen oder interaktive Eingabe, nie in Dateien oder auf der Kommandozeile
- Alle Python-Befehle lesen nur; Änderungen am System macht ausschließlich `ansible/playbooks/linux_prepare_sap.yml` (mit `--check` vorab prüfbar)
- HTTPS (`--https`, Port 5NN14) bevorzugen; `--insecure` nur im Lab
- `service/protectedwebmethods` nicht abschwächen – mit `<sid>adm` oder einem technischen Benutzer der Gruppe `sapsys` arbeiten
- Lokale Ergebnisse (`data/`, `reports/`) sind in `.gitignore`, weil SAP-Traces Hostnamen, IPs und Benutzer enthalten
