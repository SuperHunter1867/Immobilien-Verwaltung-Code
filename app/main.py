"""Immobilien-Manager – lokales Backend (Etappe 1).

Alles laeuft auf dem eigenen Rechner: SQLite-Datenbank, keine Cloud,
keine Datenuebertragung nach draussen.
"""
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from db import get_connection, init_db

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Immobilien-Manager", version="0.1.0")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


# ---------------------------------------------------------------- Helfer
def to_dicts(rows):
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- Dashboard
@app.get("/api/dashboard")
def dashboard():
    conn = get_connection()
    try:
        props = conn.execute("SELECT COUNT(*) c FROM properties").fetchone()["c"]
        units = conn.execute("SELECT COUNT(*) c FROM units").fetchone()["c"]
        leased = conn.execute(
            "SELECT COUNT(*) c FROM units WHERE status='vermietet'"
        ).fetchone()["c"]
        active_leases = conn.execute(
            "SELECT COUNT(*) c FROM leases WHERE status='aktiv'"
        ).fetchone()["c"]
        monthly = conn.execute(
            "SELECT COALESCE(SUM(rent_net + COALESCE(rent_nk,0)),0) s "
            "FROM leases WHERE status='aktiv'"
        ).fetchone()["s"]
        open_docs = conn.execute(
            "SELECT COUNT(*) c FROM documents WHERE ai_status='draft'"
        ).fetchone()["c"]
        return {
            "properties": props,
            "units": units,
            "units_total": units,
            "units_leased": leased,
            "active_leases": active_leases,
            "monthly_rent": monthly,
            "open_documents": open_docs,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- Objekte
class PropertyIn(BaseModel):
    code: str
    name: str
    address: str | None = None
    city: str | None = None
    purchase_date: str | None = None
    purchase_price: float | None = None


@app.get("/api/properties")
def list_properties():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, code, name, address, city, purchase_date, purchase_price "
            "FROM properties ORDER BY code"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


@app.post("/api/properties", status_code=201)
def create_property(p: PropertyIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO properties (code, name, address, city, purchase_date, purchase_price) "
            "VALUES (?,?,?,?,?,?)",
            (p.code, p.name, p.address, p.city, p.purchase_date, p.purchase_price),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Einheiten
@app.get("/api/units")
def list_units(property_id: int | None = None):
    conn = get_connection()
    try:
        if property_id:
            rows = conn.execute(
                "SELECT * FROM units WHERE property_id=? ORDER BY code", (property_id,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM units ORDER BY code").fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


@app.post("/api/units", status_code=201)
def create_unit(u: dict):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO units (property_id, code, label, area_m2, status) "
            "VALUES (?,?,?,?,?)",
            (
                u["property_id"],
                u["code"],
                u.get("label", ""),
                u.get("area_m2"),
                u.get("status", "frei"),
            ),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Mieter
@app.get("/api/tenants")
def list_tenants():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, email, phone, iban FROM tenants ORDER BY name"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class TenantIn(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    iban: str | None = None


@app.post("/api/tenants", status_code=201)
def create_tenant(t: TenantIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO tenants (name, email, phone, iban) VALUES (?,?,?,?)",
            (t.name, t.email, t.phone, t.iban),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Vertr\u00e4ge
@app.get("/api/leases")
def list_leases():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT l.id, l.code, l.start_date, l.end_date, l.rent_net, l.rent_nk, "
            "l.status, u.code AS unit_code, t.name AS tenant_name "
            "FROM leases l "
            "JOIN units u ON u.id = l.unit_id "
            "JOIN tenants t ON t.id = l.tenant_id "
            "ORDER BY l.code"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class LeaseIn(BaseModel):
    unit_id: int
    tenant_id: int
    code: str
    start_date: str | None = None
    end_date: str | None = None
    rent_net: float | None = None
    rent_nk: float | None = None
    deposit: float | None = None


@app.post("/api/leases", status_code=201)
def create_lease(l: LeaseIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO leases (unit_id, tenant_id, code, start_date, end_date, "
            "rent_net, rent_nk, deposit, status) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                l.unit_id,
                l.tenant_id,
                l.code,
                l.start_date,
                l.end_date,
                l.rent_net,
                l.rent_nk,
                l.deposit,
                "aktiv",
            ),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Dokumente
@app.get("/api/documents")
def list_documents():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, folder, doc_type, title, ai_status FROM documents ORDER BY id DESC"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


# ---------------------------------------------------------------- Statisch
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
