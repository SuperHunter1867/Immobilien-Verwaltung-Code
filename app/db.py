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
    ("00", "Buchhaltung (Dashboard)"),
    ("01", "Urkunden"),
    ("02", "Objektdokumentation"),
    ("03", "Mietunterlagen, Vorlagen & Formulare"),
    ("04", "Ausschreibungen"),
    ("05", "Mietverhältnisse / Mietakten"),
    ("06", "Rechnungen"),
    ("07", "Versicherungen (aktiv / erloschen / Protokolle)"),
    ("08", "Investmentdepot (Einzahlung / Auszahlung / Dividende)"),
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
    "00": "00 Buchhaltung",
    "01": "01 Urkunden",
    "02": "02 Objektdokumentation",
    "03": "03 Mietunterlagen - Vorlagen & Formulare",
    "04": "04 Ausschreibungen",
    "05": "05 Mietverhältnisse - Mieterakten",
    "06": "06 Rechnungen",
    "07": "07 Versicherungen",
    "08": "08 Investment - Depot",
    "99": "99 Allgemein",
}


def folder_dir(folder_code: str) -> Path:
    """Physischer Ordner für einen Ordner-Code (wird bei Bedarf angelegt)."""
    d = DATA_DIR / FOLDER_LABELS.get(folder_code, folder_code)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _ensure_physical_folders() -> None:
    """Legt die physische Ordnerstruktur an (Windows-Explorer), falls sie fehlt."""
    for code in FOLDER_ORDER:
        d = DATA_DIR / FOLDER_LABELS.get(code, code)
        d.mkdir(parents=True, exist_ok=True)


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

    if conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO properties (code, name, address, city) VALUES (?,?,?,?)",
            ("IM01", "EFH Goethestraße 4", "Goethe-Straße 4, OT Derben", "39317 Elbe-Parey"),
        )
        conn.execute(
            "INSERT INTO units (property_id, code, label, area_m2, status) VALUES (?,?,?,?,?)",
            (1, "IM01-WE01", "Einfamilienhaus", None, "frei"),
        )
    else:
        conn.execute(
            "UPDATE properties SET name=?, address=?, city=? "
            "WHERE code='IM01' AND address='Musterweg 1'",
            ("EFH Goethestraße 4", "Goethe-Straße 4, OT Derben", "39317 Elbe-Parey"),
        )

    if conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
        rooms_seed = [
            (1, "Goethestraße 3", "1", "79/8", "Windfang", 6.56, 1.0, "2 Stellplätze an dieser Liegenschaft"),
            (1, "Goethestraße 3", "1", "79/8", "Küche", 9.92, 1.0, ""),
            (1, "Goethestraße 3", "1", "79/8", "Bad", 5.34, 1.0, ""),
            (1, "Goethestraße 3", "1", "79/8", "Wohnraum", 21.92, 1.0, ""),
            (1, "Goethestraße 4", "1", "79/9", "Wohnraum", 36.70, 1.0, "1 Stellplatz an dieser Liegenschaft"),
            (1, "gemeinsam", "", "", "Terrasse", 18.59, 0.25, "gemeinsam, Anrechnung 25 %"),
        ]
        conn.executemany(
            "INSERT INTO rooms (property_id, liegenschaft, flur, flurstueck, raum, flaeche, "
            "anrechnung, bemerkung) VALUES (?,?,?,?,?,?,?,?)", rooms_seed
        )

    if conn.execute("SELECT COUNT(*) FROM depot").fetchone()[0] == 0:
        etf = "FTSE All-World High Dividend Yield USD (Dist)"
        depot_seed = [
            (etf, "IE00B8GKDB10", 2400.0, "2025-12-02", 2400.0, None, None, None, "Sparplan: Kaltmieten Sep-Okt-Nov 2025"),
            (etf, "IE00B8GKDB10", 1600.0, "2026-01-02", 1600.0, None, None, None, "Sparplan: Dez 2025 + Jan 2026"),
            (etf, "IE00B8GKDB10", 800.0, "2026-02-02", 800.0, None, None, None, "Sparplan: Feb 2026"),
            (etf, "IE00B8GKDB10", 5000.0, "2026-03-02", 5000.0, None, None, None, "Steuererstattung 2024 (V+V-Anteil)"),
            (etf, "IE00B8GKDB10", 1.0, "2026-04-02", 1.0, None, None, None, "ohne Zuordnung"),
            (etf, "IE00B8GKDB10", -4000.0, "2026-05-07", -4000.0, None, None, None, "VERKAUF: Bruttogewinn 330,61, Teilfreistellung 99,18, steuerpflichtig 231,43"),
        ]
        conn.executemany(
            "INSERT INTO depot (name, isin, anzahl, buchungsdatum, kaufwert, kurs, "
            "aktueller_wert, stand_per, bemerkung) VALUES (?,?,?,?,?,?,?,?,?)", depot_seed
        )

    if conn.execute("SELECT COUNT(*) FROM insurances").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO insurances (company, art, nummer, property_id, status, notes) "
            "VALUES (?,?,?,?,?,?)",
            [
                ("Allianz Versicherungs-AG", "Wohngebäude", "AS-61982331", 1, "aktiv", ""),
                ("ARAG SE", None, None, 1, "aktiv", ""),
                ("ARAG SE", None, None, 1, "erloschen", "früheres Vertragsverhältnis"),
            ],
        )

    if conn.execute("SELECT COUNT(*) FROM tenants").fetchone()[0] == 0:
        cur = conn.execute(
            "INSERT INTO tenants (name) VALUES (?)",
            ("René König, Vanessa Hannawald",),
        )
        conn.execute(
            "INSERT INTO leases (unit_id, tenant_id, code, start_date, rent_net, rent_nk, "
            "status, zahlungstermin, note) VALUES (1, ?, 'IM01-MV01', '2025-09-01', 800, 200, "
            "'gekuendigt', '3. Werktag im Voraus', "
            "'Indexmiete §557b BGB (§9 Vertrag); Zahlungsausfall; fristlose Kündigung 04/2026; "
            "Einzug auf Trade-Republic-Konto')",
            (cur.lastrowid,),
        )
        conn.execute("UPDATE units SET status='frei' WHERE id=1")

    conn.commit()
    conn.close()
