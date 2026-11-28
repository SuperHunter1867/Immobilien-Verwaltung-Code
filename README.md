# Immobilien-Manager

Lokale, datenschutzfreundliche Desktop-App zur Immobilienverwaltung:
SQLite-Datenbank, Dashboard, Vertragsablage und KI-Beleg-Workflow (Ollama, offline).

Die App öffnet ein eigenes Programmfenster (kein Browser nötig). Alles läuft ausschließlich auf dem eigenen Rechner, es werden keine Daten übertragen.

## Schnellstart (Windows)

1. Python 3.10 oder neuer installieren: https://www.python.org/downloads/ (Haken bei "Add python.exe to PATH" setzen)
2. `start.bat` doppelklicken
3. Beim ersten Start wird die Python-Umgebung automatisch eingerichtet (1-2 Minuten), danach öffnet sich das Programmfenster "Immobilien-Manager"

## Datenstruktur

Die Belegkategorien spiegeln Ihre Ordnerstruktur:

| Ordner | Kategorie |
|---|---|
| 00 | Buchhaltung (Dashboard), Kontoauszüge |
| 01 | Urkunden (Notar-/Kaufverträge) |
| 02 | Objektdokumentation (Grundriss, Fotos, Technik) |
| 03 | Mietunterlagen, Vorlagen & Formulare |
| 04 | Ausschreibungen (Interessenten, Jahre) |
| 05 | Mietverhältnisse / Mietakten |
| 06 | Rechnungen (Nebenkosten / absetzbar) |
| 07 | Versicherungen (aktiv / erloschen / Protokolle) |
| 08 | Investmentdepot (Einzahlung / Auszahlung / Dividende) |

Namensschema: Immobilien `IM01, IM02, ...`; Mietverhältnisse je Immobilie neu beginnend (`IM01-MV01`, `IM01-MV02`); Einheiten `IM01-WE01, ...`.

Die Datenbank liegt unter `data/immobilien.db`. Sichern genügt: einfach diese Datei kopieren.

## KI-Beleg-Workflow (Etappe 2)

Voraussetzung: [Ollama](https://ollama.com) installieren, dann einmal in der Eingabeaufforderung:

```
ollama pull llama3.1:8b
```

Ablauf im Reiter **KI-Eingang**:

1. Datei auswählen (PDF, TXT, CSV; Bilder mit OCR-Erweiterung) und auf "Auslesen & vorbefüllen" klicken
2. Die lokale KI erkennt: Dokumenttyp, Ordner (00–08), Titel, Kreditor, Betrag, Datum
3. Vorausgefülltes Formular prüfen: "Ist das so richtig?"
4. **Einpflegen** (übernimmt in die Datenbank) oder **Verwerfen** – nichts landet ungeprüft in der Datenbank

Alle Daten (auch die KI-Verarbeitung) bleiben ausschließlich auf dem Rechner.

## Troubleshooting

- **"Python wurde nicht gefunden"**: Python installieren und Haken bei "Add python.exe to PATH" setzen, dann Rechner neu starten.
- **Fenster schließt sich sofort**: `start.bat` über die Eingabeaufforderung starten, damit die Fehlermeldung sichtbar bleibt, und einen Screenshot senden.
- Die Einrichtung/der Fehler wird im schwarzen Konsolenfenster angezeigt; das Fenster bitte offen lassen, bis alles geladen ist.

## Roadmap

- **Etappe 1 (fertig):** Datenbank, Objekte, Einheiten, Mieter, Verträge, Dokumente
- **Etappe 2 (fertig):** KI-Beleg-Workflow (Upload → Texterkennung → Ollama → Freigabe → Einpflegen)
- **Etappe 2b (fertig):** Kostenverwaltung (Kategorien, Objekt-/Einheitszuordnung), Rechnung aus dem KI-Eingang direkt verbuchen, Zahlungen/Mieteingänge erfassen
- **Etappe 3 (fertig):** Controlling (Rendite, Cashflow, Auslastung, €/m²), Nebenkostenabrechnungs-Vorbereitung (Vorauszahlung vs. umlagefähige Kosten, Verteilung nach Wohnfläche), Aufgaben & Fristen, Dashboard mit Cashflow-Diagramm
- **Etappe 4 (offen):** Mandanten-Modul (Makler-/Hausverwaltung), Mieteingänge automatisch aus Kontoauszügen (KI), Dokument-Download/Vorschau, PDF-Export der Nebenkostenabrechnung
