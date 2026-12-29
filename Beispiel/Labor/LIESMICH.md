# Flurlicht mit Home Assistant testen

Das Beispiel besteht aus zwei unabhängigen Teilen. Für die Auswertung einer vorhandenen Messung genügt Python. Das Labor benötigt einen lokalen Docker-Dienst. Die Programme und die YAML-Dateien in diesem Ordner entsprechen dem geprüften Stand. Für die Leserfassung sind die Anleitungen und die Liste der Prüfsummen an den Lieferumfang angepasst. Die Daten stammen aus dem Durchgang 20261229-103354-095905Z mit Home Assistant 2026.12.3.

## 1. Den Nachweis aus Listing 4 ohne Home Assistant prüfen

Im entpackten Ordner `Beispiel/Messung` liegen die Datei `test_frist.py` und unter `faelle` zwei unveränderte Einzelbelege aus dem Versuch. Dafür ist weder ein Token noch ein Container nötig. Bei installiertem pytest genügt in diesem Ordner der Aufruf `python3 -m pytest test_frist.py`. Alternativ lässt sich dort eine eigene Umgebung anlegen.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pytest==8.4.2
.venv/bin/python -m pytest test_frist.py
```

Der Test prüft die gespeicherte Messung für restart. Für die Gegenprobe in einer Kopie der Datei test_frist.py im selben Ordner den Namen C-restart-W0.json durch A-single-W0.json ersetzen. Heißt die Kopie test_single.py, lautet der Aufruf `.venv/bin/python -m pytest test_single.py`. Die letzte Prüfung soll für single fehlschlagen. Diese beiden Auswertungen zählen nicht zu den 38 Fällen des Hauptversuchs.

## 2. Die Automation in einer eigenen Instanz prüfen

Voraussetzungen sind ein frisches lokales Verzeichnis im Linux-Heimatverzeichnis, Python ab 3.11 mit venv und pip, ein lokaler Docker-Dienst für Linux-Container mit Unix-Socket, Docker Engine ab 28, das Compose-Plug-in und ein freier TCP-Port 18123. Das Labor bindet den Port an 127.0.0.1. Die Ersteinrichtung benötigt Zugang zu den Python-Paketquellen und zur Container-Registry. Die Installation unter Linux beschreibt https://www.home-assistant.io/installation/linux/ . Der Artikel beschreibt einen einzelnen Laborversuch unter Windows 11 mit Docker Desktop und Ubuntu 24.04 in WSL 2. Home Assistant schließt Docker Desktop in der Linux-Anleitung aus.

Alle folgenden Befehle aus dem Ordner `Beispiel/Labor` in einer Linux-Shell als derselbe Benutzer ausführen. In WSL 2 das Projekt im Linux-Heimatverzeichnis ablegen. Die Originalkonfiguration und die Dateien in PAKET.sha256 unverändert lassen. Das Skript kontrolliert die Prüfsummen, prüft die Umgebung und legt die Konfigurationskopie unter .labor/config an.

```bash
python3 labor.py vorbereiten
python3 labor.py start
```

Unter http://127.0.0.1:18123 ein eigenes lokales Laborkonto anlegen. Die Instanz muss „LM Flurlicht Testlabor“ heißen. Keine Sicherung einspielen, keine produktiven Geräte einbinden und keine echten Standortdaten angeben. Falls die Ersteinrichtung den Namen überschrieben hat, die Laborinstanz über `python3 labor.py stop` und `python3 labor.py start` neu starten. Die Prüfungen zum Schutz vor einem Zugriff auf andere Instanzen beibehalten.

### Probe im Browser

Alle vier Automationen sind anfangs ausgeschaltet. Unter Einstellungen in der Liste der Automationen nur „LM Flurlicht Single“ aktivieren. Das Dashboard unter http://127.0.0.1:18123/lm-flurlicht/versuch zeigt rechts die aktive Variante. Links stehen Helligkeit, Bewegung und Flurlicht. Bei Bewegung aus und Licht aus die Helligkeit auf 80 setzen und mit Enter bestätigen. Im Editor der Automation über das Menü die Aktionen ausführen. Das Ende der Verzögerung abwarten. Bewegung einschalten und die beiden Traces nach der Startuhrzeit unterscheiden. Für die Gegenprobe Bewegung ausschalten, 29 Lux einstellen und Bewegung erneut einschalten. Das Ausschalten des Melders vor jeder weiteren Probe ist wichtig.

### Automatisierter Durchgang

Für den Zugriff im Benutzerprofil des Laborinhabers unter Sicherheit ein langlebiges Zugriffstoken ausschließlich für diese Instanz erzeugen. Das Token nur interaktiv im Terminal eingeben. Die Eingabe bleibt unsichtbar. Claude Code ist für den Nachvollzug nicht erforderlich.

```bash
python3 labor.py token
python3 labor.py test
```

Während des etwa siebenminütigen Durchgangs keine Eingriffe über das Dashboard vornehmen. Das Programm stellt die Ausgangslage pro Fall selbst her. Die vier Varianten stehen in homeassistant/automations.yaml. Die Einzelfassungen im Unterordner varianten dienen zum Vergleich. Nur die Gesamtliste ist eingebunden.

Unter ergebnisse liegen je Durchgang ein Verzeichnis und ein Archiv. BERICHT.md, Stand.json, Ereignisse.csv und die Einzelbelege erlauben die Zuordnung über die Fallkennung. Ein erwarteter Fehler in single kann als bestandener Test erscheinen. Die gesonderte Spalte „Frist“ prüft die Regel für den zweiten Impuls. Bei unvollständigen Traces die Anzeige in der Oberfläche prüfen. Die automatisierte Abfrage nutzt interne Schnittstellen, die sich mit Home Assistant ändern können. Zeitliche Auffälligkeiten eines Laufs getrennt untersuchen.

Nach der letzten Prüfung das Zugriffstoken im Laborprofil widerrufen und anschließend im selben Verzeichnis `python3 labor.py stop` ausführen. Der Stopp lässt die lokalen Daten und die Datei .labor/token bestehen. Das Verzeichnis .labor vertraulich behandeln und nicht weitergeben.
