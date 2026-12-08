"""Datenbank-Layer: Schema-Initialisierung, Migration und Seed-Daten.

Ordner-Logik (Belegkategorien):
  00 Buchhaltung (Dashboard)   05 Mietverhaeltnisse / Mietakten
  01 Urkunden                  06 Rechnungen
  02 Objektdokumentation       07 Versicherungen
  03 Vorlagen & Formulare      08 Investmentdepot
  04 Ausschreibungen

Die Daten liegen bewusst AUSSERHALB des Programmordners, damit Updates
(Ordner loeschen / neues ZIP) Datenbank und Belege nie anfassen.
"""
import shutil
import sqlite3
import sys
from pathlib import Path

PROGRAM_ROOT = Path(__file__).resolve().parent.parent
DATA_MARKER = PROGRAM_ROOT / "daten-ort.txt"
_DEFAULT_DATA_DIR = Path.home() / "Immobilien-Manager-Daten"
LEGACY_DATA_DIR = PROGRAM_ROOT / "data"


def _find_data_dir() -> Path:
    """Findet den Datenordner in dieser Reihenfolge:
    1. Zeigerdatei 'daten-ort.txt' im Programmordner (Pfad in Zeile 1)
    2. Standardort im Benutzerordner (C:\\Users\\...\\Immobilien-Manager-Daten)
    3. automatische Suche auf allen Laufwerken (bis 3 Ebenen tief),
       damit ein umgezogener Datenordner (z. B. D:\\12345\\KI\\...) gefunden wird
    4. Rueckfallposition: Standardort (wird dann neu angelegt)
    """
    try:
        if DATA_MARKER.exists():
            p = Path(DATA_MARKER.read_text(encoding="utf-8").strip().strip('"'))
            if p.is_dir():
                return p
    except Exception:
        pass
    if (_DEFAULT_DATA_DIR / "immobilien.db").exists():
        return _DEFAULT_DATA_DIR
    if sys.platform == "win32":
        for letter in "CDEFGH":
            root = Path(letter + ":/")
            if not root.exists():
                continue
            for pattern in (
                "Immobilien-Manager-Daten/immobilien.db",
                "*/Immobilien-Manager-Daten/immobilien.db",
                "*/*/Immobilien-Manager-Daten/immobilien.db",
            ):
                for hit in root.glob(pattern):
                    return hit.parent
    return _DEFAULT_DATA_DIR


DATA_DIR = _find_data_dir()
DB_PATH = DATA_DIR / "immobilien.db"

SETTINGS_PATH = DATA_DIR / "einstellungen.json"

# Die physische Ablage (Windows-Explorer) ist die Quelle: Die Software zieht
# ihre Daten direkt aus den Ordnern 00-08 und 99 Allgemein.


def write_data_marker(path: Path) -> None:
    """Schreibt den Datenordner-Pfad als Zeigerdatei in den Programmordner."""
    try:
        DATA_MARKER.write_text(str(path), encoding="utf-8")
    except Exception:
        pass

FOLDER_ORDER = ["00", "01", "02", "03", "04", "05", "06", "07", "08", "99"]
# Aktive Ordner (Auswahl + Neuanlage). 00/03/08/99 werden NICHT mehr automatisch angelegt.
ACTIVE_FOLDERS = ["01", "02", "04", "05", "06", "07"]
LEGACY_FOLDER_PREFIXES = ("00 ", "03 ", "08 ", "99 ")
LEGACY_BARE_FOLDERS = ("00", "03", "08", "99")

SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,          -- IM01, IM02 ...
    name        TEXT NOT NULL,
    address     TEXT,
    city        TEXT,
    purchase_date TEXT,
    purchase_price REAL,
    notes       TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS units (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id  INTEGER NOT NULL REFERENCES properties(id),
    code         TEXT NOT NULL UNIQUE,         -- IM01-WE01 ...
    label        TEXT NOT NULL,                -- 'Wohnung 1', 'Gewerbe EG'
    area_m2      REAL,
    status       TEXT NOT NULL DEFAULT 'frei', -- frei / vermietet
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tenants (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL,
    email     TEXT,
    phone     TEXT,
    iban      TEXT,
    notes     TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS leases (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id      INTEGER NOT NULL REFERENCES units(id),
    tenant_id    INTEGER NOT NULL REFERENCES tenants(id),
    code         TEXT NOT NULL UNIQUE,         -- IM01-MV01
    start_date   TEXT,
    end_date     TEXT,
    notice_period_months INTEGER DEFAULT 3,
    rent_net     REAL,                          -- Kaltmiete EUR/Monat
    rent_nk      REAL,                          -- Nebenkosten-Vorauszahlung
    deposit      REAL,
    status       TEXT NOT NULL DEFAULT 'aktiv', -- aktiv / beendet / gekuendigt
    zahlungstermin TEXT,                        -- z. B. '3. Werktag im Voraus'
    note         TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS payments (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    buchungs_id TEXT,                          -- E-0001 ... (Geldeingang, einzeln, nie zusammengefasst)
    lease_id  INTEGER REFERENCES leases(id),   -- leer bei Kapitalertraegen ohne Immobilienbezug
    date      TEXT NOT NULL,                   -- Datum Geldeingang (wie auf Kontoauszug)
    bereich   TEXT DEFAULT 'Vermietung',       -- Vermietung / Kapitalertraege / Steuererstattung / Sonstiges
    kind      TEXT,                            -- Einnahmenart: Miete / Nebenkosten / Kaution / Sonstiges
    zahler    TEXT,                            -- Zahler / Herkunft
    fuer_monat TEXT,                           -- Monat, fuer den die Zahlung gilt
    amount    REAL NOT NULL,
    status    TEXT NOT NULL DEFAULT 'gegangen',-- gegangen / ruecklaeufig / offen
    note      TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    folder     TEXT NOT NULL,                  -- 00 Buchhaltung ... 08 Investmentdepot
    doc_type   TEXT,                           -- Urkunde / Rechnung / Vertrag / Foto ...
    title      TEXT NOT NULL,
    file_path  TEXT,
    ocr_text   TEXT,
    ai_status  TEXT NOT NULL DEFAULT 'approved', -- draft / approved / rejected
    amount     REAL,
    doc_date   TEXT,
    creditor   TEXT,
    parent_id  INTEGER,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS costs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    buchungs_id  TEXT,                          -- A-0001 ...
    date         TEXT NOT NULL,                 -- Belegdatum
    pay_date     TEXT,                          -- Zahlungsdatum
    creditor     TEXT,
    rechnungsnummer TEXT,
    description  TEXT,
    amount       REAL NOT NULL,                 -- brutto
    vat_rate     REAL DEFAULT 19.0,
    vat_amount   REAL,
    beleg_status TEXT DEFAULT 'vorhanden',      -- vorhanden / fehlt (Eigenbeleg) / folgt
    category     TEXT NOT NULL DEFAULT 'Sonstiges',
    property_id  INTEGER NOT NULL REFERENCES properties(id),
    unit_id      INTEGER REFERENCES units(id),
    document_id  INTEGER REFERENCES documents(id),
    note         TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rooms (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id  INTEGER NOT NULL REFERENCES properties(id),
    liegenschaft TEXT,                          -- 'Goethestraße 3', 'Goethestraße 4'
    flur         TEXT,
    flurstueck   TEXT,
    raum         TEXT NOT NULL,
    flaeche      REAL,
    anrechnung   REAL DEFAULT 1.0,              -- Faktor (z. B. 0.25 bei Terrasse)
    bemerkung    TEXT
);

CREATE TABLE IF NOT EXISTS depot (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,                 -- Wertpapier
    isin         TEXT,
    anzahl       REAL,                          -- negativ bei Verkauf
    buchungsdatum TEXT,                         -- Kaufdatum (bei Verkauf: Verkaufsdatum)
    kaufwert     REAL,                          -- negativ bei Verkauf
    kurs         REAL,
    aktueller_wert REAL,
    stand_per    TEXT,
    bemerkung    TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT DEFAULT (datetime('now')),
    what      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL DEFAULT 'Sonstiges',  -- Handwerker / Firma / Behoerde / Versicherung / Notar
    name       TEXT NOT NULL,
    company    TEXT,
    email      TEXT,
    phone      TEXT,
    street     TEXT,
    zip        TEXT,
    city       TEXT,
    notes      TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS insurances (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    company      TEXT NOT NULL,                 -- Versicherer
    art          TEXT,                          -- Wohngebäude, Rechtsschutz ...
    nummer       TEXT,                          -- Versicherungsnummer
    property_id  INTEGER REFERENCES properties(id),
    start_date   TEXT,
    end_date     TEXT,                          -- Zeitraum / Laufzeit
    praemie      REAL,                          -- Jahresprämie
    zahlungsweise TEXT,                         -- jährlich / halbjährlich / monatlich
    status       TEXT NOT NULL DEFAULT 'aktiv', -- aktiv / erloschen
    notes        TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tasks (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    title     TEXT NOT NULL,
    due_date  TEXT,
    done      INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ai_examples (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    original   TEXT NOT NULL,   -- KI-Vorschlag (JSON)
    corrected  TEXT NOT NULL,   -- Korrektur des Besitzers (JSON)
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS nk_abrechnungen (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    year          INTEGER NOT NULL UNIQUE,
    zugestellt    INTEGER NOT NULL DEFAULT 0,
    zugestellt_am TEXT,
    note          TEXT
);
"""

CATEGORIES = [
    ("01", "Urkunden"),
    ("02", "Objektdokumentation"),
    ("04", "Ausschreibungen"),
    ("05", "Mietverhältnisse / Mietakten"),
    ("06", "Rechnungen"),
    ("07", "Versicherungen"),
]


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: list) -> None:
    """Fuegt fehlende Spalten hinzu (Bestandsdatenbanken bleiben nutzbar)."""
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name, ddl in columns:
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


FOLDER_LABELS = {
    "01": "01 Urkunden",
    "02": "02 Objektdokumentation",
    "04": "04 Ausschreibungen",
    "05": "05 Mietverhältnisse - Mieterakten",
    "06": "06 Rechnungen",
    "07": "07 Versicherungen",
}


def folder_dir(folder_code: str) -> Path:
    """Physischer Ordner für einen Ordner-Code (wird bei Bedarf angelegt)."""
    d = DATA_DIR / FOLDER_LABELS.get(folder_code, folder_code)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _ensure_physical_folders() -> None:
    """Legt die physische Ordnerstruktur an (Windows-Explorer), falls sie fehlt.

    Nur die 6 aktiven Ordner werden angelegt. Alte, KOMPLETT LEERE Zusatzordner
    (00/03/08/99) werden beim Start entfernt, damit die Ablage aufgeraeumt bleibt."""
    for code in ACTIVE_FOLDERS:
        d = DATA_DIR / FOLDER_LABELS.get(code, code)
        d.mkdir(parents=True, exist_ok=True)
    # Aufraeumen: leere Alt-Ordner (00/03/08/99) entfernen - mit und ohne Namenszusatz
    for d in DATA_DIR.iterdir():
        if d.is_dir() and (d.name.startswith(LEGACY_FOLDER_PREFIXES) or d.name in LEGACY_BARE_FOLDERS):
            try:
                if not any(d.iterdir()):
                    d.rmdir()
            except OSError:
                pass  # nicht leer oder gesperrt -> unangetastet lassen


def get_setting(key: str, default: str = "") -> str:
    if SETTINGS_PATH.exists():
        import json
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8")).get(key, default)
        except Exception:
            return default
    return default


def set_setting(key: str, value: str) -> None:
    import json
    data = {}
    if SETTINGS_PATH.exists():
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data[key] = value
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def init_db() -> None:
    """Legt Tabellen an, migriert alte Bestaende und befuellt Beispieldaten."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    legacy_db = LEGACY_DATA_DIR / "immobilien.db"
    if not DB_PATH.exists() and legacy_db.exists():
        shutil.copy2(legacy_db, DB_PATH)
        legacy_inbox = LEGACY_DATA_DIR / "inbox"
        if legacy_inbox.exists():
            shutil.copytree(legacy_inbox, DATA_DIR / "inbox", dirs_exist_ok=True)

    conn = get_connection()
    conn.executescript(SCHEMA)
    _ensure_physical_folders()
    for code in FOLDER_ORDER:
        folder_dir(code)

    _ensure_columns(conn, "properties", [
        ("plz", "TEXT"),
        ("finanzierung", "TEXT"),
        ("flur", "TEXT"),
        ("flurstueck", "TEXT"),
        ("grundstueck_flaeche", "REAL"),
        ("wohnflaeche", "REAL"),
        ("zimmer", "INTEGER"),
        ("garagenstellplaetze", "INTEGER"),
        ("kreditsumme", "REAL"),
        ("eigenkapital", "REAL"),
        ("zinssatz", "REAL"),
        ("eff_zinssatz", "REAL"),
        ("laufzeit_jahre", "INTEGER"),
    ])
    _ensure_columns(conn, "documents", [
        ("tenant_id", "INTEGER"),
    ])
    _ensure_columns(conn, "tenants", [
        ("code", "TEXT"),
        ("name2", "TEXT"),
        ("mietvertrag_doc_id", "INTEGER"),
        ("property_id", "INTEGER"),
        ("einzugsdatum", "TEXT"),
        ("auszugsdatum", "TEXT"),
        ("mietbeginn", "TEXT"),
        ("mietende", "TEXT"),
        ("kaltmiete", "REAL"),
        ("betriebskosten", "REAL"),
        ("kaution", "REAL"),
        ("mieterhoehung", "TEXT"),
        ("staffelmieten", "TEXT"),
        ("email2", "TEXT"),
        ("phone2", "TEXT"),
        ("geburtsdatum", "TEXT"),
        ("geburtsort", "TEXT"),
        ("geburtsdatum2", "TEXT"),
        ("geburtsort2", "TEXT"),
    ])
    _ensure_columns(conn, "documents", [
        ("amount", "REAL"),
        ("doc_date", "TEXT"),
        ("creditor", "TEXT"),
        ("parent_id", "INTEGER"),
        ("steuerlich", "INTEGER DEFAULT 0"),
        ("nk_relevant", "INTEGER DEFAULT 0"),
        ("property_id", "INTEGER"),
    ])
    _ensure_columns(conn, "costs", [
        ("buchungs_id", "TEXT"),
        ("pay_date", "TEXT"),
        ("rechnungsnummer", "TEXT"),
        ("description", "TEXT"),
        ("vat_amount", "REAL"),
        ("beleg_status", "TEXT DEFAULT 'vorhanden'"),
    ])
    _ensure_columns(conn, "payments", [
        ("buchungs_id", "TEXT"),
        ("bereich", "TEXT DEFAULT 'Vermietung'"),
        ("zahler", "TEXT"),
        ("fuer_monat", "TEXT"),
        ("kind", "TEXT"),
    ])
    _ensure_columns(conn, "leases", [
        ("zahlungstermin", "TEXT"),
        ("note", "TEXT"),
    ])
    _ensure_columns(conn, "costs", [
        ("steuerlich", "INTEGER DEFAULT 0"),
        ("nk_relevant", "INTEGER DEFAULT 0"),
    ])

    conn.commit()
    conn.close()
