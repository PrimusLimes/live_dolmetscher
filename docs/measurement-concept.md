## Messkonzept für Testergebnisse

Dieses Dokument beschreibt, wie Latenzmessungen im Test-Modus erfasst, gespeichert
und analysiert werden.

### 1. Zustände & Trigger

1. **Recorder startet** (`handle_recording_start`)
   - Es wird ein Start-Timestamp (`perf_counter` + ISO-Zeitstempel) in eine FIFO
     gelegt. VAD-/Listening-Übergänge (`on_vad_detect_start`) werden bewusst nicht
     als Recording-Start verwendet.
2. **Preview-Updates**
   - Beeinflussen keine Messwerte; sie dienen nur der Anzeige.
3. **Recorder stoppt oder Audio wird manuell beendet**
   - `handle_recording_stop` bereinigt nur den Preview. Der Startzeitpunkt bleibt
     bis zur finalen Transkription erhalten.
   - `reset_recording_clock()` wird nur bei einem ausdrücklichen Audio-Stopp,
     einem neuen `start`-Control und beim Backend-Shutdown aufgerufen. Dadurch
     werden keine Startzeiten aus einer alten Session in die neue Session übernommen.
4. **Transkript verfügbar**
   - `handle_transcription_text` verbraucht den ältesten wartenden Startzeitpunkt
     und erzeugt ein Segment im `SegmentProcessor`. Auch ein leeres Ergebnis verbraucht
     seinen Startzeitpunkt, damit die folgende Aufnahme korrekt zugeordnet wird.
   - Der Audio-Loop ruft `recorder.text()` synchron auf. Das asynchrone
     `text(callback)`-Muster wird nicht in einer Schleife verwendet, da aktuelle
     RealtimeSTT-Versionen dabei einen eigenen Thread starten und sofort zurückkehren.
5. **Segmentverarbeitung**
   - Der Zeitpunkt des finalen Transkriptionsergebnisses wird bereits beim Empfang
     erfasst und nicht erst nach einer möglichen Wartezeit in der Übersetzungsqueue.
   - `process_segment` misst Transkriptions-, Übersetzungs- und Gesamtzeiten und
     speichert sie zusammen mit den anonymisierten Settings im SQLite-Store.

### 2. Datenhaltung

Der `MeasurementStore` liegt standardmäßig unter
`~/.local/share/live-dolmetscher/test-measurements.db` und verwaltet die Tabelle
`test_measurements`.

- Alle Schreibzugriffe sind transaktional.
- Der Store bietet Filter (`engine`, `model`, `compute_device`, `compute_type`,
  `text_query`, `since`, `until`, `max_total_ms`).
- Mit `clear()` lassen sich Messdaten für neue Benchmarks zurücksetzen.

### 3. API-Oberfläche

| Route                       | Beschreibung                                            |
|-----------------------------|--------------------------------------------------------|
| `GET /api/test-measurements`| Liefert gefilterte Messungen inkl. Limit (1–1000).     |
| `DELETE /api/test-measurements` | Löscht alle Messungen (Reset).                     |

Query-Parameter (optional):

- `engine`, `model`, `compute_device`, `compute_type`
- `search` (Text- oder Übersetzungs-Substring, SQL LIKE mit Escape)
- `date_from`, `date_to` (ISO-8601, inklusive Grenzen)
- `max_total_ms` (float, ≥ 0)

### 4. Benchmark-Analyse im Frontend

Die Seite **Testergebnisse** bietet:

1. Filterpanel mit Speicherung in `localStorage` (`live-dolmetscher.test-results-filters`).
2. Serverseitige Filterung + lokal berechnete Benchmarks (Anzahl, Ø-, p95-, Min-
   und Max-Zeiten sowie eine Schnellübersicht pro Messpfad).
3. Reset-Schaltflächen für Filter und Messdaten.
4. Resizable Tabelle (Spaltenbreiten in `live-dolmetscher.test-results-column-widths`).

Damit lassen sich reproduzierbare Benchmarks planen:

1. Messdaten zurücksetzen.
2. Gewünschte Engine/Hardware wählen.
3. Messungen aufnehmen (Test-Modus).
4. Filter speichern und Ergebnisse erneut abrufen.
5. Benchmarks vergleichen (z. B. durch Wechsel des gespeicherten Filtersets).

### 5. Fehlerszenarien & Schutzmaßnahmen

- **Dienst-Stopp während laufender Messung**: `reset_recording_clock()` wird bei
  ausdrücklichem Audio-Stopp, neuem `start`-Control und Shutdown aufgerufen. Ein
  normaler VAD-Recording-Stopp löscht den Startzeitpunkt dagegen nicht, weil die
  finale Transkription erst danach geliefert wird.
- **Ungültige Filterwerte**: ISO-Strings werden validiert; fehlerhafte Requests
  liefern HTTP 400.
- **Große Datensätze**: Das Limit schützt vor zu großen Antwortmengen; maximal
  1000 Messungen werden gleichzeitig geladen.

Dieses Konzept hält die Messungen konsistent und macht Benchmarks reproduzierbar.
