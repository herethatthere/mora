# Mora

*mora* (lat.): der Verzug.

Verbindungssuche für die Bahn mit Pünktlichkeitszeugnis: Jede Verbindung zeigt für jeden Zug, wie pünktlich er in den letzten 30 Tagen war, und schätzt, wie wahrscheinlich die Zugbindung fällt (ab 20 Minuten Verspätung am Ziel oder bei Zugausfall).

Läuft als Web-App im Browser und lässt sich auf dem iPhone zum Home-Bildschirm hinzufügen.

## Datenquellen

- Verbindungen: [Transitous](https://transitous.org) (MOTIS-API), Daten siehe [Transitous-Quellen](https://transitous.org/sources/), Kartendaten © OpenStreetMap-Mitwirkende
- Verspätungen: [piebro/deutsche-bahn-data](https://huggingface.co/datasets/piebro/deutsche-bahn-data) (DB Timetables API, CC BY 4.0)

Private, nicht-kommerzielle Nutzung. Kontakt: mikro.reissleine-72@icloud.com

## Aufbau

- `site/` – die Web-App (eine HTML-Datei, Manifest, Icons)
- `scripts/build_data.py` – zerlegt die Verspätungsdaten der letzten 30 Tage in kleine Dateien pro Zugnummer (`site/data/`)
- `.github/workflows/update.yml` – baut die Daten mehrmals im Monat neu und veröffentlicht alles auf GitHub Pages

## Einrichten

1. Dieses Repository auf GitHub anlegen (öffentlich).
2. Unter **Settings → Pages → Build and deployment → Source** „GitHub Actions“ wählen.
3. Unter **Actions** den Workflow „Daten aktualisieren und veröffentlichen“ starten (Run workflow). Der erste Lauf dauert etwa 10 bis 20 Minuten.
4. Die Adresse steht danach unter Settings → Pages, z. B. `https://<benutzername>.github.io/mora/`.

## Lizenz

MIT, siehe LICENSE.
