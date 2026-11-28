# Immobilien-Manager

Lokale, datenschutzfreundliche Desktop-App zur Immobilienverwaltung:
SQLite-Datenbank, Dashboard, Vertragsablage und später ein KI-Beleg-Workflow (Ollama, offline).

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

## Troubleshooting

- **"Python wurde nicht gefunden"**: Python installieren und Haken bei "Add python.exe to PATH" setzen, dann Rechner neu starten.
- **Fenster schließt sich sofort**: `start.bat` über die Eingabeaufforderung starten, damit die Fehlermeldung sichtbar bleibt, und einen Screenshot senden.
- Die Einrichtung/der Fehler wird im schwarzen Konsolenfenster angezeigt; das Fenster bitte offen lassen, bis alles geladen ist.

## Roadmap

- **Etappe 1 (fertig):** Datenbank, Dashboard, Objekte, Einheiten, Mieter, Verträge, Dokumente
- **Etappe 2:** Beleg-Workflow (Upload → OCR → lokale KI → Freigabe → Einpflegen), Kosten & Nebenkosten
- **Etappe 3:** Controlling (Rendite, Cashflow, m²-Kosten), Fristen & Erinnerungen
- **Etappe 4:** Mandanten-Modul (Makler-/Hausverwaltung), Mieteingänge aus Kontoauszügen
