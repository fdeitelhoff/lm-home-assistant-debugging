# Home-Assistant-Automationen systematisch testen

Warum schaltet ein Klick im Editor das Flurlicht ein, während eine Bewegung bei gleicher Helligkeit das Licht auslässt? Das Beispiel zum Linux-Magazin-Artikel **„Warum bleibt das Licht aus?“** zeigt, wie sich Auslöser, Bedingungen und Aktionen getrennt prüfen lassen.

Die Regel im Versuch ist einfach. Unter 30 Lux soll das Licht nach der letzten Bewegung noch zehn Sekunden lang durchgehend leuchten. Bei einer zweiten Bewegung nach fünf Sekunden entscheidet der Ausführungsmodus, ob das gelingt.

## Eine Messung mit Python auswerten

Für den Einstieg genügen Python ab 3.11 mit `venv` und `pip` sowie die beiden gespeicherten Messungen. Der Test aus Listing 4 braucht weder Docker noch Home Assistant. Die folgenden Befehle beginnen im Hauptverzeichnis des Projekts und laufen in einer Linux-Shell, auch unter WSL 2.

```bash
cd Beispiel/Messung
python3 -m venv .venv
.venv/bin/python -m pip install pytest==8.4.2
.venv/bin/python -m pytest -q test_frist.py
```

Der Test für `restart` besteht. Für die Gegenprobe im selben Ordner eine Kopie mit dem Messwert aus `single` anlegen.

```bash
sed 's/C-restart-W0.json/A-single-W0.json/' test_frist.py > test_single.py
.venv/bin/python -m pytest -q test_single.py
```

Hier schlägt die letzte Prüfung **erwartungsgemäß** fehl. Die Frist zählt ab der zweiten Bewegung. Der Test zieht dafür den gemessenen Abstand der beiden Impulse vom Ausschaltzeitpunkt ab.

| Messung | Licht nach der zweiten Bewegung noch an | Ergebnis der Fristprüfung |
| --- | ---: | --- |
| [C-restart-W0](Beispiel/Messung/faelle/C-restart-W0.json) | 10,006 s | bestanden |
| [A-single-W0](Beispiel/Messung/faelle/A-single-W0.json) | 4,999 s | fehlgeschlagen |

Die beiden Dateien stammen aus dem Durchgang `20261229-103354-095905Z` mit Home Assistant 2026.12.3. Die nachträgliche Fristprüfung zählt separat. Im vollständigen Versuch prüft die Reihe für `single`, ob sich das vorzeitige Ausschalten reproduzieren lässt.

## Alle 38 Fälle im eigenen Labor prüfen

Drei Helfer in einer separaten Home-Assistant-Instanz bilden Bewegung, Helligkeit und Licht nach. Mit ihnen lässt sich auch der Unterschied zwischen `single`, `restart`, `queued` und `parallel` untersuchen. Die Messungen beziehen sich auf die Zustandswechsel der Helfer. Für diesen Versuch sind weder Sensoren noch eine echte Leuchte erforderlich.

Die [Laboranleitung](Beispiel/Labor/LIESMICH.md) beschreibt die Voraussetzungen, die Einrichtung und den vollständigen Durchgang. Unter Linux braucht das Labor eine lokale Docker Engine ab Version 28 mit Compose und einen freien Port 18123. Das Projekt gehört ins Linux-Heimatverzeichnis, auch unter WSL 2. Die Befehle hier beginnen wieder im Hauptverzeichnis des Projekts.

```bash
cd Beispiel/Labor
python3 labor.py vorbereiten
python3 labor.py start
```

Nach dem Start unter <http://127.0.0.1:18123> ein eigenes Laborkonto anlegen. Die Instanz muss „LM Flurlicht Testlabor“ heißen. Nur für diese Instanz ein Zugriffstoken erzeugen und es bei der verdeckten Eingabe im Terminal eintragen. Das Labor prüft die Dateien in [PAKET.sha256](Beispiel/Labor/PAKET.sha256). Für den Vergleich sind alle vier Varianten bereits eingerichtet.

```bash
python3 labor.py token
python3 labor.py test
```

Die Ergebnisse stehen unter `Beispiel/Labor/ergebnisse/`. Nach dem Versuch das Token im Laborprofil widerrufen und den Container mit `python3 labor.py stop` anhalten. Die lokalen Daten einschließlich der Tokendatei bleiben im Ordner `.labor/`. Diesen Ordner vertraulich behandeln und beim Weitergeben des Projekts auslassen.

## Die Prüfsoftware ohne Container testen

Wer am Prüfprogramm arbeitet, kann die Tests der Messlogik, der Konfiguration und der Dateiübergabe getrennt vom Labor aufrufen. Im Hauptverzeichnis des Projekts legt man dafür eine eigene Python-Umgebung an.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r Beispiel/Labor/requirements.txt
.venv/bin/python -m pytest -q
```

Dieser Aufruf führt die 39 lokalen Prüfungen in `Beispiel/Labor/pruefung` aus. Die 38 Versuche mit Home Assistant starten ausschließlich über `python3 labor.py test` im Laborordner.

## Zum Nachschlagen

- [Versuchsplan mit Fallkennungen und Zeitfenstern](Beispiel/Labor/VERSUCHSPLAN.md)
- [Vier Varianten der Automation in YAML](Beispiel/Labor/homeassistant/automations.yaml)
- [Ablaufverfolgung im Browser nachvollziehen](Beispiel/Labor/BILDER.md)
- [Python-Test zur Ausschaltfrist](Beispiel/Messung/test_frist.py)

## Lizenz

Der Beispielcode steht unter der [MIT-Lizenz](LICENSE).
