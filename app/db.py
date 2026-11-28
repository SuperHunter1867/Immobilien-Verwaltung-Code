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
from pathlib import Path

DATA_DIR = Path.home() / "Immobilien-Manager-Daten"
DB_PATH = DATA_DIR / "immobilien.db"
LEGACY_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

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
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS payments (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    lease_id  INTEGER NOT NULL REFERENCES leases(id),
    date      TEXT NOT NULL,
    kind      TEXT NOT NULL,                   -- Miete / Nebenkosten / Kaution / Sonstiges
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
    date         TEXT NOT NULL,
    creditor     TEXT,
    amount       REAL NOT NULL,
    vat_rate     REAL DEFAULT 19.0,
    category     TEXT NOT NULL DEFAULT 'Sonstiges',
    property_id  INTEGER NOT NULL REFERENCES properties(id),
    unit_id      INTEGER REFERENCES units(id),
    document_id  INTEGER REFERENCES documents(id),
    note         TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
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

CREATE TABLE IF NOT EXISTS tasks (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    title     TEXT NOT NULL,
    due_date  TEXT,
    done      INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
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

    _ensure_columns(conn, "documents", [
        ("amount", "REAL"),
        ("doc_date", "TEXT"),
        ("creditor", "TEXT"),
        ("parent_id", "INTEGER"),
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
    conn.commit()
    conn.close()
