# Warum bleibt das Licht aus?

**Versuchsplan für das Linux-Magazin 03/2027 · Fassung 1.0**

Ein Bewegungsimpuls soll bei weniger als 30 Lux die Flurbeleuchtung einschalten. Das Licht soll bis zehn Sekunden nach dem letzten gültigen Impuls ununterbrochen leuchten. Bei 30 Lux oder mehr schaltet eine neue Bewegung das Licht nicht ein. Der Versuch bildet Impulse ab. Eine anhaltende Belegung verlangt eine andere Regel.

## Was als Beleg zählt

Die Helfer simulieren den Melder, den Luxwert und die Leuchte. Die echte Automation wertet die Zustände aus. Der Client ruft Aktionen über die REST-Schnittstelle auf und abonniert vor dem ersten Eingriff `state_changed` über WebSocket. Er speichert nur Zustandswechsel der drei Helfer. Alle Zeitstempel umfassen die Zeitzone. Die Messung belegt einen logischen Schaltzustand. Sie prüft weder eine physische Leuchte noch eine Funkverbindung, Rückmeldungen eines Aktors oder die Aufhellung des Sensors durch die Lampe.

Vor jedem Fall beendet der Client alle vier Laborautomationen einschließlich laufender Aktionen, setzt Bewegung und Licht auf `off`, stellt den Luxwert ein und aktiviert genau eine Variante. Er kontrolliert die Ausgangslage. Der Abbau des vorigen Falls gehört nicht zur Messung. Nach dem letzten Fall stoppt der Client alle vier Varianten wieder.

## Reihen und Kennungen

| Reihe | Fälle | Zweck |
|---|---:|---|
| A | 13 | Ausgangsfassung mit `single` samt bekanntem Fristfehler |
| B | 12 | Je drei Doppelimpulse für `single`, `restart`, `queued`, `parallel` in drei Runden |
| C | 13 | Dieselben Fälle wie A mit `restart` |
| F | 3 zusätzlich | Neue Beispielläufe ausschließlich für das Ablesen der Oberfläche. Sie zählen nicht zu den 38 Fällen. |

Die sechs redaktionellen Versuche nutzen gemeinsame Messungen. Versuch 4 wertet die Spuren der vorherigen Fälle aus. Die Zahl der Fälle ist kein Maß für die Testabdeckung.

### 1 · Manuelles Ausführen und Bewegungsimpuls

| Fall | Eingabe bei 80 lx | Erwartung |
|---|---|---|
| M1 | `automation.trigger` ohne Option | Licht geht an und nach zehn Sekunden aus. Die Voreinstellung überspringt die übergeordnete Bedingung. |
| M2 | `automation.trigger` mit `skip_condition: true` | Derselbe Verlauf bei ausdrücklich übersprungener Bedingung |
| M3 | `automation.trigger` mit `skip_condition: false` | Die Bedingung scheitert, das Licht bleibt aus. |
| M4 | Bewegung wechselt von `off` zu `on` | Der konfigurierte Auslöser reagiert. Die Bedingung scheitert. |

M1 und M2 sind API-Kontrollen. Die Schaltfläche „Aktionen ausführen“ in der Oberfläche braucht eine eigene Beobachtung im Browser. M3 prüft die Bedingung ohne echten Bewegungsimpuls. In M4 muss der vollständige Pfad sichtbar sein.

### 2 · Grenzwerte

G00, G10 und G29 prüfen je eine neue Bewegung bei 0, 10 und 29 lx. Die Leuchte soll zehn Sekunden an sein. Bei G30, G31 und G80 bleibt sie aus. Bei `below: 30` ist der Grenzwert ausgeschlossen. Die beiden Fälle M4 und G80 wiederholen den hellen Kontrollfall.

### 3 · Auslöser und Zustand

- N senkt ausschließlich die Helligkeit von 80 auf 10 lx. Zwei Sekunden lang beobachten. Es sollte kein Automationslauf starten.
- Z beginnt mit Bewegung bei 80 lx. Nach einer Sekunde sinkt die Helligkeit auf 10 lx. Der Melder bleibt weitere zwei Sekunden an. Dann folgt `off` und nach einer halben Sekunde ein neues `on`. Nur der zweite Impuls darf Licht auslösen. Er ist der Zeitbezug für die Lichtwechsel in Z.
- Die Eingangsfolge und die Traces gehören zusammen. Eine fehlende Spur allein beweist keinen ausgebliebenen Start.

### 4 · An welcher Stelle endet der Ablauf?

| Vergleich | Erwarteter Beleg |
|---|---|
| N | Protokollierter Luxwechsel ohne gestartete Automation |
| M4 oder G30 | Auslöser, Bedingung mit Ergebnis `false`, `failed_conditions` |
| G29 | Auslöser, Bedingung mit Ergebnis `true`, Einschalten, Verzögerung, Ausschalten, `finished` |
| Z | Erst Abbruch an der Bedingung, dann ein erfolgreicher Lauf |

Die interne WebSocket-Schnittstelle liefert über `trace/list` und `trace/get` optionale Zusatzbelege. Der Client filtert nach Automations-ID und Fallbeginn. Er speichert nur ausgewählte Zeitangaben, Schrittpfade, boolesche Resultate und bekannte Statuswerte. Home Assistant kann Prüfungen ohne Auslösung separat protokollieren. Sie stehen unter `not_triggered`. Bei fehlendem Zugriff oder unerwartetem Ergebnis den Trace in der Oberfläche prüfen. In einem solchen Fall bleibt die Ursache offen, auch wenn der Lampenzustand passt.

### 5 · Zweiter Impuls während der Wartezeit

Bei konstant 10 lx wechselt der Melder bei ungefähr 0 und 5 s auf `on` und jeweils 0,6 s später wieder auf `off`. Die Zeitreihe bezieht sich auf den ersten tatsächlichen Impuls. Zwischen den Varianten unterscheiden sich nur Modus, Alias und Kennung.

| Modus | Erwartete Lichtfolge | Interpretation |
|---|---|---|
| single | an 0, aus 10 | Zweiter Start abgewiesen. Die erste Frist gilt. |
| restart | an 0, aus 15 | Die zweite gültige Bewegung beginnt eine neue Frist. |
| queued | an 0, aus 10, an etwa 10, aus 20 | Der nächste Durchlauf beginnt erst nach dem ersten. Die Unterbrechung kann sehr kurz ausfallen. |
| parallel | an 0, aus 10 | Der erste Durchlauf schaltet bereits nach zehn Sekunden aus. Der zweite endet später. Ein weiterer Ausschaltbefehl erzeugt bei bereits ausgeschalteter Leuchte keine weitere Aus-Flanke. |

Die Spuren und die Zahl der noch laufenden Aktionen ergänzen die Lichtfolge. Sie unterscheiden `single` und `parallel`, deren sichtbare Schaltzeitpunkte gleich aussehen können. Die Reihen B-W1 bis B-W3 enthalten Wiederholungen, keine statistische Leistungsstudie.

### 6 · Regression

A-single-W0 und C-restart-W0 vergleichen dieselbe Eingabefolge vor und nach der Korrektur. Die übrigen zwölf Fälle in A und C müssen unverändert funktionieren. Die Spalte „Test“ bewertet das erwartete Verhalten des jeweiligen Modus. Die Spalte „Frist“ prüft bei Doppelimpulsen die fachliche Anforderung separat. „OK“ zusammen mit „nein“ bei single dokumentiert den reproduzierten Defekt. Die Testvorgaben bleiben für alle Durchgänge fest.

## Messregeln

- Der Client plant Eingaben mit einer monotonen Uhr. Ereignisabstände ergeben sich aus den Serverzeitstempeln. Bei manuellen Aufrufen ist der lokale Fallbeginn der Bezug. Client und Server laufen auf demselben Rechner.
- Maximal 0,5 s Abweichung vom geplanten Impulsabstand von 5 s. Für Lichtwechsel gilt ein Fenster von ±1 s, vor dem maßgeblichen Impuls ist kein Einschalten erlaubt. Bei restart zählt die tatsächlich gemessene zweite Bewegung.
- Beobachtungszeiten ab Fallbeginn sind 2 s bei negativen Einzeltests, 11,5 s bei regulären Einschaltungen, 15 s in Z, 16,5 s bei Doppelimpulsen und 21,5 s bei queued. Ein blockierender REST-Aufruf kann das Fenster verlängern. Maßgeblich sind Start und Ende im Einzelbeleg.
- Der Test prüft Schaltfolge, Eingaben, Endzustände und ausstehende Aktionen. Die CSV protokolliert auch sehr kurze Zustandswechsel. Eine Abweichung verlangt eine Untersuchung. Toleranzen bleiben unverändert.
- Keine Aussagen über ungetestete Fälle wie Bewegung bei plötzlich aufgehelltem Sensor während eines laufenden Delays, Neustart oder nicht verfügbare Entitäten. Ein Neustart im Modus restart setzt voraus, dass die Bedingung beim zweiten Impuls erneut erfüllt ist.
