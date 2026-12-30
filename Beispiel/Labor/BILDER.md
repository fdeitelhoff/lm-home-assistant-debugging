# Die Ablaufverfolgung im Browser nachvollziehen

Die Abbildungen 1, 3 und 4 stammen aus zusätzlichen Aufrufen der Laborautomation. Für eine eigene Probe nach dem Testlauf bei laufendem Container und hinterlegtem Labortoken im Ordner Beispiel/Labor den Befehl `python3 labor.py bilder` ausführen. Dabei entstehen drei neue Fälle. Diese zählen nicht zu den 38 Messungen.

## Die Bedingung aus Abbildung 4 untersuchen

Das Programm wiederholt zuerst den Helligkeitswechsel ohne Bewegung, dann jeweils eine Bewegung bei 80 und 29 Lux. Es nennt die Startzeiten in UTC. In der Liste der Automationen „LM Flurlicht Single“ und die Ablaufverfolgung öffnen. Die Oberfläche kann die Zeiten in Ortszeit anzeigen. In den beiden zur Bewegung gehörenden Traces die numerische Bedingung auswählen. Bei 80 Lux steht dort false, bei 29 Lux true. Der erste Fall ohne Bewegung lässt sich anhand der Eingabe und der Beobachtungszeit im Messprotokoll des Hauptlaufs nachvollziehen.

## Den Aufruf aus Abbildung 1 vergleichen

Das Programm lässt die Variante Single bei 80 Lux eingeschaltet. Bewegung und Flurlicht stehen auf Aus. Im Editor „Aktionen ausführen“ auswählen und bis zum Ausschalten des Lichts warten. Im Dashboard unter http://127.0.0.1:18123/lm-flurlicht/versuch anschließend die Bewegung einschalten. In der Ablaufverfolgung die beiden neuen Traces anhand der Startzeiten auswählen und in der Zeitleiste vergleichen.

## Das Dashboard aus Abbildung 3 prüfen

Bewegung ausschalten, 29 Lux eingeben und bestätigen. Bewegung einschalten. Innerhalb der ersten zehn Sekunden die Anzeige für das Flurlicht ablesen. Nach dem Versuch den Melder wieder auf Aus stellen. Den Umgang mit dem Labortoken und dem Container beschreibt LIESMICH.md.
