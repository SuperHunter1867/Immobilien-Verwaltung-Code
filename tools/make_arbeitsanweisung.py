#!/usr/bin/env python3
"""Erzeugt docs/Arbeitsanweisung-Immobilien-Manager.docx (Rekonstruktions-Prompt)."""
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "Arbeitsanweisung-Immobilien-Manager.docx"

CONTENT = [
    ("h", "Immobilien-Manager – Arbeitsanweisung / Rekonstruktions-Prompt"),
    ("p", "Version 1.1 · 28.11.2026 · Diese Datei ist DER Wiederherstellungs-Prompt: Kommt die Software abhanden, kann diese Datei als ganzes einer KI als Prompt gegeben werden – sie baut dann alles wieder auf. Die Datei wird bei jeder Änderung an der Software weitergeschrieben und liegt im Repository unter docs/."),
    ("h", "0. Vertraulichkeit (absolute Bedingung, dauerhaft, gilt vor allem anderen)"),
    ("p", "Alle Unterlagen und Daten sind streng vertraulich: Kontoauszüge, Mietverträge, Mieter- und Bewerberunterlagen, Steuerunterlagen, Anwalts- und Gerichtsschreiben, Depotunterlagen. Alle Daten bleiben ausschließlich auf Dominiks Rechner. Keine Cloud, keine Übertragung an Dritte oder externe Dienste, keine Verwendung für KI-Training. Die KI (Ollama) läuft lokal und offline. Internetzugriffe der KI: keine. Jede Speicherung von personenbezogenen Daten von Mietern bleibt auf das Nötigste beschränkt; Daten von Kindern und Geburtsdaten werden nirgends in Tabellen notiert, nur in abgelegten Dokumenten. Kontonummern und IBANs werden nirgends notiert (Prüfpunkt, siehe offene Fragen)."),
    ("h", "1. Ziel und Grundprinzip"),
    ("p", "Lokale, datenschutzfreundliche Desktop-Software zur Verwaltung der Immobilienvermietung von Dominik: Dashboard, Vertragsablage, Kosten & Controlling, Dokumentenablage mit lokaler KI. Grundprinzip: Dominik liefert Dokumente, Kontoauszüge, Fotos oder Informationen. Die Software liest und strukturiert sie (lokale KI), bereitet Buchungen und Ablage vor. Dominik prüft und gibt frei (Vier-Augen-Prinzip). Erst nach Freigabe wird gebucht und abgelegt. Nichts wird ungefragt gebucht, nichts erfunden, nichts überschrieben."),
    ("h", "2. Technik"),
    ("p", "Windows-Desktop-App, Bedienung per Doppelklick (start.bat), native Fenster über pywebview, kein Browser. Backend: Python 3.10+ / FastAPI / uvicorn, nur localhost (127.0.0.1). Datenbank: SQLite. Lokale KI: Ollama (http://127.0.0.1:11434), Modelle llama3.1:8b mit Ausweichmodell llama3.2:3b (Reihenfolge im Code: OLLAMA_MODELS), Endpunkt /api/generate, temperature 0, Timeout 600 s. Texterkennung: pypdf (PDF-Textebene), .eml (E-Mail), optional pytesseract für Bilder. Bilder werden über Pillow in PDF-Seiten umgewandelt. KEINE externen Web-Frameworks, KEINE CDN-Links, alles offline-fähig."),
    ("h", "3. Strikte Trennung Code / Daten (wichtig!)"),
    ("p", "Der Programmordner (Code) und die Daten liegen getrennt: Daten in C:\\Users\\<Name>\\Immobilien-Manager-Daten (immobilien.db + inbox/ mit allen Belegen). Updates = Programmordner ersetzen, Daten werden nie angefasst. Beim ersten Start migriert die App eine alte Datenbank aus dem Programmordner automatisch. backup.bat sichert den Datenordner auf einen USB-Stick (datierte Ordner)."),
    ("h", "4. Ordner- und Beleglogik (Bebuchung, Spiegel der realen Ablage)"),
    ("p", "00 Buchhaltung (Dashboard, Kontoauszüge) · 01 Urkunden (Notar-/Kaufverträge) · 02 Objektdokumentation (Grundriss, Fotos, Technik) · 03 Mietunterlagen, Vorlagen & Formulare · 04 Ausschreibungen (Interessenten, nach Jahr) · 05 Mietverhältnisse / Mietakten · 06 Rechnungen (Nebenkosten / absetzbar) · 07 Versicherungen (aktiv / erloschen / Protokolle) · 08 Investmentdepot (Einzahlung / Auszahlung / Dividende). Namensschema: Immobilien IM01, IM02 ...; Einheiten IM01-WE01 ...; Mietverträge IM01-MV01 ... (MV-Nummerierung je Immobilie neu). Vertragskennung ohne Sonderzeichen (SEPA-tauglich)."),
    ("h", "5. Datenbank-Schema (Tabellen und Kernfelder)"),
    ("p", "properties: code, name, address, city, purchase_date, purchase_price. units: property_id, code, label, area_m2, status (frei/vermietet). tenants: name, email, phone, iban (IBAN-Feld siehe offene Fragen). leases: unit_id, tenant_id, code, start/end, rent_net (Kaltmiete), rent_nk (NK-Vorauszahlung), deposit, status (aktiv/gekuendigt/beendet), zahlungstermin, note. payments (Einnahmen): buchungs_id (E-0001...), lease_id (leer bei Kapitalerträgen), date (Datum Geldeingang wie auf Kontoauszug), bereich (Vermietung/Kapitalerträge/Steuererstattung/Sonstiges), kind (Miete/Nebenkosten/Kaution/Sonstiges), zahler, fuer_monat, amount, status (gegangen/ruecklaeufig/offen), note. Jeder Geldeingang einzeln, nie zusammengefasst. Kaution wird NICHT als Einnahme gebucht (wird abgeblockt). costs (Ausgaben): buchungs_id (A-0001...), date (Belegdatum), pay_date (Zahlungsdatum), creditor, rechnungsnummer, description, amount (brutto), vat_rate, beleg_status (vorhanden/folgt/fehlt=Eigenbeleg), category (Nebenkosten/Instandhaltung/Verwaltung/Versicherung/Steuern & Abgaben/Sonstiges), property_id, unit_id, document_id (Beleg-Link), note. rooms: property_id, liegenschaft, flur, flurstueck, raum, flaeche, anrechnung (Faktor), bemerkung. depot: name, isin, anzahl (negativ bei Verkauf), buchungsdatum, kaufwert (negativ bei Verkauf), kurs, aktueller_wert, stand_per, bemerkung. documents: folder (00-08), doc_type, title, file_path, ocr_text, ai_status (draft/approved/rejected), amount, doc_date, creditor, parent_id (E-Mail-Anhänge). contacts: kind (Handwerker/Firma/Behörde/Versicherung/Notar/Verwalter/Sonstiges), name, company, email, phone, street, zip, city, notes. tasks: title, due_date, done. audit_log: ts, what (Änderungsprotokoll: jede Buchung/Umbuchung)."),
    ("h", "6. KI-Beleg-Workflow (Kernstück)"),
    ("p", "Ablauf: Datei(en) im Reiter KI-Eingang auswählen → mehrere Dateien NUR nach Bestätigungsdialog zu EINEM PDF zusammenheften (Bilder→PDF via Pillow, PDFs gemerged, Reihenfolge der Auswahl) → Text extrahieren (pypdf/eml) → lokale KI klassifiziert (Dokumenttyp, Ordner 00-08, Titel, Kreditor, Betrag, Datum; Prompt verlangt NUR JSON) → vorausgefülltes Formular inkl. editierbarem Dateinamen-Feld anzeigen → Dominik korrigiert und gibt frei (Einpflegen) oder verwirft. Erst bei Freigabe: Eintrag in Datenbank + Datei nach Schema umbenannt. Rechnungen (Ordner 06) können direkt 'Als Kosten verbuchen'. .eml: Text+Betreff+Absender+Datum auslesen, ANHÄNGE automatisch herausnehmen und als eigene Dokumente (parent_id, Titel 'Anhang: ...') ablegen. Nicht eindeutige Belege werden nicht gebucht: Rückfrage an Dominik. Niemals einen fehlenden Originalbeleg als vorhanden darstellen (Beleg-Status fehlt=Eigenbeleg). Doppelbuchungsprüfung vor jeder Ausgabe-Buchung: gleiche Rechnungsnummer oder gleicher Kreditor+Betrag+Datum → 409 mit Meldung, Buchung nur mit Bestätigung (force). Jede Buchung kommt ins audit_log."),
    ("p", "KI-Antwort-Werte als Kennzeichnung von Unsicherheit: sicher/wahrscheinlich/unklar – nicht eindeutige Vorschläge werden zurückgestellt und Dominik gemeldet (welcher Beleg, was unklar). KI läuft strikt offline; Ollama-Fehler (500 etc.) werden mit Ollama-eigener Meldung angezeigt."),
    ("h", "7. Module der Oberfläche (Sidebar)"),
    ("p", "Übersicht: Dashboard (KPIs Mieteingänge/Kosten/Netto-Cashflow/Auslastung/Soll-Miete, Cashflow-Diagramm 12 Monate als SVG, anstehende Aufgaben), Controlling (je Objekt/Jahr: Miete Monat/Jahr, Kosten, Netto, Rendite %=(Jahresmiete-Kosten)/Kaufpreis, Auslastung %, Miete/Kosten je m²). Verwaltung: Objekte & Einheiten (Formulare, automatische Codes via /api/next-codes), Flächen (Zeile je Raum, Liegenschaft/Flur/Flurstück, Anrechnungsfaktor, Summen anrechenbare Fläche), Mieter, Verträge (Formular: freie Einheiten, Mieter, auto Code, Kaltmiete/NK/Kaution, Zahlungstermin; Vertragsspeicherung setzt Einheit auf vermietet; Zahlungen/Einnahmen mit Bereich/Zahler/Für Monat), Aufgaben & Fristen (Checkliste mit Fälligkeit, im Dashboard sichtbar), Kontakte (kategorisiert). Finanzen: KI-Eingang, Kosten (Jahresfilter, Summe, Beleg-Status, Buchungs-IDs), Nebenkostenabrechnung (Vorbereitung: Vorauszahlungen der Mieter vs. umlagefähige Kosten Kategorie 'Nebenkosten'; Objektkosten nach Wohnfläche verteilt; Differenz je Einheit), Depot (08: Einzahlungen/Auszahlungen/Verkäufe, KPIs eingezahlt/aktueller Wert). Archiv: Dokumente (alle, mit Ordner/Typ/Status), Protokoll (Änderungsprotokoll, jede Buchung/Umbuchung mit Zeitstempel, läuft dauerhaft). Versicherungen (Ordner 07): Stammdaten-Modul (Gesellschaft, Art, Nummer, Objekt, Zeitraum, Jahresprämie, Zahlungsweise, Status aktiv/erloschen; Seed: Allianz Wohngebäude AS-61982331 aktiv, ARAG SE aktiv, ARAG SE erloschen). Mieter-Dashboard: Klick auf Mietername öffnet persönliches Dashboard: Kontaktdaten, Verträge, 12-Monats-Raster Mieteingänge (grün = eingegangen, rot = fehlt, grau = zukünftig; Soll/Ist-Abgleich je Monat), alle Zahlungen."),
    ("h", "8. Bekannte Ist-Daten (Stand 28.11.2026)"),
    ("p", "IM01: EFH Goethestraße 4, 39317 Elbe-Parey OT Derben. Liegenschaften: Goethestraße 3 (Flur 1, Flurstück 79/8, 2 Stellplätze) und Goethestraße 4 (Flur 1, 79/9, 1 Stellplatz). Räume: Windfang 6,56 / Küche 9,92 / Bad 5,34 / Wohnraum 21,92 (GStr 3), Wohnraum 36,70 (GStr 4), Terrasse 18,59 zu 25 %. Wohnfläche 80,44 m² ohne Terrasse. MV01 König/Hannawald (ab 01.09.2025): Kaltmiete 800, NK-VZ 200 (brutto 1.000), Zahlungstermin 3. Werktag im Voraus, Indexmiete §557b BGB, Zahlungsausfall, fristlose Kündigung 04/2026, status gekuendigt, Einzahlungen auf Trade-Republic-Konto. MV02: Einzug 14.01.2026, Mietername folgt. Depot: FTSE All-World High Dividend Yield USD (Dist), ISIN IE00B8GKDB10, Sparplan 02.12.2025 2.400 / 02.01.2026 1.600 / 02.02.2026 800 / 02.03.2026 5.000 (Steuererstattung V+V-Anteil 2024) / 02.04.2026 1; Verkauf 07.05.2026 -4.000 (Gewinn 330,61, Teilfreistellung 99,18, steuerpflichtig 231,43). Regeln Depot: eingezahlt werden nur Kaltmiete und V+V-Anteil der Steuererstattung; Dividenden decken Versicherung und laufende Kosten und werden NICHT eingezahlt."),
    ("h", "9. Ablage-/Regelwerk aus der alten Arbeitsanweisung (ImmoBill), weiterhin gültig"),
    ("p", "Vier-Augen-Prinzip: nichts wird ohne Freigabe gebucht. Nichts erfinden: unklare Belege zurückstellen, gezielte Rückfragen. Keine Doppelbuchungen: vor jedem Vorschlag prüfen (Rechnungsnummer, Betrag, Datum, Kreditor). Jede Buchung hat Immobilien-ID, Quelle und möglichst Beleg-Link; Kapitalerträge ohne Immobilienbezug bleiben ohne Immobilien-ID. Kautionen werden nicht als Einnahme gebucht. Bestehende Daten nie ohne Freigabe überschreiben; Änderungsprotokoll (audit_log) führt jede Buchung/Umbuchung. Keine Dateien löschen ohne Freigabe. IBANs/Kontonummern werden NICHT gespeichert (Dominik-Entscheidung 28.11.2026: IBAN-Feld aus der Mieterverwaltung entfernt). Steuererstattung: nur der V+V-Anteil als Einnahme 'Steuererstattung' mit IM01. E-Mail-Postfach: nur lesen, nie versenden. Mieterakten-Struktur: 01 Vertrag, 02 Übergabe (Zählerstände/Zwischenablesungen), 03 Nebenkosten, 04 Meldung, 05 Externe Dokumente (Vollmachten, Jobcenter-Überweisungsbestätigungen), 06 Kündigung, 07 Schriftwechsel mit Dritte, 08 Archivierung Chat, 09 Mietzahlungen (nach Jahr des Geldeingangs). Kontoauszüge unter 00 Buchhaltung, Namensmuster 'JJJJ-MM Kontoauszug Sparkasse/Trade Republic.pdf'. Dateibenennung: editierbares Feld im Freigabe-Dialog, Vorschlag aus KI."),
    ("h", "10. Offene Fragen (mit Dominik zu klären)"),
    ("p", "(1) IBAN: GELÄERT 28.11.2026 – wird nicht gespeichert, Feld aus der Mieterverwaltung entfernt. ""(2) Dateinamen-Schema: aktuell Ordner_Typ_Datum_Titel, editierbar im Freigabe-Dialog; finale Entscheidung ""(je-Ordner-Muster, Ordner 08 eigenes Schema wie Einzahlung_MM-JJ_Name) noch offen – mit Dominik sprechen. ""(3) Mietausfall: GELÄERT 28.11.2026 – Mieter-Dashboard mit 12-Monats-Raster (rot = fehlt). ""(4) Versicherungen: GELÄERT 28.11.2026 – Stammdaten-Modul umgesetzt. ""(5) Protokoll: GELÄERT 28.11.2026 – Seite Protokoll sichtbar, läuft dauerhaft. ""(6) .msg: Dominik liefert PDFs bzw. .eml; .eml ist Standardweg. (7) Physische Ablage (Windows-Explorer): UMGESETZT 28.11.2026 – die Software zieht ihre Daten direkt aus der Ordnerstruktur im Windows-Explorer (C:\\Users\\<Name>\\Immobilien-Manager-Daten mit 00 Buchhaltung, 01 Urkunden, 02 Objektdokumentation, 03 Mietunterlagen, 04 Ausschreibungen, 05 Mietverhältnisse, 06 Rechnungen, 07 Versicherungen, 08 Investment - Depot, 99 Allgemein). Neue Dateien dort werden automatisch erkannt, über den KI-Eingang eingelesen und bei Freigabe nach Schema umbenannt. Änderungen im Explorer (neue Dateien, Umbenennen) erkennt die App automatisch. Einstellungen-Seite in der App: Ablage-Ordner ändern (Speichern)."),
    ("h", "11. Roadmap"),
    ("p", "Fertig: Datenbank + lokale KI-Beleg-Workflow (Zusammenheften, Freigabe, Umbenennen), Kosten mit Buchungs-IDs und Doppelprüfung, Einnahmen nach Bereichen, Nebenkosten-Vorbereitung, Controlling, Flächen, Depot, Kontakte, Aufgaben, Dashboard mit Cashflow-Diagramm, Datentrennung Code/Daten, USB-Backup. Offen: Word-Dateien öffnen + versionierte Speicherung (nie überschreiben: _v2, _v3), Bild-Extraktion aus .docx, Mieteingänge automatisch aus Kontoauszügen (KI), Dokument-Vorschau/Download im Fenster, PDF-Export Nebenkostenabrechnung, Mandanten-Modul (Makler/Hausverwaltung), Steuerberater-Paket (Jahreszusammenfassung + Belege), Depot-Kurswerte manuell vom Handy-Export, Erinnerungen an fehlende Unterlagen."),
    ("h", "12. Startanweisung für die wiederherstellende KI"),
    ("p", "Baue die Software exakt nach dieser Anweisung als lokale Windows-Desktop-App: Python/FastAPI-Backend + pywebview-Fenster + SQLite in Eigenordner im Benutzerprofil, Ollama lokal für Dokumentauslesen, striktes Freigabe-Prinzip, alle Module nach Abschnitt 7, alle Regeln nach Abschnitt 9. Start per start.bat (erzeugt venv, installiert requirements, öffnet Fenster). Alles offline, keine Cloud, keine externen Abhängigkeiten zur Laufzeit. Dann die offenen Fragen (Abschnitt 10) mit Dominik klären und diese Datei aktualisieren."),
    ("h", "13. Upgrade-Historie v1.5 bis v1.9 (Stand 29.11.2026)"),
    ("p", "v1.5 (Bilderkennung): Foto-/Scan-PDFs und Bilder ohne Textebene werden lokal per OCR gelesen. Paket 'rapidocr' (RapidAI, ab v2.0). ACHTUNG fuer die Wiederherstellung: das aeltere Paket rapidocr-onnxruntime verlangt Python unter 3.12 und scheitert an Python 3.13 - Dominiks Rechner hat Python 3.13. Alle 3 ONNX-Modelle sind im Paket enthalten (keine Cloud). PDF-Seiten werden mit pypdfium2 in Bilder gerendert (200 dpi). Ablauf in extract_text: PDF-Text unter 20 Zeichen -> OCR-Fallback; reine Bilddateien immer OCR. ocr_image_file unterstuetzt beide RapidOCR-APIs (neu: result.txts; alt: Tupel). "
        "v1.6 (Robustheit + Design): (a) Namenskollision beim Einsortieren: eindeutige Pfade mit Suffix -2/-3 statt FileExistsError (unique_path in main.py). (b) Zusammenfuegen-Frage inline im Posteingang statt Browser-Popup. (c) Dokument-Vorschau nur bei gewaehlter Datei. (d) Ollama-Statuszeile dezent. (e) Durchgaengig dunkles Design (dunkle Glas-Karten statt weisser). (f) Startseite kompakt mit Kacheln. (g) Dashboard mit Jahresregler, Kachel-Titel 'Offene Vorschlaege (Posteingang)'. (h) Mieter-Tabelle: erste Spalte = Mietverhaeltnis-Code (IM01-MV01). (i) 'Kosten' heisst jetzt 'Rechnungen'. (j) Loesch-Buttons entfernt bei Rechnungen/Depot/Versicherungen (Datenbankeintraege bleiben; Aufgaben+Kontakte behalten Loeschen). (k) Depot: SVG-Chart des kumulierten Kapitaleinsatzes. (l) Mietvertrag im Posteingang: Formular fragt 'Neuer Mieter? Welche Einheit?'; beim Einpflegen werden Mieter + Mietverhaeltnis mit Auto-Code IMxx-MVxx angelegt (_lease_code_for), Einheit wird 'vermietet'. Nebenkostenfrist: 12 Monate nach Ende des Abrechnungszeitraums, also 31.12. des Folgejahres. "
        "v1.7 (Bedienung): Startdatei heisst 'Immobilien-Manager Starten.bat' (Icon: app/icon.ico). einrichten.bat: entfernt einmalig die Windows-Sicherheitswarnung (PowerShell Unblock-File ueber alle Dateien) und erstellt eine Desktop-Verknuepfung 'Immobilien-Manager' mit Icon. Startseite ohne Sidebar (body-Klasse start-mode): Begruessung nach Tageszeit ('Guten Morgen/Tag/Abend, Dominik - was moechtest du tun?'), 3 grosse Kacheln (Posteingang, Dashboard, Kontakte) und Dropdown 'Alle anderen Kapitel' fuer den Rest. Posteingang: grosse Drop-Zone (Klick oder Drag&Drop; Auswahl startet direkt, kein separater Button mehr), Formular-Ueberschrift 'Verbuchungsvorschlag - Ist das so richtig?', der Block 'Erkannter Text' ist entfernt (Text bleibt in der DB), Zusammenfuegen-Panel nur noch Zusammenfuegen oder Verwerfen. Farbwelt: neutrales Graphit mit Petrol-Akzenten statt Blau. 'Objekte & Einheiten' heisst jetzt 'Immobilienbestand': Einheiten-Tabelle und Einheiten-Button entfernt; die Objektliste zeigt vermietet?-Badge und Miete/Monat, Klick auf eine Zeile klappt die Flaechen aus. Vertrags-Seite aus der Sidebar entfernt: der Mietvertrag wird beim Mieter angelegt (Formular unter Mieter: Name + freie Einheit + Beginn + Kaltmiete + NK-VZ + Kaution -> Mieter plus Mietverhaeltnis mit Auto-Code, Einheit wird 'vermietet'); 'Mieteingang erfassen' und die Zahlungstabelle liegen jetzt ebenfalls unter Mieter. Mieter-Detailfenster: Nebenkosten-Stand (Vorauszahlungen des Mieters vs. umlagefaehige Kosten + Differenz, gruen/rot) und Unterlagen-Liste aus Ordner 05 (Titel enthaelt den Mietername) mit Oeffnen-Button. Steuerrelevante Belege (Haken 'Relevant fuer die Steuererklaerung') werden beim Einpflegen zusaetzlich kopiert nach Steuern/Belege-JJJJ (JJJJ aus Belegdatum) - so gibt es pro Jahr einen fertigen Uebergabe-Ordner fuer den Steuerberater. Dashboard-Jahresregler ab 2022, erster Eintrag 'Gesamte Zeit'. v1.8 (Zettel-Session 29.11.2026): (1) Desktop-Icon ersetzt: Haus mit Sonne und Euromuenzen (PIL-generiert, Groessen 16-256 px, app/icon.ico). (2) Startseite: Begruessung 'Guten Morgen/Tag/Abend, Dominik.' ohne Frage-Anhang, Nebensatz 'Hier ist eine Vorauswahl fuer dich.' schwaecher gestaltet, Scrollbar auf der Startseite entfernt. (3) KI-Statusanzeige: kurz 'KI OLLAMA' + Versionsdaten, gruene Umrandung mit gruenem Kaestchen und weissem Haeckchen; bei Problem rotes Kaestchen mit weissem Kreuz + 'OLLAMA-Problem' und darunter klein die Fehlerursache (setAiStatus). (4) KRITISCHER FIX: app.js enthielt tote Referenzen (handleFiles, clearPreview, aiQueue, combineFiles nicht definiert) und ein top-level renderDepotChart(data.entries) -> ReferenceError beim Laden legte die ganze App lahm; Upload-Logik neu (handleFiles mit Sofort-Vorschau via objectURL, ab 2 Dateien Zusammenfuegen-Panel, Einzeldatei direkt auslesen), defekte td-Bloecke in loadDepot/loadCosts/loadInsurances entfernt. (5) Dokumentenvorschau: nur sichtbar mit Datei, sonst leer; Videos (mp4/webm) im Vorschaukasten abspielbar. (6) Foto-Import: onnxruntime in requirements.txt ergaenzt (behebt 'Import error: ONNX Runtime is not installed'); JPEG & Fotodateien muessen akzeptiert werden (Grundtugend). (7) Gelber Posteingangs-Warnkasten: dezentes Gelb, kompakter, rotes Warndreieck-SVG klein vor dem Text. (8) Verbuchungsvorschlag: Feldreihenfolge Titel -> Dateiname -> Datum -> Kreditor -> Immobilie -> Ordner; Gimmick-Spruch 'Ollama hat ... gelesen - hier ist mein Verbuchungsvorschlag'. (9) Klassifizierung vor dem Verbuchen: KI entscheidet Rechnung/Geldfluss (gruen) oder kein Geldfluss (rot), Kaestchen klickbar und schalten die Ordnerliste um: gruen = Rechnungen/Versicherungen, rot = Urkunden/Objektdokumentation/Ausschreibungen/Mietverhaeltnisse; Steuer-/NK-Haken nur bei gruen. (10) Ordnerliste endgueltig ohne Zahlen: Urkunden (01), Objektdokumentation (02), Ausschreibungen (04), Mietverhaeltnisse (05), Rechnungen (06), Versicherungen (07); 00/03/08/99 aus der Auswahl entfernt (CATEGORIES/FOLDER_LABELS in db.py). v1.9 (Aufräumen + Reset 29.11.2026): (1) Dezente Hintergrund-Schattierungen: weiche radiale Eck-Verläufe (Petrol/Terrakotta, sehr dezent) auf body::before und body-Hintergrund, weichere Karten-Schatten - volleres Aussehen ohne Übertreibung. (2) Reset-Werkzeug für die Bearbeitungsphase: POST /api/admin/reset (erfordert exakte Bestätigung 'ALLES LOESCHEN'), leert alle 15 Tabellen (payments, costs, documents, leases, tenants, units, properties, rooms, depot, insurances, contacts, tasks, ai_examples, nk_abrechnungen, audit_log) + sqlite_sequence + Posteingangs-Dateien; die physischen Ablage-Ordner (00-08) bleiben unangetastet. Button in den Einstellungen (Gefahrenzone, doppelte Bestätigung inkl. Eintippen von ALLES LOESCHEN). (3) Regel ab Produktivstart (mit Dominik besprochen): Löschen künftig nur noch über schwere Umwege - Daten werden nur noch angepasst/korrigiert, nicht gelöscht; das Reset-Werkzeug wird zum Produktivstart entfernt bzw. stark gehärtet. (4) Empfohlene Befüll-Reihenfolge: erst Stammdatenregister (Immobilienbestand + Flächen, dann Mieter + Mietverträge, dann Versicherungen + Depot als Stammdaten), danach Kontostände/Zahlungen rückwirkend, erst dann laufende Belege über den Posteingang."),
] + []

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

# --- Versions-Upgrades: wirken auf die zusammengesetzten Texte (bei jeder Aenderung ergaenzen) ---
import re as _re

def _upgrade_text(t: str) -> str:
    t = t.replace("Version 1.1 · 28.11.2026", "Version 1.9 · 29.11.2026")

    t = _re.sub(
        r"\(2\) Dateinamen-Schema:.*?mit Dominik sprechen\.",
        "(2) Dateinamen-Schema: UMGESETZT 28.11.2026 (v1.2): je-Ordner-Muster aktiv "
        "(Standard JJJJ-MM-TT_Typ_Stichwort, Ordner 08: Einzahlung_MM-JJ_Stichwort bzw. "
        "Dividende/Auszahlung), editierbar im Freigabe-Dialog; Dominik bestätigt Muster beim Prüfen.",
        t, flags=_re.DOTALL)
    t = t.replace(
        "Fertig: Datenbank + lokale KI-Beleg-Workflow",
        "Fertig (v1.2): Word-Dateien (.docx) im KI-Eingang: Text wird gelesen, eingebettete Bilder "
        "automatisch extrahiert und als zusammengefügtes PDF mitabgelegt. Dokumente per 'Öffnen'-Button im "
        "Standardprogramm (Word) öffnen und per 'Version sichern' als versionierte Kopie (_v2, _v3 ...) "
        "ablegen – das Original wird nie überschrieben, Versionen erscheinen als verknüpfte Einträge. "
        "Dateinamen je Ordner: Standard 'JJJJ-MM-TT_Typ_Stichwort', Ordner 08 eigenes Muster "
        "('Einzahlung_MM-JJ_Stichwort', 'Dividende_MM-JJ_Stichwort', 'Auszahlung_...'), editierbar. "
        "Davor fertig: Datenbank + lokale KI-Beleg-Workflow")
    # --- v1.3/v1.4-Upgrade: Umbenennung, KI-Lernen, Datumsuhr, Datenordnererkennung ---
    t = t.replace("KI-Eingang", "Posteingang")
    t = t.replace(
        "(7) Physische Ablage (Windows-Explorer): UMGESETZT 28.11.2026",
        "(8) Datenordner-Standort: UMGESETZT 28.11.2026 (v1.4) - Dominiks Daten liegen in "
        "D:\\12345\\KI\\Immobilien-Manager-Daten. Erkennung in db.py::_find_data_dir in dieser "
        "Reihenfolge: (1) Zeigerdatei 'daten-ort.txt' im Programmordner, (2) Standardort "
        "C:\\Users\\<Name>\\Immobilien-Manager-Daten wenn dort immobilien.db liegt, "
        "(3) automatische Suche auf Laufwerken C:-H: bis 3 Ebenen Tiefe nach "
        "'Immobilien-Manager-Daten/immobilien.db', (4) Rueckfall: Standardort neu anlegen. "
        "Einstellungen-Seite schreibt die Zeigerdatei mit. "
        "(7) Physische Ablage (Windows-Explorer): UMGESETZT 28.11.2026")
    t = t.replace(
        "Davor fertig: Datenbank + lokale KI-Beleg-Workflow",
        "Fertig (v1.4): 'Posteingang' (vorher KI-Eingang) als eigene Gruppe ganz oben in der Sidebar. "
        "KI lernt mit: Jede Korrektur von Dominik beim Einpflegen wird als Lernbeispiel (Tabelle "
        "ai_examples) gespeichert und in den Prompt eingebaut - gleichartige Belege werden kuenftig "
        "automatisch richtig zugeordnet. Dokument-Vorschau rechts neben dem Formular (PDF/Bild direkt "
        "sichtbar zum Ablesen). Startseite mit Begruessung und Kacheln zu allen Modulen. Datumsuhr oben "
        "rechts (Live-Datum/Uhrzeit) als Basis fuer Erinnerungen: Dashboard-Panel 'Erinnerungen & "
        "Fristen' meldet u. a. faellige Nebenkostenabrechnungen (Frist 31.12. des Folgejahres; Zustell-" 
        "haekchen auf der Nebenkosten-Seite, Tabelle nk_abrechnungen) und ueberfaellige Aufgaben. "
        "Posteingang-Ordner-Regel: inbox/ muss leer bleiben; liegen Dateien drin (z. B. nach Abbruch), "
        "warnt die App und bietet 'Jetzt auslesen' oder 'Loeschen' (/api/inbox, /api/inbox/process, "
        "/api/inbox/delete). Vorschlagsformular: Felder Ordner, Titel, Datum (Brief-/Belegdatum), "
        "Kreditor, Immobilie (Zuordnung), Dateiname (editierbar) + zwei Haken 'Relevant fuer die "
        "Steuererklaerung' und 'Relevant fuer die Nebenkostenabrechnung' (wandern bei der Buchung in "
        "die Kosten); Dokumenttyp- und Betrag-Feld entfernt (Betrag bleibt intern gespeichert). "
        "Mehrere Dateien: Vorher-Frage 'Zusammenfuegen?' - Nein = jede Datei einzeln nacheinander "
        "(Warteschlange). +Buttons auf Versicherungen/Kosten/Depot entfernt (Pflege nur noch ueber den "
        "Posteingang); 'Neuer Kontakt' bleibt. Flaechen gehoeren zu Objekte & Einheiten: Klick auf "
        "eine Objektzeile klappt die Flaechen/Tabelle der Liegenschaft aus. "
        "Davor fertig (v1.2): Datenbank + lokale KI-Beleg-Workflow")
    t = t.replace(
        "Bei gescannten Dokumenten ohne Textebene wird bald die Bilderkennung ergaenzt",
        "UMGESETZT (v1.5): Foto-/Scan-PDFs und Bilder ohne Textebene werden jetzt lokal "
        "erkannt - OCR ueber 'rapidocr' (RapidAI, ab v2.0; die alten Paketnamen rapidocr-onnxruntime "
        "verlangen Python <3.12 und scheitern an Python 3.13 - wichtig fuer die "
        "Wiederherstellung! Alle 3 ONNX-Modelle sind im Wheel enthalten, keine Cloud, "
        "kein Zusatzprogramm), PDF-Seiten werden mit pypdfium2 in Bilder gerendert (200 dpi). "
        "Ablauf in extract_text: Textebene weniger als 20 Zeichen -> OCR-Fallback; reine "
        "Bilddateien immer OCR. Fehlermeldung mit Handlungsanweisung, wenn trotzdem kein "
        "Text erkennbar ist (unscharf/abgedunkelt).")
    return t

CONTENT = [(k, _upgrade_text(v)) for k, v in CONTENT]

paras = []
for kind, text in CONTENT:
    if kind == "h":
        paras.append(f'<w:p><w:pPr><w:spacing w:before="280" w:after="120"/></w:pPr>'
                     f'<w:r><w:rPr><w:b/><w:sz w:val="30"/></w:rPr><w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>')
    else:
        paras.append(f'<w:p><w:pPr><w:spacing w:after="140"/></w:pPr><w:r>'
                     f'<w:rPr><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>')

document_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:body>' + "".join(paras) +
    '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" '
    'w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>')

content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '</Types>')

rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/></Relationships>')

OUT.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", content_types)
    z.writestr("_rels/.rels", rels)
    z.writestr("word/document.xml", document_xml)

print("geschrieben:", OUT, OUT.stat().st_size, "Bytes")
