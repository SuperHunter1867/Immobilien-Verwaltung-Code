"""Immobilien-Manager – lokales Backend.

Alles laeuft auf dem eigenen Rechner: SQLite-Datenbank und lokale KI
(Ollama unter 127.0.0.1). Keine Cloud, keine Datenuebertragung nach draussen.

Ordner-Logik der Belegkategorien:
  00 Buchhaltung   01 Urkunden   02 Objektdokumentation
  03 Vorlagen      04 Ausschreibungen   05 Mietverhaeltnisse
  06 Rechnungen    07 Versicherungen    08 Investmentdepot
"""
import email
import shutil
import json
import re
from datetime import datetime
from email import policy
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader, PdfWriter
from pydantic import BaseModel

from db import CATEGORIES, DATA_DIR, FOLDER_LABELS, PROGRAM_ROOT, _ensure_physical_folders, folder_dir, get_connection, get_setting, init_db, set_setting, write_data_marker

STATIC_DIR = Path(__file__).parent / "static"
INBOX_DIR = DATA_DIR / "inbox"

OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_MODELS = ["llama3.1:8b", "llama3.2:3b"]

APP_VERSION = "1.10.1"

app = FastAPI(title="Immobilien-Manager", version=APP_VERSION)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    _ensure_physical_folders()


# ---------------------------------------------------------------- Helfer
def to_dicts(rows):
    return [dict(r) for r in rows]


FOLDER_CODES = {code: label for code, label in CATEGORIES}

COST_CATEGORIES = [
    "Nebenkosten",
    "Instandhaltung",
    "Verwaltung",
    "Versicherung",
    "Steuern & Abgaben",
    "Sonstiges",
]


# ---------------------------------------------------------------- KI / Ollama
def ollama_running() -> bool:
    try:
        httpx.get(OLLAMA_URL + "/api/tags", timeout=3)
        return True
    except Exception:
        return False


def ollama_version() -> str | None:
    try:
        resp = httpx.get(OLLAMA_URL + "/api/version", timeout=3)
        return resp.json().get("version")
    except Exception:
        return None


def ollama_model_available() -> bool:
    try:
        resp = httpx.get(OLLAMA_URL + "/api/tags", timeout=3)
        installed = {m.get("name", "").split(":")[0] for m in resp.json().get("models", [])}
        return any(m.split(":")[0] in installed for m in OLLAMA_MODELS)
    except Exception:
        return False


@app.get("/api/ai/status")
def ai_status():
    running = ollama_running()
    return {
        "ollama_running": running,
        "model_available": ollama_model_available() if running else False,
        "model": OLLAMA_MODELS[0],
        "fallback_model": OLLAMA_MODELS[1],
        "ollama_version": ollama_version(),
        "app_version": APP_VERSION,
    }


def unique_path(p: Path) -> Path:
    """Haengt bei Namenskollision -2, -3 ... an, statt zu ueberschreiben oder abzubrechen."""
    if not p.exists():
        return p
    n = 2
    while True:
        cand = p.with_name(f"{p.stem}-{n}{p.suffix}")
        if not cand.exists():
            return cand
        n += 1


def sanitize_filename(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]+', "-", name).strip(". -")
    return (name[:80] or "dokument").strip()


def combine_to_pdf(paths: list, out_path: Path) -> Path:
    """Heftet mehrere PDFs/Bilder zu EINEM PDF zusammen (z. B. Vorder-/Rueckseite einer Urkunde)."""
    writer = PdfWriter()
    tmp_files = []
    for p in paths:
        if p.suffix.lower() == ".pdf":
            for page in PdfReader(str(p)).pages:
                writer.add_page(page)
        else:
            from PIL import Image
            img = Image.open(p).convert("RGB")
            tmp = out_path.parent / (out_path.stem + f"-img-{p.stem}.pdf")
            img.save(tmp, "PDF", resolution=150)
            tmp_files.append(tmp)
            for page in PdfReader(str(tmp)).pages:
                writer.add_page(page)
    with open(out_path, "wb") as f:
        writer.write(f)
    for t in tmp_files:
        t.unlink(missing_ok=True)
    return out_path


_OCR_ENGINE = None


def ocr_engine():
    """Lokale Bilderkennung (RapidOCR) - Modelle liegen im Paket, keine Cloud."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        try:
            from rapidocr import RapidOCR
        except ImportError:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError:
                raise HTTPException(
                    503,
                    "Die Bilderkennung (OCR) fehlt. Bitte die Software schliessen und "
                    "Immobilien-Manager.bat erneut ausfuehren - sie installiert alles automatisch "
                    "(inklusive onnxruntime). Falls das fehlschlaegt: Screenshot des schwarzen "
                    "Fensters an den Chat senden.",
                )
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def ocr_image_file(path: Path) -> str:
    result = ocr_engine()(str(path))
    if hasattr(result, "txts") and result.txts:
        return "\n".join(result.txts).strip()
    if isinstance(result, tuple) and result[0]:
        return "\n".join(item[1] for item in result[0]).strip()
    return ""


def pdf_ocr_text(path: Path) -> str:
    """Foto-/Scan-PDF ohne Textebene: Seiten rendern und lokal erkennen."""
    import tempfile

    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    out = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(len(pdf)):
            page = pdf[i]
            img = page.render(scale=200 / 72).to_pil()
            p = Path(td) / f"seite-{i + 1}.png"
            img.save(p)
            out.append(ocr_image_file(p))
    return "\n".join(t for t in out if t).strip()


def extract_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
        if len(text) < 20:
            ocr_text = pdf_ocr_text(file_path)
            if ocr_text:
                return ocr_text
            raise HTTPException(
                422,
                "Das PDF enthaelt keine Textebene (Foto/Scan) und die Bilderkennung "
                "konnte keinen Text finden. Moegliche Ursachen: sehr unscharfes oder "
                "abgedunkeltes Foto. Bitte noch einmal abfotografieren (hell, gerade, "
                "ganze Seite) oder als PDF mit Textebene speichern.",
            )
        return text
    if suffix == ".eml":
        msg = email.message_from_bytes(file_path.read_bytes(), policy=policy.default)
        lines = [
            f"Betreff: {msg['Subject']}",
            f"Von: {msg['From']}",
            f"Datum: {msg['Date']}",
            "",
        ]
        body = msg.get_body(preferencelist=("plain",))
        if body is not None:
            lines.append(body.get_content())
        return "\n".join(lines).strip()
    if suffix == ".msg":
        try:
            import extract_msg
            m = extract_msg.Message(str(file_path))
            return f"Betreff: {m.subject}\nVon: {m.sender}\nDatum: {m.date}\n\n{m.body}".strip()
        except ImportError:
            raise HTTPException(
                422,
                ".msg-Dateien benoetigen das Paket extract-msg. Bitte alternativ die E-Mail "
                "aus Outlook als .eml herunterladen (Outlook Web: Herunterladen) oder als PDF drucken.",
            )
    if suffix in (".txt", ".md", ".csv"):
        return file_path.read_text(encoding="utf-8", errors="ignore").strip()
    if suffix in (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
        text = ocr_image_file(file_path)
        if not text:
            raise HTTPException(
                422,
                "In der Bilddatei wurde kein Text erkannt. Bitte Foto pruefen "
                "(hell, scharf, ganze Seite) oder als PDF ablegen.",
            )
        return text
    raise HTTPException(415, f"Dateityp {suffix} wird noch nicht unterstuetzt (PDF, TXT, CSV).")


def build_prompt(text: str) -> str:
    folder_list = "\n".join(f"{code} = {label}" for code, label in CATEGORIES)
    conn = get_connection()
    props = [r["code"] for r in conn.execute("SELECT code FROM properties")]
    units = [r["code"] for r in conn.execute("SELECT code FROM units")]
    examples = conn.execute(
        "SELECT original, corrected FROM ai_examples ORDER BY id DESC LIMIT 8"
    ).fetchall()
    conn.close()
    example_lines = []
    for ex in examples:
        try:
            o = json.loads(ex["original"])
            c = json.loads(ex["corrected"])
        except Exception:
            continue
        example_lines.append(
            f"Beispiel: aehnliches Dokument war vom Typ '{o.get('doc_type')}' in Ordner {o.get('folder')} "
            f"(Titel '{o.get('title')}'). Korrektur des Besitzers: Typ '{c.get('doc_type')}' "
            f"Ordner {c.get('folder')}, Titel '{c.get('title')}', Kreditor '{c.get('creditor') or '-'}'. "
            "Ordne gleichartige Dokumente genauso zu."
        )
    examples_block = ("\n".join(example_lines) + "\n\n") if example_lines else ""
    return f"""Du bist ein Assistent fuer Immobilienverwaltung. Analysiere das folgende Dokument und antworte AUSSCHLIESSLICH mit JSON (kein weiterer Text).

Erlaubte Ordner-Codes:
{folder_list}

Bekannte Immobilien: {', '.join(props) or 'keine'}
Bekannte Einheiten: {', '.join(units) or 'keine'}

{examples_block}Gelernte Zuordnungen des Besitzers haben Vorrang.

Antworte mit diesem JSON-Schema:
{{
  "doc_type": "Kurztyp wie Rechnung, Kontoauszug, Vertrag, Urkunde, Versicherung, Foto",
  "folder": "Ordner-Code 00 bis 08",
  "title": "kurzer sprechender Titel",
  "creditor": "Absender/Kreditor oder null",
  "amount": "Betrag als Zahl oder null",
  "doc_date": "Datum als JJJJ-MM-TT oder null"
}}

Dokumenttext:
---
{text[:6000]}
---"""


def parse_ai_json(content: str) -> dict:
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise ValueError("Kein JSON in der KI-Antwort")
    data = json.loads(match.group(0))
    folder = str(data.get("folder") or "").strip()
    if folder not in FOLDER_CODES:
        # Unklar: erster gueltiger Ordner (KI-Vorschlag wird von Dominik sowieso geprueft)
        folder = CATEGORIES[0][0]
    amount = data.get("amount")
    try:
        amount = float(str(amount).replace(",", ".").replace("EUR", "").strip()) if amount else None
    except ValueError:
        amount = None
    doc_date = data.get("doc_date") or None
    if doc_date:
        doc_date = str(doc_date)[:10]
    return {
        "doc_type": data.get("doc_type") or "Dokument",
        "folder": folder,
        "title": data.get("title") or "Unbenanntes Dokument",
        "creditor": data.get("creditor") or None,
        "amount": amount,
        "doc_date": doc_date,
    }


@app.post("/api/ai/extract")
async def ai_extract(files: list[UploadFile] = File(...)):
    try:
        return await _ai_extract_impl(files)
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            500,
            f"Unerwarteter Fehler beim Verarbeiten der Datei: {type(exc).__name__}: {exc}. "
            "Bitte Screenshot des schwarzen Fensters (Konsole) an den Chat senden.",
        )


async def _ai_extract_impl(files: list[UploadFile] = File(...)):
    if not ollama_running():
        raise HTTPException(
            503,
            "Ollama laeuft nicht. Bitte Ollama starten (Startmenue -> Ollama) "
            "und das Modell laden: ollama pull llama3.2:3b",
        )

    if len(files) > 1:
        saved = []
        for f in files:
            suffix = Path(f.filename or "datei").suffix.lower() or ".pdf"
            tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-part{len(saved)}" + suffix)
            tmp.write_bytes(await f.read())
            saved.append(tmp)
        combined_name = "combined-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".pdf"
        combined_path = INBOX_DIR / combined_name
        combine_to_pdf(saved, combined_path)
        for s in saved:
            s.unlink()
        target = combined_path
    else:
        file = files[0]
        suffix = Path(file.filename or "datei").suffix.lower() or ".pdf"
        safe_name = datetime.now().strftime("%Y%m%d-%H%M%S") + suffix
        target = INBOX_DIR / safe_name
        content = await file.read()
        target.write_bytes(content)

    return _process_target(target, len(files))


def _process_target(target: Path, n_files: int) -> dict:
    """Kern des KI-Eingangs: Datei auslesen, KI-Vorschlag, Entwurf in der DB.
    Wird vom Upload und vom Posteingang-Nachholen benutzt."""
    VIDEO_SUFFIXES = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv")
    if target.suffix.lower() in VIDEO_SUFFIXES:
        conn = get_connection()
        try:
            cur = conn.execute(
                "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status) "
                "VALUES (?,?,?,?,?,?)",
                ("02", "Video", target.stem, str(target), "", "draft"),
            )
            conn.commit()
            return {
                "id": cur.lastrowid, "folder": "02", "doc_type": "Video",
                "title": target.stem, "creditor": None, "amount": None, "doc_date": None,
                "folder_label": FOLDER_CODES["02"], "preview": "(Video – keine Texterkennung)",
                "file_path": str(target), "combined": False, "attachments": 0,
                "suggested_filename": sanitize_filename(target.stem),
            }
        finally:
            conn.close()

    BILD_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff")
    if target.suffix.lower() in BILD_SUFFIXES:
        # Grundtugend: Fotos werden IMMER akzeptiert. Scheitert die Texterkennung,
        # bleibt der Entwurf ohne Vorschlag und Dominik fuellt von Hand nach.
        try:
            text = extract_text(target)
        except Exception:
            text = ""
        if not text:
            conn = get_connection()
            try:
                cur = conn.execute(
                    "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status) "
                    "VALUES ('02', 'Foto', ?, ?, '', 'draft')",
                    (target.stem, str(target)),
                )
                conn.commit()
                return {
                    "id": cur.lastrowid, "folder": "02", "doc_type": "Foto",
                    "title": target.stem, "creditor": None, "amount": None, "doc_date": None,
                    "folder_label": FOLDER_CODES["02"], "preview": "(Foto \u2013 kein Text erkannt, bitte von Hand pruefen)",
                    "file_path": str(target), "combined": False, "attachments": 0,
                    "suggested_filename": sanitize_filename(target.stem),
                }
            finally:
                conn.close()

    try:
        text = extract_text(target)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            422,
            f"Datei konnte nicht gelesen werden: {type(exc).__name__}: {exc}. "
            "Mögliche Ursachen: beschädigte oder passwortgeschützte PDF, kein Text, "
            "ungültiges Format. Bitte Datei prüfen oder als PDF neu speichern.",
        )

    attachments = []
    if target.suffix.lower() == ".eml":
        msg = email.message_from_bytes(target.read_bytes(), policy=policy.default)
        for part in msg.iter_attachments():
            fname = part.get_filename() or f"anhang-{len(attachments) + 1}"
            data = part.get_payload(decode=True)
            if data:
                apath = INBOX_DIR / (
                    datetime.now().strftime("%Y%m%d-%H%M%S") + "-anhang-"
                    + sanitize_filename(Path(fname).stem) + Path(fname).suffix.lower()
                )
                apath.write_bytes(data)
                attachments.append(apath)

    if target.suffix.lower() == ".docx":
        dtext = docx_text(target)
        dimgs = docx_images(target)
        if dtext:
            text = dtext
        if dimgs:
            combined_imgs = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-wordbilder.pdf")
            combine_to_pdf(dimgs, combined_imgs)
            attachments.append(combined_imgs)
            for img in dimgs:
                img.unlink()

    if not text and not attachments:
        raise HTTPException(
            422,
            "Kein Text gefunden. Bei gescannten Dokumenten ohne Textebene wird "
            "bald die Bilderkennung ergaenzt. Bitte Datei pruefen.",
        )
    if not text:
        text = "(E-Mail ohne Text, nur mit Anhaengen)"

    prompt = build_prompt(text)
    proposal = None
    last_error = None
    try:
        for model in OLLAMA_MODELS:
            try:
                resp = httpx.post(
                    OLLAMA_URL + "/api/generate",
                    json={
                        "model": model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0},
                    },
                    timeout=httpx.Timeout(600.0, connect=10.0),
                )
                resp.raise_for_status()
                ai_content = resp.json()["response"]
                proposal = parse_ai_json(ai_content)
                break
            except httpx.HTTPStatusError as exc:
                last_error = exc
                continue
    except httpx.TimeoutException:
        raise HTTPException(
            504,
            "Zeitueberschreitung: Das Modell brauchte zu lange fuer die Antwort. "
            "Bitte erneut versuchen - beim ersten Aufruf muss das Modell erst in den "
            "Arbeitsspeicher geladen werden, danach geht es schneller.",
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            503,
            f"Ollama konnte nicht erreicht werden ({type(exc).__name__}). "
            "Bitte pruefen: Läuft Ollama? (Lama-Symbol neben der Uhr, Status muss "
            "'Ollama is running' zeigen). Ggf. Ollama neu starten und erneut versuchen.",
        )

    if proposal is None:
        status = last_error.response.status_code if last_error is not None else "?"
        ollama_detail = ""
        try:
            if last_error is not None:
                ollama_detail = last_error.response.json().get("error", "")
        except Exception:
            try:
                ollama_detail = last_error.response.text[:300]
            except Exception:
                ollama_detail = ""
        raise HTTPException(
            502,
            f"Ollama antwortete mit Fehler {status}. Ollama-Meldung: {ollama_detail or 'keine Details'} "
            "| Haeufige Ursache: zu wenig freier Arbeitsspeicher oder ein GPU-Treiberproblem. "
            "Hilfreich: andere Programme schliessen, Ollama neu starten (Lama-Symbol -> Quit -> "
            "Startmenue), ggf. kleineres Modell: ollama pull llama3.2:3b",
        )

    conn = get_connection()
    try:
        # Datei bleibt im Posteingang, bis Dominik die Freigabe erteilt.
        # Vorschlag-Dateiname wird nur angezeigt, noch nicht angewendet.
        proposal["suggested_filename"] = suggest_filename(proposal, target)

        cur = conn.execute(
            "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status, "
            "amount, doc_date, creditor) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                proposal["folder"],
                proposal["doc_type"],
                proposal["title"],
                str(target),
                text,
                "draft",
                proposal["amount"],
                proposal["doc_date"],
                proposal["creditor"],
            ),
        )

        conn.commit()
        proposal["id"] = cur.lastrowid
        proposal["folder_label"] = FOLDER_CODES[proposal["folder"]]
        proposal["preview"] = text[:500]

        proposal["file_path"] = str(target)
        proposal["combined"] = n_files > 1

        for apath in attachments:
            conn.execute(
                "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, "
                "ai_status, parent_id) VALUES (?,?,?,?,?,?,?)",
                (
                    proposal["folder"],
                    "Anhang",
                    "Anhang: " + apath.name,
                    str(apath),
                    "",
                    "draft",
                    proposal["id"],
                ),
            )
        conn.commit()
        proposal["attachments"] = len(attachments)
        return proposal
    finally:
        conn.close()


def docx_text(path: Path) -> str:
    """Liest den Text aus einer Word-Datei (ohne python-docx, direkt aus dem XML)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    except Exception:
        return ""
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.DOTALL)
    out = []
    for para in paras:
        runs = re.findall(r"<w:t[^>]*>([^<]*)</w:t>", para)
        line = "".join(runs).strip()
        if line:
            out.append(line)
    return "\n".join(out).strip()


def docx_images(path: Path) -> list:
    """Extrahiert alle eingebetteten Bilder aus einer Word-Datei in den Eingangsordner."""
    import zipfile
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    imgs = []
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(path) as z:
            media = sorted(n for n in z.namelist() if n.startswith("word/media/"))
            for n in media:
                data = z.read(n)
                ext = Path(n).suffix.lower()
                if ext not in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".emf", ".wmf"):
                    continue
                if ext in (".emf", ".wmf"):
                    continue
                p = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-docxbild-{len(imgs)+1}{ext}")
                p.write_bytes(data)
                imgs.append(p)
    except Exception:
        pass
    return imgs


def suggest_filename(proposal: dict, file_path: Path) -> str:
    """Je-Ordner-Schema: Standard JJJJ-MM-TT_Typ_Stichwort; Ordner 08 eigenes Muster."""
    slug = lambda s: re.sub(r"[^A-Za-z0-9]+", "-", s or "").strip("-")[:40]
    typ = slug(proposal["doc_type"]) or "Dokument"
    title = slug(proposal["title"]) or "unbenannt"
    d = proposal["doc_date"] or datetime.now().strftime("%Y-%m-%d")

    if proposal["folder"] == "08":
        raw = (proposal["doc_type"] or "").lower()
        if "dividende" in raw:
            label = "Dividende"
        elif "auszahlung" in raw:
            label = "Auszahlung"
        else:
            label = "Einzahlung"
        mm_yy = d[5:7] + "-" + d[2:4]
        base = f"{label}_{mm_yy}_{title}"
    else:
        base = f"{d}_{typ}_{title}"
    return sanitize_filename(base)


class DocumentApprove(BaseModel):
    folder: str
    title: str
    doc_type: str | None = None
    creditor: str | None = None
    amount: float | None = None
    doc_date: str | None = None
    filename: str | None = None
    steuerlich: bool = False
    nk_relevant: bool = False
    property_id: int | None = None
    mieter_name: str | None = None
    mieter_neu: bool = False
    unit_id: int | None = None


def _lease_code_for(conn, property_id: int) -> str:
    prop = conn.execute("SELECT code FROM properties WHERE id=?", (property_id,)).fetchone()
    if prop is None:
        raise HTTPException(404, "Objekt nicht gefunden")
    nums = []
    for r in conn.execute(
        "SELECT l.code c FROM leases l JOIN units u ON u.id=l.unit_id WHERE u.property_id=?",
        (property_id,),
    ):
        m = re.match(rf"^{re.escape(prop['code'])}-MV(\d+)$", r["c"] or "")
        if m:
            nums.append(int(m.group(1)))
    return f"{prop['code']}-MV{max(nums) + 1 if nums else 1:02d}"


@app.patch("/api/documents/{doc_id}/approve")
def approve_document(doc_id: int, body: DocumentApprove):
    if body.folder not in FOLDER_CODES:
        raise HTTPException(400, "Unbekannter Ordner-Code")
    conn = get_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None:
            raise HTTPException(404, "Dokument nicht gefunden")

        # KI lernt: Unterschied zwischen Vorschlag und Korrektur als Beispiel speichern
        original = {
            "folder": doc["folder"], "doc_type": doc["doc_type"], "title": doc["title"],
            "creditor": doc["creditor"], "amount": doc["amount"], "doc_date": doc["doc_date"],
        }
        corrected = {
            "folder": body.folder, "doc_type": body.doc_type or doc["doc_type"],
            "title": body.title, "creditor": body.creditor, "amount": body.amount,
            "doc_date": body.doc_date,
        }
        if any(original[k] != corrected[k] for k in original):
            conn.execute(
                "INSERT INTO ai_examples (original, corrected) VALUES (?,?)",
                (json.dumps(original, ensure_ascii=False), json.dumps(corrected, ensure_ascii=False)),
            )

        # Erst bei Freigabe: Datei umbenennen (Schema) und in den physischen Ordner einsortieren
        moved_path = None
        src_file = Path(doc["file_path"]) if doc["file_path"] else None
        if src_file and src_file.exists():
            folder = folder_dir(body.folder)
            target_name = sanitize_filename(body.filename) if body.filename \
                else sanitize_filename(suggest_filename({
                    "folder": body.folder, "doc_type": body.doc_type or doc["doc_type"],
                    "title": body.title, "doc_date": body.doc_date}))
            desired = unique_path(folder / (target_name + src_file.suffix))
            if desired != src_file:
                if src_file.parent == folder:
                    src_file.rename(desired)
                else:
                    shutil.move(str(src_file), str(desired))
            moved_path = desired

        cur = conn.execute(
            "UPDATE documents SET folder=?, doc_type=?, title=?, creditor=?, amount=?, "
            "doc_date=?, steuerlich=?, nk_relevant=?, property_id=?, ai_status='approved'"
            + (", file_path=?" if moved_path else "")
            + " WHERE id=?",
            (
                body.folder, body.doc_type or doc["doc_type"], body.title, body.creditor,
                body.amount, body.doc_date,
                1 if body.steuerlich else 0, 1 if body.nk_relevant else 0, body.property_id,
                *([str(moved_path)] if moved_path else []),
                doc_id,
            ),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Dokument nicht gefunden")

        # Mietvertrag-Einreichung: neuen Mieter + Mietverhaeltnis anlegen (nach Rueckfrage)
        lease_info = None
        if body.mieter_name and body.unit_id:
            if body.mieter_neu:
                tcur = conn.execute(
                    "INSERT INTO tenants (name) VALUES (?)", (body.mieter_name,)
                )
                tenant_id = tcur.lastrowid
            else:
                trow = conn.execute(
                    "SELECT id FROM tenants WHERE name=?", (body.mieter_name,)
                ).fetchone()
                if trow is None:
                    raise HTTPException(404, "Mieter nicht gefunden: " + body.mieter_name)
                tenant_id = trow["id"]
            unit = conn.execute("SELECT * FROM units WHERE id=?", (body.unit_id,)).fetchone()
            if unit is None:
                raise HTTPException(404, "Einheit nicht gefunden")
            code = _lease_code_for(conn, unit["property_id"])
            conn.execute(
                "INSERT INTO leases (unit_id, tenant_id, code, start_date, status) "
                "VALUES (?,?,?,?, 'aktiv')",
                (body.unit_id, tenant_id, code, body.doc_date),
            )
            conn.execute("UPDATE units SET status='vermietet' WHERE id=?", (body.unit_id,))
            audit(conn, f"Neues Mietverhaeltnis {code}: {body.mieter_name} in {unit['code']} "
                        f"(aus Posteingang, Dokument {doc_id})")
            lease_info = {"code": code, "tenant": body.mieter_name, "unit": unit["code"]}

        audit(conn, f"Dokument {doc_id} eingepflegt: {body.title} -> Ordner {body.folder} "
                    f"({FOLDER_CODES.get(body.folder, body.folder)})")

        # Steuerrelevante Belege zusaetzlich in den Steuer-Belege-Ordner kopieren
        if body.steuerlich and moved_path and moved_path.exists():
            year = (body.doc_date or datetime.now().strftime("%Y-%m-%d"))[:4]
            tax_dir = DATA_DIR / "Steuern" / f"Belege-{year}"
            tax_dir.mkdir(parents=True, exist_ok=True)
            tax_dest = unique_path(tax_dir / moved_path.name)
            shutil.copy2(moved_path, tax_dest)
            audit(conn, f"Steuerrelevanter Beleg kopiert: {tax_dest.name} -> Steuern/Belege-{year}")

        conn.commit()
        return {"status": "approved", "lease": lease_info}
    finally:
        conn.close()


@app.patch("/api/documents/{doc_id}/reject")
def reject_document(doc_id: int):
    conn = get_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None:
            raise HTTPException(404, "Dokument nicht gefunden")
        cur = conn.execute(
            "UPDATE documents SET ai_status='rejected', file_path=NULL WHERE id=?", (doc_id,)
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Dokument nicht gefunden")
        if doc["file_path"] and doc["parent_id"] is None:
            fp = Path(doc["file_path"])
            if fp.exists() and INBOX_DIR in fp.parents:
                fp.unlink()
        audit(conn, f"Dokument {doc_id} verworfen (Datei aus Posteingang entfernt): {doc['title']}")
        conn.commit()
        return {"status": "rejected"}
    finally:
        conn.close()


@app.post("/api/documents/{doc_id}/book-as-cost")
def book_document_as_cost(doc_id: int, body: dict):
    """Verbuucht ein freigegebenes Dokument (z. B. Rechnung) als Kosten-Eintrag."""
    conn = get_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None:
            raise HTTPException(404, "Dokument nicht gefunden")
        if doc["ai_status"] != "approved":
            raise HTTPException(400, "Dokument ist noch nicht freigegeben")
        property_id = body.get("property_id") or doc["property_id"]
        if not property_id:
            property_id = conn.execute("SELECT id FROM properties ORDER BY id LIMIT 1").fetchone()["id"]

        if not body.get("force") and doc["creditor"] and doc["amount"]:
            dup = conn.execute(
                "SELECT buchungs_id FROM costs WHERE creditor=? AND amount=? AND date=?",
                (doc["creditor"], doc["amount"], doc["doc_date"] or ""),
            ).fetchone()
            if dup:
                raise HTTPException(
                    409,
                    f"Mögliche Doppelbuchung: {doc['creditor']}, {doc['amount']} EUR "
                    f"ist bereits als {dup['buchungs_id']} gebucht. Trotzdem buchen?",
                )

        buchungs_id = next_buchungs_id(conn, "costs", "A")
        cur = conn.execute(
            "INSERT INTO costs (buchungs_id, date, creditor, description, amount, vat_rate, "
            "beleg_status, category, property_id, unit_id, document_id, note, steuerlich, nk_relevant) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                buchungs_id,
                doc["doc_date"] or datetime.now().strftime("%Y-%m-%d"),
                doc["creditor"],
                doc["title"],
                doc["amount"] or 0.0,
                19.0,
                "vorhanden",
                "Nebenkosten" if doc["folder"] == "06" else COST_CATEGORIES[-1],
                property_id,
                body.get("unit_id"),
                doc_id,
                doc["title"],
                doc["steuerlich"] or 0,
                doc["nk_relevant"] or 0,
            ),
        )
        audit(conn, f"Ausgabe {buchungs_id} gebucht (aus KI-Eingang, Dokument {doc_id}): "
                    f"{doc['creditor'] or ''} {doc['amount'] or 0} EUR")
        conn.commit()
        return {"id": cur.lastrowid, "buchungs_id": buchungs_id}
    finally:
        conn.close()

@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int):
    conn = get_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None:
            raise HTTPException(404, "Dokument nicht gefunden")
        if doc["ai_status"] != "rejected":
            raise HTTPException(400, "Nur verworfene Dokumente koennen geloescht werden")
        conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE parent_id=?", (doc_id,))
        audit(conn, f"Verworfenes Dokument {doc_id} endgueltig geloescht: {doc['title']}")
        conn.commit()
        return {"status": "deleted"}
    finally:
        conn.close()



@app.get("/api/steuer")
def steuer_belege(year: str | None = None):
    conn = get_connection()
    try:
        if year:
            rows = conn.execute(
                "SELECT id, folder, doc_type, title, file_path, doc_date, amount, creditor "
                "FROM documents WHERE steuerlich=1 AND ai_status='approved' "
                "AND substr(doc_date,1,4)=? ORDER BY doc_date", (year,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, folder, doc_type, title, file_path, doc_date, amount, creditor "
                "FROM documents WHERE steuerlich=1 AND ai_status='approved' "
                "ORDER BY doc_date"
            ).fetchall()
        out = to_dicts(rows)
        for r in out:
            r["tax_path"] = str(DATA_DIR / "Steuern" / f"Belege-{(r['doc_date'] or '')[:4]}" / (Path(r["file_path"]).name if r["file_path"] else ""))
        return out
    finally:
        conn.close()


# ---------------------------------------------------------------- Posteingang aufräumen
@app.get("/api/inbox")
def inbox_list():
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(INBOX_DIR.iterdir()):
        if p.is_file():
            files.append({
                "name": p.name, "size": p.stat().st_size,
                "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
    return files


class InboxAction(BaseModel):
    name: str


@app.get("/api/inbox/file")
def inbox_file(name: str):
    path = INBOX_DIR / sanitize_filename(name)
    if not path.exists():
        raise HTTPException(404, "Datei nicht gefunden: " + name)
    return FileResponse(str(path))


@app.post("/api/inbox/delete")
def inbox_delete(body: InboxAction):
    path = INBOX_DIR / sanitize_filename(body.name)
    if not path.exists():
        raise HTTPException(404, "Datei nicht gefunden: " + body.name)
    path.unlink()
    conn = get_connection()
    try:
        audit(conn, f"Posteingang: Datei geloescht ({body.name})")
        conn.commit()
    finally:
        conn.close()
    return {"status": "deleted"}


@app.post("/api/inbox/process")
def inbox_process(body: InboxAction):
    path = INBOX_DIR / sanitize_filename(body.name)
    if not path.exists():
        raise HTTPException(404, "Datei nicht gefunden: " + body.name)
    if not ollama_running():
        raise HTTPException(503, "Ollama laeuft nicht. Bitte Ollama starten.")
    try:
        return _process_target(path, 1)
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(500, f"Fehler beim Nachverarbeiten: {type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- Erinnerungen (Fristen)
@app.get("/api/reminders")
def reminders():
    today = datetime.now().strftime("%Y-%m-%d")
    year = datetime.now().year
    conn = get_connection()
    try:
        out = []
        years = set()
        for row in conn.execute(
            "SELECT DISTINCT substr(date,1,4) y FROM costs WHERE category='Nebenkosten'"
        ):
            if row["y"] and row["y"].isdigit():
                years.add(int(row["y"]))
        for row in conn.execute(
            "SELECT DISTINCT fuer_monat m FROM payments WHERE kind='Nebenkosten' AND fuer_monat IS NOT NULL"
        ):
            if row["m"][:4].isdigit():
                years.add(int(row["m"][:4]))
        for yy in sorted(y for y in years if y < year):
            st = conn.execute("SELECT * FROM nk_abrechnungen WHERE year=?", (yy,)).fetchone()
            if not st or not st["zugestellt"]:
                due = f"{yy + 1}-12-31"
                out.append({
                    "title": f"Nebenkostenabrechnung {yy} an die Mieter zustellen",
                    "due": due, "overdue": due < today, "kind": "nk",
                    "year": yy,
                })
        for t in conn.execute("SELECT * FROM tasks WHERE done=0 AND due_date IS NOT NULL AND due_date<>''"):
            if t["due_date"] < today:
                out.append({"title": "Aufgabe: " + t["title"], "due": t["due_date"], "overdue": True, "kind": "task"})
        drafts = conn.execute("SELECT COUNT(*) c FROM documents WHERE ai_status='draft'").fetchone()["c"]
        if drafts:
            out.append({
                "title": f"Zurueckgestellte Belege: {drafts} bitte zuordnen (unter Dokumente)",
                "due": "", "overdue": False, "kind": "drafts",
            })
        return out
    finally:
        conn.close()


@app.get("/api/nk-status")
def nk_status():
    conn = get_connection()
    try:
        return to_dicts(conn.execute("SELECT * FROM nk_abrechnungen ORDER BY year").fetchall())
    finally:
        conn.close()


class NkStatusIn(BaseModel):
    year: int
    zugestellt: bool


@app.post("/api/nk-status")
def set_nk_status(body: NkStatusIn):
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO nk_abrechnungen (year, zugestellt, zugestellt_am) VALUES (?,?,?) "
            "ON CONFLICT(year) DO UPDATE SET zugestellt=?, zugestellt_am=?",
            (
                body.year, 1 if body.zugestellt else 0,
                datetime.now().strftime("%Y-%m-%d") if body.zugestellt else None,
                1 if body.zugestellt else 0,
                datetime.now().strftime("%Y-%m-%d") if body.zugestellt else None,
            ),
        )
        audit(conn, f"Nebenkostenabrechnung {body.year}: "
                    f"{"als zugestellt markiert" if body.zugestellt else "zugestellt-Häkchen entfernt"}")
        conn.commit()
        return {"status": "ok"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Räume & Flächen
@app.get("/api/rooms")
def list_rooms(property_id: int | None = None):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT r.*, p.code AS property_code FROM rooms r "
            "JOIN properties p ON p.id = r.property_id "
            + ("WHERE r.property_id=? " if property_id else "")
            + "ORDER BY r.property_id, r.liegenschaft, r.id",
            (property_id,) if property_id else (),
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class RoomIn(BaseModel):
    property_id: int
    raum: str
    liegenschaft: str | None = None
    flur: str | None = None
    flurstueck: str | None = None
    flaeche: float | None = None
    anrechnung: float = 1.0
    bemerkung: str | None = None


@app.post("/api/rooms", status_code=201)
def create_room(r: RoomIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO rooms (property_id, liegenschaft, flur, flurstueck, raum, flaeche, "
            "anrechnung, bemerkung) VALUES (?,?,?,?,?,?,?,?)",
            (r.property_id, r.liegenschaft, r.flur, r.flurstueck, r.raum,
             r.flaeche, r.anrechnung, r.bemerkung),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Depot
@app.get("/api/depot")
def list_depot():
    conn = get_connection()
    try:
        rows = to_dicts(conn.execute("SELECT * FROM depot ORDER BY buchungsdatum").fetchall())
        total_deposits = sum(r["kaufwert"] for r in rows if r["kaufwert"] and r["kaufwert"] > 0)
        current = sum(r["aktueller_wert"] or 0 for r in rows)
        return {"entries": rows, "total_deposits": total_deposits, "current_value": current}
    finally:
        conn.close()


class DepotIn(BaseModel):
    name: str
    isin: str | None = None
    anzahl: float | None = None
    buchungsdatum: str | None = None
    kaufwert: float | None = None
    kurs: float | None = None
    aktueller_wert: float | None = None
    stand_per: str | None = None
    bemerkung: str | None = None


@app.post("/api/depot", status_code=201)
def create_depot_entry(d: DepotIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO depot (name, isin, anzahl, buchungsdatum, kaufwert, kurs, "
            "aktueller_wert, stand_per, bemerkung) VALUES (?,?,?,?,?,?,?,?,?)",
            (d.name, d.isin, d.anzahl, d.buchungsdatum, d.kaufwert, d.kurs,
             d.aktueller_wert, d.stand_per, d.bemerkung),
        )
        audit(conn, f"Depot-Buchung: {d.name} {d.buchungsdatum or ''} {d.kaufwert or ''} EUR")
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.delete("/api/depot/{entry_id}")
def delete_depot_entry(entry_id: int):
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM depot WHERE id=?", (entry_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Eintrag nicht gefunden")
        conn.commit()
        return {"status": "deleted"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Versicherungen
@app.get("/api/insurances")
def list_insurances():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT i.*, p.code AS property_code FROM insurances i "
            "LEFT JOIN properties p ON p.id = i.property_id "
            "ORDER BY i.status, i.company"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class InsuranceIn(BaseModel):
    company: str
    art: str | None = None
    nummer: str | None = None
    property_id: int | None = None
    start_date: str | None = None
    end_date: str | None = None
    praemie: float | None = None
    zahlungsweise: str | None = None
    status: str = "aktiv"
    notes: str | None = None


@app.post("/api/insurances", status_code=201)
def create_insurance(i: InsuranceIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO insurances (company, art, nummer, property_id, start_date, "
            "end_date, praemie, zahlungsweise, status, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (i.company, i.art, i.nummer, i.property_id, i.start_date,
             i.end_date, i.praemie, i.zahlungsweise, i.status, i.notes),
        )
        audit(conn, f"Versicherung angelegt: {i.company} ({i.art or ''}, {i.status})")
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.delete("/api/insurances/{ins_id}")
def delete_insurance(ins_id: int):
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM insurances WHERE id=?", (ins_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Versicherung nicht gefunden")
        conn.commit()
        return {"status": "deleted"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Mieter-Detail
@app.get("/api/tenants/{tenant_id}/detail")
def tenant_detail(tenant_id: int, year: str | None = None):
    y = year or datetime.now().strftime("%Y")
    conn = get_connection()
    try:
        tenant = conn.execute("SELECT * FROM tenants WHERE id=?", (tenant_id,)).fetchone()
        if tenant is None:
            raise HTTPException(404, "Mieter nicht gefunden")
        leases = to_dicts(conn.execute(
            "SELECT l.*, u.code AS unit_code FROM leases l "
            "JOIN units u ON u.id = l.unit_id WHERE l.tenant_id=? ORDER BY l.start_date",
            (tenant_id,),
        ).fetchall())
        payments = to_dicts(conn.execute(
            "SELECT p.* FROM payments p JOIN leases l ON l.id=p.lease_id "
            "WHERE l.tenant_id=? ORDER BY p.date DESC", (tenant_id,),
        ).fetchall())

        current_lease = next((l for l in leases if l["status"] == "aktiv"), None)
        expected_monthly = 0.0
        if current_lease:
            expected_monthly = (current_lease["rent_net"] or 0) + (current_lease["rent_nk"] or 0)

        received = {}
        for p in payments:
            if p["status"] != "ruecklaeufig" and substr_year(p["date"]) == y:
                m = int(p["date"][5:7])
                received[m] = received.get(m, 0) + p["amount"]

        months = []
        now = datetime.now()
        for m in range(1, 13):
            if int(y) > now.year or (int(y) == now.year and m > now.month):
                months.append({"month": m, "state": "future"})
            else:
                got = received.get(m, 0)
                months.append({
                    "month": m,
                    "state": "ok" if got >= expected_monthly - 0.01 and expected_monthly > 0 else "missing",
                    "received": got,
                    "expected": expected_monthly,
                })

        # Nebenkosten-Stand: Vorauszahlungen des Mieters vs. umlagefaehige Kosten seiner Einheit(en)
        unit_ids = [l["unit_id"] for l in leases]
        nk = None
        if unit_ids:
            qm = ",".join("?" for _ in unit_ids)
            prepaid = conn.execute(
                "SELECT COALESCE(SUM(p.amount),0) s FROM payments p "
                "JOIN leases l ON l.id=p.lease_id WHERE l.tenant_id=? AND p.kind='Nebenkosten' "
                "AND p.status != 'ruecklaeufig'", (tenant_id,),
            ).fetchone()["s"]
            uml = conn.execute(
                "SELECT COALESCE(SUM(c.amount),0) s FROM costs c "
                "WHERE c.category='Nebenkosten' AND (c.unit_id IN (" + qm + ") "
                "OR c.unit_id IS NULL)", tuple(unit_ids),
            ).fetchone()["s"]
            # Objektkosten ohne unit_id nach Wohnflaeche zuteilen (anteilig an dieser Einheit)
            nk = {"prepaid": prepaid, "allocated": uml}

        # Unterlagen des Mieters (Ordner 05, Titel enthaelt den Namen)
        docs = to_dicts(conn.execute(
            "SELECT id, title, doc_date FROM documents WHERE folder='05' "
            "AND ai_status='approved' AND title LIKE ? ORDER BY id DESC LIMIT 12",
            ("%" + tenant["name"].split(",")[0].strip() + "%",),
        ).fetchall())

        return {
            "tenant": dict(tenant),
            "year": y,
            "leases": leases,
            "payments": payments,
            "months": months,
            "expected_monthly": expected_monthly,
            "nk": nk,
            "documents": docs,
        }
    finally:
        conn.close()


def substr_year(d: str) -> str:
    return (d or "")[:4]


# ---------------------------------------------------------------- Änderungsprotokoll
@app.get("/api/audit")
def get_audit():
    conn = get_connection()
    try:
        return to_dicts(conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT 200"
        ).fetchall())
    finally:
        conn.close()


# ---------------------------------------------------------------- Datei öffnen & Versionen
@app.post("/api/documents/{doc_id}/open")
def open_document(doc_id: int):
    """Öffnet die Datei im Standardprogramm (z. B. Word) – auf dem lokalen Rechner."""
    import os
    import subprocess
    import sys

    conn = get_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None or not doc["file_path"]:
            raise HTTPException(404, "Dokument oder Datei nicht gefunden")
        path = Path(doc["file_path"])
        if not path.exists():
            raise HTTPException(404, f"Datei existiert nicht mehr: {path.name}")
        try:
            if sys.platform == "win32":
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            raise HTTPException(500, f"Datei konnte nicht geöffnet werden: {exc}")
        audit(conn, f"Datei geöffnet: {path.name} (Dokument {doc_id})")
        conn.commit()
        return {"status": "opened"}
    finally:
        conn.close()


@app.post("/api/documents/{doc_id}/snapshot")
def snapshot_document(doc_id: int):
    """Speichert den aktuellen Stand der Datei als neue Version (_v2, _v3 ...) – nie überschreiben."""
    import shutil

    conn = get_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None or not doc["file_path"]:
            raise HTTPException(404, "Dokument oder Datei nicht gefunden")
        src = Path(doc["file_path"])
        if not src.exists():
            raise HTTPException(404, f"Datei existiert nicht mehr: {src.name}")

        n = 2
        while True:
            dst = src.parent / f"{src.stem}_v{n}{src.suffix}"
            if not dst.exists():
                break
            n += 1
        shutil.copy2(src, dst)

        cur = conn.execute(
            "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status, parent_id) "
            "VALUES (?,?,?,?,?,?,?)",
            (doc["folder"], "Version", f"Version {n - 1}: {doc['title']}", str(dst), "", "approved", doc_id),
        )
        audit(conn, f"Version gespeichert: {dst.name} (von {src.name})")
        conn.commit()
        return {"id": cur.lastrowid, "file": dst.name}
    finally:
        conn.close()


# ---------------------------------------------------------------- Einstellungen
@app.get("/api/settings")
def get_settings():
    missing = [label for code, label in CATEGORIES
               if not (DATA_DIR / FOLDER_LABELS.get(code, code)).is_dir()]
    return {
        "data_root": str(DATA_DIR),
        "data_root_setting": get_setting("data_root", str(DATA_DIR)),
        "structure_ok": len(missing) == 0,
        "structure_missing": missing,
    }


class SettingsIn(BaseModel):
    data_root: str


@app.post("/api/settings")
def save_settings(body: SettingsIn):
    from pathlib import Path as _P
    root = _P(body.data_root).expanduser()
    if not root.exists():
        raise HTTPException(400, "Ordner existiert nicht: " + str(root))
    if root == DATA_DIR:
        return {"data_root": str(root), "hinweis": "Das ist bereits der aktive Datenordner."}
    set_setting("data_root", str(root))
    write_data_marker(root)
    return {
        "data_root": str(root),
        "hinweis": "Gespeichert. Die Software nutzt diesen Ordner ab dem naechsten Start. "
                   "Bitte bestehende Daten ggf. in diesen Ordner verschieben.",
    }


# ---------------------------------------------------------------- Notarvertrag-Auswertung (Neue Immobilie)
@app.post("/api/properties/analyze-notar")
async def analyze_notar(
    files: list[UploadFile] = File(...),
    code: str = Form(""),
    dateiname: str = Form(""),
    dateiname_bearbeitet: str = Form(""),
):
    """Notarvertrag: Seiten zusammenheften, in Ordner 01/<code> ablegen und lokal auswerten.

    Die KI analysiert den Vertragsinhalt und ermittelt die Adresse des KAUF-OBJEKTS
    (nicht Notar/Verkaeufer/Kaeufer) plus einen Dateinamen-Vorschlag.
    Hat Dominik den Dateinamen selbst geaendert, wird seiner verwendet."""
    if not ollama_running():
        raise HTTPException(503, "Ollama laeuft nicht. Bitte Ollama starten (Startmenue -> Ollama).")
    if not files:
        raise HTTPException(422, "Keine Datei uebergeben.")
    code = (code or "").strip() or "IM00"

    saved = []
    for f in files:
        suffix = Path(f.filename or "seite").suffix.lower() or ".pdf"
        tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-notar-part{len(saved)}" + suffix)
        tmp.write_bytes(await f.read())
        saved.append(tmp)

    combined = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-Notarvertrag.pdf")
    try:
        combine_to_pdf(saved, combined)
    finally:
        for t in saved:
            t.unlink(missing_ok=True)

    try:
        text = extract_text(combined)
    except Exception:
        text = ""

    # Grundtueng: Ein Notarvertrag ist eindeutig. Pruefe zuerst, ob das Dokument
    # ueberhaupt wie ein notarieller Kaufvertrag aussieht (Stichproben im Text).
    text_lower = text.lower()
    notar_zeichen = ["kaufvertrag", "notariell", "urkunde", "auflassung", "grundst\u00fcck",
                     "kaufpreis", "verkaeufer", "verk\u00e4ufer", "ver\u00e4u\u00dferung", "notar",
                     "eigentumswohnung", "\u00a7 311b"]
    treffer = sum(1 for z in notar_zeichen if z in text_lower)
    if text.strip() and treffer < 2:
        # Nichts ablegen: Datei bleibt zur Sichtpruefung im Posteingang-Ordner liegen
        raise HTTPException(
            422, "Das Dokument sieht nicht nach einem Notarvertrag aus (keine typischen Formulierungen wie "
                 "'Kaufvertrag', 'Auflassung', 'Grundst\u00fcck', 'Kaufpreis' gefunden). Es wurde NICHTS abgelegt. "
                 f"Die zusammengef\u00fcgte Datei liegt zur Pr\u00fcfung im Posteingang-Ordner: {combined.name}")

    prompt = (
        "Du analysierst einen deutschen notariellen Kaufvertrag fuer eine Immobilie.\n"
        "Antworte AUSSCHLIESSLICH mit JSON (kein weiterer Text):\n"
        '{\"strasse\": \"Strasse und Hausnummer oder leer\", \"plz\": \"5-stellige Postleitzahl oder leer\", '
        '\"ort\": \"Ort oder leer\", \"uebergabe\": \"JJJJ-MM-TT oder leer\", '
        '"ist_notarvertrag": true oder false}\n'
        "WICHTIG: Gesucht ist die Adresse des VERKAUFSOBJEKTS (das gekaufte Grundstueck / die gekaufte Wohnung). "
        "Sie steht typischerweise nahe bei Woertern wie 'belegenes Grundstueck', 'Lage des Grundstuecks', "
        "'Kaufobjekt' oder in der Ueberschrift des Vertrags. "
        "NICHT die Adresse des Notars, des Verkaeufers oder des Kaeufers angeben!\n"
        "'plz': die 5-stellige Postleitzahl, die im Text direkt vor dem Ort des Kaufobjekts steht (nicht die PLZ des Notars!).\n"
        "'uebergabe' ist das Datum der AUFLASSUNG bzw. des Uebergabevertrags (JJJJ-MM-TT) \u2013 das Datum,\n"
        "zu dem der Kauf rechtswirksam wurde / die Uebergabe ins Grundbuch erfolgte. Falls erkennbar.\n"
        "'ist_notarvertrag': true, wenn das Dokument ein notarieller Kaufvertrag (Grundstuecks-/\n"
        "Immobilienkauf) ist, sonst false. Pruefe dazu, ob typische Formulierungen vorkommen\n"
        "(Kaufvertrag, notarielle Urkunde, Auflassung, Grundstueck, Kaufpreis, Verkaeufer/Kaeufer).\n"
        "Nur Werte, die wirklich im Text stehen. NICHT raten; nicht Erkennbares leer lassen.\n"
        "WICHTIG: Wenn du dir bei einem Wert nicht sicher bist, lass das Feld LEER. Niemals etwas erfinden\n"
        "oder raten \u2013 ein leeres Feld ist besser als ein falsches."
    )
    full_prompt = prompt + "\n\nVertragstext:\n" + text[:6000]

    proposal = None
    last_error = None
    for model in OLLAMA_MODELS:
        try:
            resp = httpx.post(
                OLLAMA_URL + "/api/generate",
                json={"model": model, "prompt": full_prompt, "stream": False,
                      "options": {"temperature": 0}},
                timeout=httpx.Timeout(600.0, connect=10.0),
            )
            resp.raise_for_status()
            # Notarvertrag-JSON direkt lesen (parse_ai_json ist nur fuer Beleg-Vorschlaege)
            _m = re.search(r"\{.*\}", resp.json()["response"], re.DOTALL)
            proposal = json.loads(_m.group(0)) if _m else None
            if proposal is not None:
                break
        except httpx.HTTPStatusError as exc:
            last_error = exc
            continue
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            continue

    # Grundtueng: Auch die KI muss bestaetigen, dass es ein Notarvertrag ist.
    if proposal is not None and proposal.get("ist_notarvertrag") is False:
        raise HTTPException(
            422, "Die KI erkennt in diesem Dokument keinen notariellen Kaufvertrag. Es wurde NICHTS abgelegt. "
                 "Bitte pr\u00fcfe, ob du die richtigen Dateien (alle Seiten des Kaufvertrags) eingeworfen hast. "
                 f"Die zusammengef\u00fcgte Datei liegt zur Pr\u00fcfung im Posteingang-Ordner: {combined.name}")

    unsicher = {"", "unbekannt", "unbekannt.", "n/a", "-", "--", "?", "keine", "keine angabe",
                "nicht erkennbar", "null", "none", "kein wert"}
    def _sauber(w):
        w = (w or "").strip()
        return "" if w.lower() in unsicher else w

    vorschlag = {"strasse": "", "plz": "", "ort": "", "uebergabe": ""}
    hinweis = None
    if proposal is None:
        hinweis = ("Die KI konnte den Vertrag nicht auswerten"
                   + (f" ({last_error})" if last_error else "")
                   + ". Der Vertrag wurde zusammengefuegt und abgelegt \u2013 die Felder bitte von Hand ausfuellen.")
    else:
        vorschlag = {
            "strasse": _sauber(proposal.get("strasse")),
            "plz": _sauber(proposal.get("plz")),
            "ort": _sauber(proposal.get("ort")),
            "uebergabe": _sauber(proposal.get("uebergabe")),
        }
        ist_nv = proposal.get("ist_notarvertrag")

    # Dateiname: KI-Vorschlag, AUSSER Dominik hat selbst einen eingetragen
    final_name = (dateiname or "").strip() if str(dateiname_bearbeitet).lower() in ("1", "true", "yes") else ""
    if not final_name:
        # Datum = Auflassung (wann der Kauf offiziell wurde / ins Grundbuch ging), Format TT.MM.JJJJ
        auflassung = str((proposal or {}).get("uebergabe") or "").strip()
        m_auf = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", auflassung)
        if m_auf:
            datum_name = f"{m_auf.group(3)}.{m_auf.group(2)}.{m_auf.group(1)}"
        else:
            datum_name = datetime.now().strftime("%d.%m.%Y")
        final_name = f"{code}_Notarvertrag_{datum_name}"
    final_name = sanitize_filename(final_name) or f"{datetime.now().strftime('%Y-%m-%d')}_Notarvertrag_{code}"
    if not final_name.lower().endswith(".pdf"):
        final_name += ".pdf"

    # Ablegen: Ordner 01 (Urkunden) -> eigener Unterordner je Immobilie.
    # Ein Notarvertrag ist eindeutig: Gibt es fuer diesen Code schon einen, wird er
    # ersetzt (alte Datei + Datenbankeintrag entfernt) -> kein 'V2' moeglich.
    ziel_ordner = folder_dir("01") / code
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    try:
        alte = conn.execute(
            "SELECT id, file_path FROM documents WHERE doc_type='Notarvertrag' AND file_path LIKE ?",
            (str(ziel_ordner) + "%",),
        ).fetchall()
        for alt in alte:
            try:
                Path(alt["file_path"]).unlink(missing_ok=True)
            except OSError:
                pass
            conn.execute("DELETE FROM documents WHERE id=?", (alt["id"],))
        conn.commit()
    finally:
        conn.close()
    ziel = ziel_ordner / final_name
    shutil.move(str(combined), str(ziel))

    titel = ziel.stem
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status) "
            "VALUES ('01', 'Notarvertrag', ?, ?, '', 'approved')",
            (titel, str(ziel)),
        )
        conn.commit()
        doc_id = cur.lastrowid
    finally:
        conn.close()

    out = {"doc_id": doc_id, "ablage_name": ziel.name,
           "ablage_ordner": str(ziel_ordner), "vorschlag": vorschlag}
    if hinweis:
        out["hinweis"] = hinweis
    elif not text.strip():
        out["hinweis"] = "Der Notarvertrag konnte nicht gelesen werden (Fotos unlesbar?). Bitte die Felder von Hand ausfuellen."
    return out


# ---------------------------------------------------------------- Sonstige Unterlagen (Stufe nach "Auswahl bestaetigen")
@app.post("/api/properties/sonstige-vorschlag")
async def sonstige_vorschlag(
    files: list[UploadFile] = File(...),
    code: str = Form(""),
):
    """KI-Vorschlag fuer den Dateinamen einer sonstigen Unterlage (nur Vorschlag, noch kein Ablegen)."""
    if not files:
        raise HTTPException(422, "Keine Datei uebergeben.")

    saved = []
    for f in files:
        suffix = Path(f.filename or "seite").suffix.lower() or ".pdf"
        tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-sonstige-part{len(saved)}" + suffix)
        tmp.write_bytes(await f.read())
        saved.append(tmp)

    combined = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-Sonstige-Vorschau.pdf")
    try:
        combine_to_pdf(saved, combined)
        try:
            text = extract_text(combined)
        except Exception:
            text = ""
    finally:
        combined.unlink(missing_ok=True)
        for t in saved:
            t.unlink(missing_ok=True)

    code = (code or "").strip() or "IM00"
    fallback = f"{code}_Sonstige Unterlage_Unterlage_{datetime.now().strftime('%Y-%m-%d')}"
    if not text.strip():
        return {"dateiname": fallback,
                "hinweis": "Inhalt konnte nicht gelesen werden \u2013 Dateiname bitte von Hand anpassen."}
    if not ollama_running():
        return {"dateiname": fallback,
                "hinweis": "Ollama laeuft nicht \u2013 Dateiname bitte von Hand anpassen."}

    prompt = (
        "Du liest eine gescannte Unterlage aus einer Immobilienmappe "
        "(z. B. Energieausweis, Grundbuchauszug, Bauplan, Wohnflaechenberechnung).\n"
        "Antworte AUSSCHLIESSLICH mit JSON (kein weiterer Text):\n"
        '{\"dateiname\": \"JJJJ-MM-TT_Short-Stichwort\"}\n'
        "Datum: Datum des Schreibens aus dem Text (JJJJ-MM-TT); wenn nicht erkennbar, leer lassen.\n"
        "Stichwort: was die Unterlage ist (z. B. Energieausweis, Grundbuchauszug, Bauplan).\n"
        "Nur Werte, die wirklich im Text stehen. NICHT raten."
    )
    stichwort = ""
    datum = ""
    for model in OLLAMA_MODELS:
        try:
            resp = httpx.post(
                OLLAMA_URL + "/api/generate",
                json={"model": model, "prompt": prompt + "\n\nText:\n" + text[:4000],
                      "stream": False, "options": {"temperature": 0}},
                timeout=httpx.Timeout(600.0, connect=10.0),
            )
            resp.raise_for_status()
            _m = re.search(r"\{.*\}", resp.json()["response"], re.DOTALL)
            if _m:
                antwort = json.loads(_m.group(0))
                stichwort = str(antwort.get("stichwort") or "").strip()
                datum = str(antwort.get("datum") or "").strip()
                if stichwort:
                    break
        except Exception:
            continue
    if not stichwort and not datum:
        return {"dateiname": fallback,
                "hinweis": "Die KI konnte nichts Vorschlagen \u2013 bitte von Hand anpassen."}
    m_d = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", datum)
    if m_d:
        datum = f"{m_d.group(3)}.{m_d.group(2)}.{m_d.group(1)}"
    else:
        datum = datetime.now().strftime("%d.%m.%Y")
    name = sanitize_filename(f"{code}_Sonstige Unterlage_{stichwort or 'Unterlage'}_{datum}")
    return {"dateiname": name}


@app.post("/api/properties/sonstige-ablegen")
async def sonstige_ablegen(
    files: list[UploadFile] = File(...),
    code: str = Form(...),
    dateiname: str = Form(...),
):
    """Legt die (zusammengeheftete) sonstige Unterlage in Ordner 01/<code>/Sonstige Unterlagen ab."""
    if not files:
        raise HTTPException(422, "Keine Datei uebergeben.")
    code = (code or "").strip()
    if not code:
        raise HTTPException(400, "Code fehlt (IM01, IM02, ...).")

    saved = []
    for f in files:
        suffix = Path(f.filename or "seite").suffix.lower() or ".pdf"
        tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-sonstige-ablage{len(saved)}" + suffix)
        tmp.write_bytes(await f.read())
        saved.append(tmp)

    name = sanitize_filename(dateiname or "")
    if not name:
        name = f"{datetime.now().strftime('%Y-%m-%d')}_Unterlage"
    if not name.lower().endswith(".pdf"):
        name += ".pdf"

    ziel_ordner = folder_dir("01") / code / "Sonstige Unterlagen"
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    ziel = unique_path(ziel_ordner / name)
    try:
        combine_to_pdf(saved, ziel)
    finally:
        for t in saved:
            t.unlink(missing_ok=True)

    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status) "
            "VALUES ('01', 'Sonstige Unterlage', ?, ?, '', 'approved')",
            (ziel.stem, str(ziel)),
        )
        conn.commit()
        doc_id = cur.lastrowid
    finally:
        conn.close()
    return {"doc_id": doc_id, "ablage_name": ziel.name}


# ---------------------------------------------------------------- Mietvertrag (Mieterbestand, Stufen-Flow)
@app.post("/api/tenants/analyze-mietvertrag")
async def analyze_mietvertrag(
    files: list[UploadFile] = File(...),
    code: str = Form(""),
    dateiname: str = Form(""),
    dateiname_bearbeitet: str = Form(""),
):
    """Mietvertrag: Seiten zusammenheften, in Ordner 05/<code> ablegen und auswerten.

    Die KI liest Mieter 1 und Mieter 2 (Vor- und Zuname) sowie das Datum der
    UNTERSCHRIFT (das hoehere Datum, meist auf der letzten Seite) - daraus wird
    der Dateiname gebaut. Wie beim Notarvertrag muss die KI bestaetigen, dass es
    ein Mietvertrag ist, sonst wird NICHTS abgelegt."""
    if not ollama_running():
        raise HTTPException(503, "Ollama laeuft nicht. Bitte Ollama starten (Startmenue -> Ollama).")
    if not files:
        raise HTTPException(422, "Keine Datei uebergeben.")
    code = (code or "").strip() or "MV00"

    saved = []
    for f in files:
        suffix = Path(f.filename or "seite").suffix.lower() or ".pdf"
        tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-miet-part{len(saved)}" + suffix)
        tmp.write_bytes(await f.read())
        saved.append(tmp)

    combined = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-Mietvertrag.pdf")
    try:
        combine_to_pdf(saved, combined)
    finally:
        for t in saved:
            t.unlink(missing_ok=True)

    try:
        text = extract_text(combined)
    except Exception:
        text = ""

    # Vorp ruefung: Sieht das Dokument nach einem Mietvertrag aus?
    text_lower = text.lower()
    miet_zeichen = ["mietvertrag", "mieter", "vermieter", "miete", "kaution", "mietbeginn",
                    "mietobjekt", "nebenkosten", "mietr\u00e4ume", "mietr\u00e4umlichkeit"]
    treffer = sum(1 for z in miet_zeichen if z in text_lower)
    if text.strip() and treffer < 2:
        raise HTTPException(
            422, "Das Dokument sieht nicht nach einem Mietvertrag aus (keine typischen Formulierungen wie "
                 "'Mietvertrag', 'Mieter', 'Vermieter', 'Kaution' gefunden). Es wurde NICHTS abgelegt. "
                 f"Die zusammengef\u00fcgte Datei liegt zur Pr\u00fcfung im Posteingang-Ordner: {combined.name}")

    prompt = (
        "Du analysierst einen deutschen Mietvertrag (Wohnraum).\n"
        "Antworte AUSSCHLIESSLICH mit JSON (kein weiterer Text):\n"
        '{"mieter1": "Vor- und Zuname des ersten Mieters oder leer", '
        '"mieter2": "Vor- und Zuname eines zweiten Mieters oder leer (wenn nur einer, leer)", '
        '"datum_unterschrift": "JJJJ-MM-TT oder leer", "ist_mietvertrag": true oder false}\n'
        "'datum_unterschrift': das Datum, wann der Mietvertrag UNTERSCHRIEBEN wurde \u2013 steht meist auf der\n"
        "letzten Seite; bei zwei Unterschriften das HOEHERE Datum nehmen.\n"
        "'ist_mietvertrag': true, wenn das Dokument ein Mietvertrag ist, sonst false.\n"
        "Nur Werte, die wirklich im Text stehen. NICHT raten.\n"
        "WICHTIG: Wenn du dir bei einem Wert nicht sicher bist, lass das Feld LEER. Niemals etwas erfinden."
    )
    full_prompt = prompt + "\n\nVertragstext:\n" + text[:6000]

    proposal = None
    last_error = None
    for model in OLLAMA_MODELS:
        try:
            resp = httpx.post(
                OLLAMA_URL + "/api/generate",
                json={"model": model, "prompt": full_prompt, "stream": False,
                      "options": {"temperature": 0}},
                timeout=httpx.Timeout(600.0, connect=10.0),
            )
            resp.raise_for_status()
            _m = re.search(r"\{.*\}", resp.json()["response"], re.DOTALL)
            proposal = json.loads(_m.group(0)) if _m else None
            if proposal is not None:
                break
        except httpx.HTTPStatusError as exc:
            last_error = exc
            continue
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            continue

    if proposal is not None and proposal.get("ist_mietvertrag") is False:
        raise HTTPException(
            422, "Die KI erkennt in diesem Dokument keinen Mietvertrag. Es wurde NICHTS abgelegt. "
                 "Bitte pr\u00fcfe, ob du die richtigen Dateien (alle Seiten des Mietvertrags) eingeworfen hast. "
                 f"Die zusammengef\u00fcgte Datei liegt zur Pr\u00fcfung im Posteingang-Ordner: {combined.name}")

    unsicher = {"", "unbekannt", "unbekannt.", "n/a", "-", "--", "?", "keine", "keine angabe",
                "nicht erkennbar", "null", "none", "kein wert"}
    def _sauber_t(w):
        w = (w or "").strip()
        return "" if w.lower() in unsicher else w

    vorschlag = {"mieter1": "", "mieter2": ""}
    hinweis = None
    if proposal is None:
        hinweis = ("Die KI konnte den Mietvertrag nicht auswerten"
                   + (f" ({last_error})" if last_error else "")
                   + ". Der Vertrag wurde zusammengef\u00fcgt und abgelegt \u2013 die Felder bitte von Hand ausfuellen.")
    else:
        vorschlag = {"mieter1": _sauber_t(proposal.get("mieter1")),
                     "mieter2": _sauber_t(proposal.get("mieter2"))}

    # Dateiname: MV01_Mietvertrag_TT.MM.JJJJ (Unterschriftsdatum, sonst heute)
    final_name = (dateiname or "").strip() if str(dateiname_bearbeitet).lower() in ("1", "true", "yes") else ""
    if not final_name:
        us_datum = str((proposal or {}).get("datum_unterschrift") or "").strip()
        m_us = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", us_datum)
        if m_us:
            datum_name = f"{m_us.group(3)}.{m_us.group(2)}.{m_us.group(1)}"
        else:
            datum_name = datetime.now().strftime("%d.%m.%Y")
        final_name = f"{code}_Mietvertrag_{datum_name}"
    final_name = sanitize_filename(final_name) or f"{code}_Mietvertrag_{datetime.now().strftime('%d.%m.%Y')}"
    if not final_name.lower().endswith(".pdf"):
        final_name += ".pdf"

    # Ablegen: Ordner 05 (Mietverhaeltnisse - Mieterakten) -> eigener Unterordner je Code.
    # Ein Mietvertrag ist eindeutig: schon vorhandenen fuer diesen Code ersetzen.
    ziel_ordner = folder_dir("05") / code
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    try:
        alte = conn.execute(
            "SELECT id, file_path FROM documents WHERE doc_type='Mietvertrag' AND file_path LIKE ?",
            (str(ziel_ordner) + "%",),
        ).fetchall()
        for alt in alte:
            try:
                Path(alt["file_path"]).unlink(missing_ok=True)
            except OSError:
                pass
            conn.execute("DELETE FROM documents WHERE id=?", (alt["id"],))
        conn.commit()
    finally:
        conn.close()
    ziel = ziel_ordner / final_name
    shutil.move(str(combined), str(ziel))

    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status) "
            "VALUES ('05', 'Mietvertrag', ?, ?, '', 'approved')",
            (ziel.stem, str(ziel)),
        )
        conn.commit()
        doc_id = cur.lastrowid
    finally:
        conn.close()

    out = {"doc_id": doc_id, "ablage_name": ziel.name,
           "ablage_ordner": str(ziel_ordner), "vorschlag": vorschlag}
    if hinweis:
        out["hinweis"] = hinweis
    elif not text.strip():
        out["hinweis"] = "Der Mietvertrag konnte nicht gelesen werden (Fotos unlesbar?). Bitte die Felder von Hand ausfuellen."
    return out


@app.post("/api/tenants/sonstige-vorschlag")
async def tenant_sonstige_vorschlag(
    files: list[UploadFile] = File(...),
    code: str = Form(""),
):
    """KI-Vorschlag fuer den Dateinamen einer sonstigen Unterlage zum Mietverhaeltnis."""
    if not files:
        raise HTTPException(422, "Keine Datei uebergeben.")
    code = (code or "").strip() or "MV00"

    saved = []
    for f in files:
        suffix = Path(f.filename or "seite").suffix.lower() or ".pdf"
        tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-tmv-part{len(saved)}" + suffix)
        tmp.write_bytes(await f.read())
        saved.append(tmp)
    combined = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-Sonstige-MV-Vorschau.pdf")
    try:
        combine_to_pdf(saved, combined)
        try:
            text = extract_text(combined)
        except Exception:
            text = ""
    finally:
        combined.unlink(missing_ok=True)
        for t in saved:
            t.unlink(missing_ok=True)

    fallback = f"{code}_Sonstige Unterlage_Unterlage_{datetime.now().strftime('%d.%m.%Y')}"
    if not text.strip():
        return {"dateiname": fallback,
                "hinweis": "Inhalt konnte nicht gelesen werden \u2013 Dateiname bitte von Hand anpassen."}
    if not ollama_running():
        return {"dateiname": fallback,
                "hinweis": "Ollama laeuft nicht \u2013 Dateiname bitte von Hand anpassen."}

    prompt = (
        "Du liest eine gescannte Unterlage aus einer Mieterakte "
        "(z. B. Wohnungsuebergabeprotokoll, Wohnungsuebergabe, Betreiberauskunft, Gehaltsnachweis).\n"
        "Antworte AUSSCHLIESSLICH mit JSON (kein weiterer Text):\n"
        '{"stichwort": "1-3 Woerter", "datum": "JJJJ-MM-TT oder leer"}\n'
        "Stichwort: was die Unterlage ist. Datum: Datum des Schreibens; wenn nicht erkennbar, leer lassen.\n"
        "Nur Werte, die wirklich im Text stehen. NICHT raten."
    )
    stichwort = ""
    datum = ""
    for model in OLLAMA_MODELS:
        try:
            resp = httpx.post(
                OLLAMA_URL + "/api/generate",
                json={"model": model, "prompt": prompt + "\n\nText:\n" + text[:4000],
                      "stream": False, "options": {"temperature": 0}},
                timeout=httpx.Timeout(600.0, connect=10.0),
            )
            resp.raise_for_status()
            _m = re.search(r"\{.*\}", resp.json()["response"], re.DOTALL)
            if _m:
                antwort = json.loads(_m.group(0))
                stichwort = str(antwort.get("stichwort") or "").strip()
                datum = str(antwort.get("datum") or "").strip()
                if stichwort:
                    break
        except Exception:
            continue
    if not stichwort and not datum:
        return {"dateiname": fallback,
                "hinweis": "Die KI konnte nichts Vorschlagen \u2013 bitte von Hand anpassen."}
    m_d = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", datum)
    if m_d:
        datum = f"{m_d.group(3)}.{m_d.group(2)}.{m_d.group(1)}"
    else:
        datum = datetime.now().strftime("%d.%m.%Y")
    name = sanitize_filename(f"{code}_Sonstige Unterlage_{stichwort or 'Unterlage'}_{datum}")
    return {"dateiname": name}


@app.post("/api/tenants/sonstige-ablegen")
async def tenant_sonstige_ablegen(
    files: list[UploadFile] = File(...),
    code: str = Form(...),
    dateiname: str = Form(...),
):
    """Legt die sonstige Unterlage in Ordner 05/<code>/Sonstige Unterlagen ab."""
    if not files:
        raise HTTPException(422, "Keine Datei uebergeben.")
    code = (code or "").strip()
    if not code:
        raise HTTPException(400, "Code fehlt (MV01, MV02, ...).")

    saved = []
    for f in files:
        suffix = Path(f.filename or "seite").suffix.lower() or ".pdf"
        tmp = INBOX_DIR / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-tmv-ab{len(saved)}" + suffix)
        tmp.write_bytes(await f.read())
        saved.append(tmp)

    name = sanitize_filename(dateiname or "")
    if not name:
        name = f"{code}_Sonstige Unterlage_Unterlage_{datetime.now().strftime('%d.%m.%Y')}"
    if not name.lower().endswith(".pdf"):
        name += ".pdf"

    ziel_ordner = folder_dir("05") / code / "Sonstige Unterlagen"
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    ziel = unique_path(ziel_ordner / name)
    try:
        combine_to_pdf(saved, ziel)
    finally:
        for t in saved:
            t.unlink(missing_ok=True)

    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO documents (folder, doc_type, title, file_path, ocr_text, ai_status) "
            "VALUES ('05', 'Sonstige Unterlage', ?, ?, '', 'approved')",
            (ziel.stem, str(ziel)),
        )
        conn.commit()
        doc_id = cur.lastrowid
    finally:
        conn.close()
    return {"doc_id": doc_id, "ablage_name": ziel.name}


# ---------------------------------------------------------------- Reset (nur Bearbeitungsmodus)
class AdminReset(BaseModel):
    confirm: str

@app.post("/api/admin/reset")
def admin_reset(body: AdminReset):
    """Setzt die Datenbank komplett auf Null (nur Bearbeitungsmodus).
    Erfordert die exakte Bestaetigung 'ALLES LOESCHEN'.
    Physische Ablage-Ordner bleiben unangetastet."""
    if body.confirm != "ALLES LOESCHEN":
        raise HTTPException(
            400,
            "Bestaetigung fehlt oder falsch. Bitte exakt 'ALLES LOESCHEN' eingeben "
            "(Gross-/Kleinschreibung beachten).",
        )
    conn = get_connection()
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        for t in ["payments", "costs", "documents", "leases", "tenants", "units",
                  "properties", "rooms", "depot", "insurances", "contacts", "tasks",
                  "ai_examples", "nk_abrechnungen", "audit_log"]:
            conn.execute(f"DELETE FROM {t}")
        try:
            conn.execute("DELETE FROM sqlite_sequence")
        except Exception:
            pass
        conn.commit()
        conn.execute("PRAGMA foreign_keys = ON")
    except Exception as exc:
        conn.rollback()
        raise HTTPException(500, f"Reset fehlgeschlagen: {type(exc).__name__}: {exc}")
    finally:
        conn.close()
    for f in INBOX_DIR.glob("*"):
        try:
            if f.is_file():
                f.unlink()
        except Exception:
            pass
    _ensure_physical_folders()
    conn = get_connection()
    try:
        audit(conn, "Datenbank auf Null gesetzt (Bearbeitungsmodus-Reset)")
    finally:
        conn.close()
    return {"ok": True, "message": "Datenbank wurde vollstaendig auf Null gesetzt."}


# ---------------------------------------------------------------- Dashboard
@app.get("/api/dashboard")
def dashboard(year: str | None = None):
    alle = (not year) or year == "alle"
    y = datetime.now().strftime("%Y") if alle else year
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
        costs_year = conn.execute(
            "SELECT COALESCE(SUM(amount),0) s FROM costs" + ("" if alle else " WHERE substr(date,1,4)=?"),
            () if alle else (y,),
        ).fetchone()["s"]
        payments_year = conn.execute(
            "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status != 'ruecklaeufig'"
            + ("" if alle else " AND substr(date,1,4)=?"),
            () if alle else (y,),
        ).fetchone()["s"]
        open_docs = conn.execute(
            "SELECT COUNT(*) c FROM documents WHERE ai_status='draft'"
        ).fetchone()["c"]
        tasks = to_dicts(conn.execute(
            "SELECT id, title, due_date FROM tasks WHERE done=0 "
            "ORDER BY due_date IS NULL, due_date LIMIT 6"
        ).fetchall())

        chart = {m: {"payments": 0.0, "costs": 0.0} for m in range(1, 13)}
        if alle:
            for row in conn.execute(
                "SELECT CAST(substr(date,6,2) AS INT) m, COALESCE(SUM(amount),0) s FROM payments "
                "WHERE status != 'ruecklaeufig' GROUP BY m"
            ).fetchall():
                chart[row["m"]]["payments"] = row["s"]
            for row in conn.execute(
                "SELECT CAST(substr(date,6,2) AS INT) m, COALESCE(SUM(amount),0) s FROM costs GROUP BY m"
            ).fetchall():
                chart[row["m"]]["costs"] = row["s"]
        else:
            for row in conn.execute(
                "SELECT CAST(substr(date,6,2) AS INT) m, COALESCE(SUM(amount),0) s FROM payments "
                "WHERE substr(date,1,4)=? AND status != 'ruecklaeufig' GROUP BY m", (y,)
            ).fetchall():
                chart[row["m"]]["payments"] = row["s"]
            for row in conn.execute(
                "SELECT CAST(substr(date,6,2) AS INT) m, COALESCE(SUM(amount),0) s FROM costs "
                "WHERE substr(date,1,4)=? GROUP BY m", (y,)
            ).fetchall():
                chart[row["m"]]["costs"] = row["s"]

        return {
            "year": y,
            "properties": props,
            "units": units,
            "units_total": units,
            "units_leased": leased,
            "active_leases": active_leases,
            "monthly_rent": monthly,
            "costs_year": costs_year,
            "payments_year": payments_year,
            "open_documents": open_docs,
            "tasks": tasks,
            "chart": [{"month": m, **chart[m]} for m in range(1, 13)],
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
        out = []
        for r in conn.execute(
            "SELECT id, code, name, address, plz, city, purchase_date, purchase_price, finanzierung, "
            "flur, flurstueck FROM properties ORDER BY code"
        ).fetchall():
            d = dict(r)
            notar = conn.execute(
                "SELECT id, title FROM documents WHERE property_id=? AND doc_type='Notarvertrag' "
                "ORDER BY id DESC LIMIT 1",
                (d["id"],),
            ).fetchone()
            d["notar_doc_id"] = notar["id"] if notar else None
            d["notar_title"] = notar["title"] if notar else None
            d["sonstige"] = [
                dict(s) for s in conn.execute(
                    "SELECT id, title FROM documents WHERE property_id=? AND doc_type='Sonstige Unterlage' "
                    "ORDER BY id", (d["id"],),
                ).fetchall()
            ]
            mieter = conn.execute(
                "SELECT id, name, name2 FROM tenants WHERE property_id=? AND auszugsdatum IS NULL LIMIT 1",
                (d["id"],),
            ).fetchone()
            d["mieter_id"] = mieter["id"] if mieter else None
            d["mieter_name"] = (mieter["name"] or "") if mieter else None
            d["mieter_name2"] = (mieter["name2"] or "") if mieter else None
            out.append(d)
        return out
    finally:
        conn.close()


@app.post("/api/properties", status_code=201)
async def create_property(
    code: str = Form(...),
    address: str = Form(""),
    plz: str = Form(""),
    city: str = Form(""),
    purchase_date: str = Form(""),
    finanzierung: str = Form(""),
    flur: str = Form(""),
    flurstueck: str = Form(""),
    grundstueck_flaeche: str = Form(""),
    wohnflaeche: str = Form(""),
    zimmer: str = Form(""),
    garagenstellplaetze: str = Form(""),
    raeume: str = Form(""),
    notar_doc_id: int = Form(0),
    sonstige_doc_ids: str = Form(""),
    kreditsumme: str = Form(""),
    eigenkapital: str = Form(""),
    zinssatz: str = Form(""),
    eff_zinssatz: str = Form(""),
    laufzeit_jahre: str = Form(""),
):
    """Objekt anlegen (letzter Schritt des Stufen-Flows).

    Notarvertrag und sonstige Unterlagen wurden schon vorher abgelegt
    ("Zusammenfuegen, Ablegen und Auswerten" bzw. "Datei ablegen") und werden
    hier nur noch mit dem neuen Objekt verknuepft."""
    code = (code or "").strip()
    if not code:
        raise HTTPException(400, "Code fehlt (IM01, IM02, ...).")
    if not notar_doc_id:
        raise HTTPException(
            400, "Notarvertrag ist ein Pflichtfeld. Bitte zuerst zusammenfuegen, ablegen und auswerten.")

    address = address.strip()
    plz = plz.strip()
    city = city.strip()
    name = ", ".join(x for x in [address, " ".join(x for x in [plz, city] if x)] if x) or code

    doc_ids = [notar_doc_id]
    for x in (sonstige_doc_ids or "").split(","):
        x = x.strip()
        if x.isdigit():
            doc_ids.append(int(x))

    conn = get_connection()
    try:
        fin = (finanzierung or "").strip().lower()
        fin = fin if fin in ("kredit", "eigen") else None

        def _zahl(raw, als_int=False):
            raw = (raw or "").strip().replace(".", "").replace(",", ".")
            if not raw:
                return None
            try:
                return int(float(raw)) if als_int else float(raw)
            except ValueError:
                return None

        cur = conn.execute(
            "INSERT INTO properties (code, name, address, plz, city, purchase_date, finanzierung, "
            "flur, flurstueck, grundstueck_flaeche, wohnflaeche, zimmer, garagenstellplaetze, "
            "kreditsumme, eigenkapital, zinssatz, eff_zinssatz, laufzeit_jahre) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, name, address or None, plz or None, city or None, purchase_date or None, fin,
             flur.strip() or None, flurstueck.strip() or None,
             _zahl(grundstueck_flaeche), _zahl(wohnflaeche), _zahl(zimmer, True), _zahl(garagenstellplaetze, True),
             _zahl(kreditsumme), _zahl(eigenkapital), _zahl(zinssatz), _zahl(eff_zinssatz), _zahl(laufzeit_jahre, True)),
        )
        property_id = cur.lastrowid
        for doc_id in doc_ids:
            conn.execute("UPDATE documents SET property_id=? WHERE id=?", (property_id, doc_id))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()

    # Raeume (Kueche, Bad, Wohnraum, Windfang, Terrasse ...) als Flaechen erfassen
    try:
        raum_liste = json.loads(raeume) if raeume else []
    except json.JSONDecodeError:
        raum_liste = []
    if isinstance(raum_liste, list):
        conn = get_connection()
        try:
            for ra in raum_liste:
                if not isinstance(ra, dict):
                    continue
                rname = str(ra.get("raum") or "").strip()
                rflaeche = ra.get("flaeche")
                if not rname or rflaeche is None:
                    continue
                anr = 0.25 if rname.lower() in ("terrasse", "balkon") else 1.0
                conn.execute(
                    "INSERT INTO rooms (property_id, liegenschaft, raum, flaeche, anrechnung, bemerkung) "
                    "VALUES (?,?,?,?,?,?)",
                    (property_id, name.split(",")[0], rname, float(rflaeche), anr,
                     "25 % anrechenbar (Standard)" if anr != 1.0 else None),
                )
            conn.commit()
        finally:
            conn.close()

    return {"id": property_id}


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


@app.get("/api/next-codes")
def next_codes(property_id: int):
    """Naechste freie Codes fuer Einheit und Mietverhaeltnis der Immobilie."""
    conn = get_connection()
    try:
        prop = conn.execute("SELECT code FROM properties WHERE id=?", (property_id,)).fetchone()
        if prop is None:
            raise HTTPException(404, "Objekt nicht gefunden")
        code = prop["code"]
        unit_rows = conn.execute(
            "SELECT code FROM units WHERE property_id=?", (property_id,)
        ).fetchall()
        lease_rows = conn.execute(
            "SELECT l.code FROM leases l JOIN units u ON u.id=l.unit_id WHERE u.property_id=?",
            (property_id,),
        ).fetchall()

        def next_number(codes, prefix):
            nums = []
            for c in codes:
                m = re.match(rf"^{re.escape(code)}-{prefix}(\d+)$", c["code"] or "")
                if m:
                    nums.append(int(m.group(1)))
            return (max(nums) + 1) if nums else 1

        n_unit = next_number(unit_rows, "WE")
        n_lease = next_number(lease_rows, "MV")
        return {
            "unit": f"{code}-WE{n_unit:02d}",
            "lease": f"{code}-MV{n_lease:02d}",
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- Mieter
@app.get("/api/tenants")
def list_tenants():
    conn = get_connection()
    try:
        out = []
        for r in conn.execute(
            "SELECT id, code, name, name2, email, phone, mietvertrag_doc_id, "
            "property_id, einzugsdatum, auszugsdatum, mietbeginn, mietende, "
            "kaltmiete, betriebskosten, kaution, mieterhoehung, staffelmieten "
            "FROM tenants ORDER BY code, name"
        ).fetchall():
            if r["property_id"]:
                prop = conn.execute(
                    "SELECT code, address, city FROM properties WHERE id=?", (r["property_id"],)
                ).fetchone()
                if prop:
                    r = dict(r)
                    r["property_code"] = prop["code"]
                    r["property_adresse"] = prop["address"] or ""
                else:
                    r = dict(r)
            else:
                r = dict(r)
            d = dict(r)
            if d.get("mietvertrag_doc_id"):
                mv = conn.execute(
                    "SELECT id, title FROM documents WHERE id=?", (d["mietvertrag_doc_id"],)
                ).fetchone()
                d["mietvertrag_doc_id"] = mv["id"] if mv else None
                d["mietvertrag_title"] = mv["title"] if mv else None
            else:
                d["mietvertrag_doc_id"] = None
                d["mietvertrag_title"] = None
            d["sonstige"] = [
                dict(s) for s in conn.execute(
                    "SELECT id, title FROM documents WHERE tenant_id=? AND doc_type='Sonstige Unterlage' ORDER BY id",
                    (d["id"],),
                ).fetchall()
            ]
            out.append(d)
        return out
    finally:
        conn.close()


def _de_zahl(raw):
    """'800,50' -> 800.5 (deutsche Dezimal-Eingabe)."""
    raw = (raw or "").strip().replace(".", "").replace(",", ".")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@app.post("/api/tenants", status_code=201)
async def create_tenant(
    code: str = Form(...),
    mieter1: str = Form(...),
    mieter2: str = Form(""),
    mietvertrag_doc_id: int = Form(0),
    sonstige_doc_ids: str = Form(""),
    # Flaechen/Raeume werden entgegengenommen, aber noch NICHT gespeichert -
    # wohin sie gehoeren, klaren wir, sobald feststeht, wie sie beim Mieter gezählt werden.
    grundstueck_flaeche: str = Form(""),
    wohnflaeche: str = Form(""),
    zimmer: str = Form(""),
    garagenstellplaetze: str = Form(""),
    raeume: str = Form(""),
    flur1: str = Form(""),
    flur2: str = Form(""),
    property_id: int = Form(0),
    einzugsdatum: str = Form(""),
    mietbeginn: str = Form(""),
    mietende: str = Form(""),
    kaltmiete: str = Form(""),
    betriebskosten: str = Form(""),
    kaution: str = Form(""),
    staffelmieten: str = Form(""),
    mieterhoehung: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    phone2: str = Form(""),
    email2: str = Form(""),
    geburtsdatum: str = Form(""),
    geburtsort: str = Form(""),
    geburtsdatum2: str = Form(""),
    geburtsort2: str = Form(""),
):
    """Neuen Mieter anlegen (Stufen-Flow wie beim Immobilienbestand).

    Der Mietvertrag wurde schon vorher in Ordner 05 abgelegt und wird hier nur
    noch mit dem Mieter verknuepft. Mieter 2 ist optional (z. B. Ehepaar)."""
    code = (code or "").strip()
    if not code:
        raise HTTPException(400, "Code fehlt (MV01, MV02, ...).")
    if not mietvertrag_doc_id:
        raise HTTPException(
            400, "Mietvertrag ist ein Pflichtfeld. Bitte zuerst zusammenf\u00fcgen, ablegen und auswerten.")
    mieter1 = (mieter1 or "").strip()
    if not mieter1:
        raise HTTPException(400, "Bitte mindestens Mieter 1 (Vor- und Zuname) angeben.")

    doc_ids = [mietvertrag_doc_id]
    for x in (sonstige_doc_ids or "").split(","):
        x = x.strip()
        if x.isdigit():
            doc_ids.append(int(x))

    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO tenants (code, name, name2, mietvertrag_doc_id, property_id, "
            "einzugsdatum, mietbeginn, mietende, kaltmiete, betriebskosten, kaution, staffelmieten, "
            "mieterhoehung, phone, email, phone2, email2, geburtsdatum, geburtsort, geburtsdatum2, geburtsort2) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                code, mieter1, (mieter2 or "").strip() or None, mietvertrag_doc_id,
                property_id if property_id else None,
                (einzugsdatum or "").strip() or None,
                (mietbeginn or "").strip() or None,
                (mietende or "").strip() or None,
                _de_zahl(kaltmiete),
                _de_zahl(betriebskosten),
                _de_zahl(kaution),
                (staffelmieten or "").strip() or None,
                (mieterhoehung or "").strip() or None,
                (phone or "").strip() or None,
                (email or "").strip() or None,
                (phone2 or "").strip() or None,
                (email2 or "").strip() or None,
                (geburtsdatum or "").strip() or None,
                (geburtsort or "").strip() or None,
                (geburtsdatum2 or "").strip() or None,
                (geburtsort2 or "").strip() or None,
            ),
        )
        tenant_id = cur.lastrowid
        for doc_id in doc_ids:
            conn.execute("UPDATE documents SET tenant_id=? WHERE id=?", (tenant_id, doc_id))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()

    return {"id": tenant_id}


@app.patch("/api/tenants/{tenant_id}")
def update_tenant(tenant_id: int, data: dict):
    """Mieterdaten aendern (Stift im Mieterbestand).

    Akzeptierte Felder: name, name2, email, phone, property_id, einzugsdatum,
    auszugsdatum, mietbeginn, mietende, kaltmiete, betriebskosten, kaution,
    mieterhoehung, staffelmieten. Wird property_id auf null gesetzt oder ein
    Auszugsdatum gesetzt, endet die Verknuepfung zur Immobilie."""
    erlaubt = {"name", "name2", "email", "phone", "property_id", "einzugsdatum",
               "auszugsdatum", "mietbeginn", "mietende", "kaltmiete",
               "betriebskosten", "kaution", "mieterhoehung", "staffelmieten"}
    felder = {k: v for k, v in (data or {}).items() if k in erlaubt}
    if not felder:
        raise HTTPException(400, "Keine gueltigen Felder uebergeben.")
    conn = get_connection()
    try:
        cur = conn.execute("SELECT id FROM tenants WHERE id=?", (tenant_id,))
        if not cur.fetchone():
            raise HTTPException(404, "Mieter nicht gefunden.")
        sets = []
        vals = []
        for k, v in felder.items():
            sets.append(f"{k}=?")
            if k in ("kaltmiete", "betriebskosten", "kaution") and isinstance(v, str):
                vals.append(_de_zahl(v))
            else:
                vals.append(v if v not in ("", None) else None)
        vals.append(tenant_id)
        conn.execute(f"UPDATE tenants SET {', '.join(sets)} WHERE id=?", vals)
        conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()
    return {"ok": True}


# ---------------------------------------------------------------- Verträge
@app.get("/api/leases")
def list_leases():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT l.id, l.code, l.start_date, l.end_date, l.rent_net, l.rent_nk, "
            "l.deposit, l.status, u.code AS unit_code, t.name AS tenant_name "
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
        conn.execute("UPDATE units SET status='vermietet' WHERE id=?", (l.unit_id,))
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Helfer Buchungs-IDs
def next_buchungs_id(conn, table: str, prefix: str) -> str:
    row = conn.execute(f"SELECT buchungs_id FROM {table} WHERE buchungs_id IS NOT NULL").fetchall()
    nums = [int(r["buchungs_id"].split("-")[1]) for r in row if "-" in (r["buchungs_id"] or "")]
    n = (max(nums) + 1) if nums else 1
    return f"{prefix}-{n:04d}"


def audit(conn, what: str) -> None:
    conn.execute("INSERT INTO audit_log (what) VALUES (?)", (what,))


# ---------------------------------------------------------------- Zahlungen
@app.get("/api/payments")
def list_payments():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT p.id, p.buchungs_id, p.date, p.bereich, p.kind, p.zahler, p.fuer_monat, "
            "p.amount, p.status, p.note, "
            "l.code AS lease_code, t.name AS tenant_name "
            "FROM payments p "
            "LEFT JOIN leases l ON l.id = p.lease_id "
            "LEFT JOIN tenants t ON t.id = l.tenant_id "
            "ORDER BY p.date DESC, p.id DESC"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class PaymentIn(BaseModel):
    lease_id: int | None = None
    date: str
    bereich: str = "Vermietung"
    kind: str = "Miete"
    zahler: str | None = None
    fuer_monat: str | None = None
    amount: float
    status: str = "gegangen"
    note: str | None = None
    force: bool = False


@app.post("/api/payments", status_code=201)
def create_payment(p: PaymentIn):
    if p.kind == "Kaution" and not p.force:
        raise HTTPException(
            409,
            "Kaution wird nicht als Einnahme gebucht (Regel aus der Arbeitsanweisung). "
            "Kautionen werden nur im Vertrag erfasst.",
        )
    conn = get_connection()
    try:
        buchungs_id = next_buchungs_id(conn, "payments", "E")
        cur = conn.execute(
            "INSERT INTO payments (buchungs_id, lease_id, date, bereich, kind, zahler, "
            "fuer_monat, amount, status, note) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (buchungs_id, p.lease_id, p.date, p.bereich, p.kind, p.zahler,
             p.fuer_monat, p.amount, p.status, p.note),
        )
        audit(conn, f"Einnahme {buchungs_id} gebucht: {p.date} {p.kind} {p.amount} EUR ({p.bereich})")
        conn.commit()
        return {"id": cur.lastrowid, "buchungs_id": buchungs_id}
    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


# ---------------------------------------------------------------- Kosten
@app.get("/api/costs")
def list_costs(year: str | None = None):
    conn = get_connection()
    try:
        if year:
            rows = conn.execute(
                "SELECT c.*, p.code AS property_code, u.code AS unit_code "
                "FROM costs c "
                "JOIN properties p ON p.id = c.property_id "
                "LEFT JOIN units u ON u.id = c.unit_id "
                "WHERE substr(c.date,1,4)=? ORDER BY c.date DESC, c.id DESC",
                (year,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT c.*, p.code AS property_code, u.code AS unit_code "
                "FROM costs c "
                "JOIN properties p ON p.id = c.property_id "
                "LEFT JOIN units u ON u.id = c.unit_id "
                "ORDER BY c.date DESC, c.id DESC"
            ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class CostIn(BaseModel):
    date: str
    pay_date: str | None = None
    amount: float
    creditor: str | None = None
    rechnungsnummer: str | None = None
    description: str | None = None
    vat_rate: float = 19.0
    beleg_status: str = "vorhanden"
    category: str = "Sonstiges"
    property_id: int
    unit_id: int | None = None
    document_id: int | None = None
    note: str | None = None
    force: bool = False


def check_duplicate_cost(conn, c: CostIn) -> str | None:
    if c.rechnungsnummer:
        row = conn.execute(
            "SELECT buchungs_id FROM costs WHERE rechnungsnummer=?", (c.rechnungsnummer,)
        ).fetchone()
        if row:
            return f"Rechnungsnummer {c.rechnungsnummer} ist bereits als {row['buchungs_id']} gebucht."
    if c.creditor:
        row = conn.execute(
            "SELECT buchungs_id FROM costs WHERE creditor=? AND amount=? AND date=?",
            (c.creditor, c.amount, c.date),
        ).fetchone()
        if row:
            return (f"Mögliche Doppelbuchung: {c.creditor}, {c.amount} EUR am {c.date} "
                    f"ist bereits als {row['buchungs_id']} gebucht.")
    return None


@app.post("/api/costs", status_code=201)
def create_cost(c: CostIn):
    conn = get_connection()
    try:
        if not c.force:
            dup = check_duplicate_cost(conn, c)
            if dup:
                raise HTTPException(409, dup)
        beleg_status = c.beleg_status if c.beleg_status in ("vorhanden", "fehlt", "folgt") else "vorhanden"
        if beleg_status == "fehlt" and not c.force:
            pass
        buchungs_id = next_buchungs_id(conn, "costs", "A")
        cur = conn.execute(
            "INSERT INTO costs (buchungs_id, date, pay_date, creditor, rechnungsnummer, "
            "description, amount, vat_rate, beleg_status, category, property_id, "
            "unit_id, document_id, note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (buchungs_id, c.date, c.pay_date, c.creditor, c.rechnungsnummer,
             c.description, c.amount, c.vat_rate, beleg_status, c.category,
             c.property_id, c.unit_id, c.document_id, c.note),
        )
        audit(conn, f"Ausgabe {buchungs_id} gebucht: {c.date} {c.creditor or ''} {c.amount} EUR ({c.category}, Beleg: {beleg_status})")
        conn.commit()
        return {"id": cur.lastrowid, "buchungs_id": buchungs_id}
    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.delete("/api/costs/{cost_id}")
def delete_cost(cost_id: int):
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM costs WHERE id=?", (cost_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Kosten-Eintrag nicht gefunden")
        conn.commit()
        return {"status": "deleted"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Nebenkosten
@app.get("/api/nk/{year}")
def nk_statement(year: str):
    """Vorbereitung der Nebenkostenabrechnung: Vorauszahlungen vs. umlagefaehige Kosten."""
    conn = get_connection()
    try:
        units = to_dicts(conn.execute(
            "SELECT u.id, u.code, u.label, u.area_m2, u.property_id, p.code AS property_code "
            "FROM units u JOIN properties p ON p.id=u.property_id ORDER BY u.code"
        ).fetchall())

        voraus = {}
        for row in conn.execute(
            "SELECT l.unit_id uid, COALESCE(SUM(p.amount),0) s FROM payments p "
            "JOIN leases l ON l.id=p.lease_id WHERE p.kind='Nebenkosten' "
            "AND substr(p.date,1,4)=? GROUP BY l.unit_id", (year,)
        ).fetchall():
            voraus[row["uid"]] = row["s"]

        prop_costs = {}
        for row in conn.execute(
            "SELECT property_id pid, COALESCE(SUM(amount),0) s FROM costs "
            "WHERE category='Nebenkosten' AND substr(date,1,4)=? AND unit_id IS NULL "
            "GROUP BY property_id", (year,)
        ).fetchall():
            prop_costs[row["pid"]] = row["s"]

        unit_costs = {}
        for row in conn.execute(
            "SELECT unit_id uid, COALESCE(SUM(amount),0) s FROM costs "
            "WHERE category='Nebenkosten' AND substr(date,1,4)=? AND unit_id IS NOT NULL "
            "GROUP BY unit_id", (year,)
        ).fetchall():
            unit_costs[row["uid"]] = row["s"]

        area_by_prop = {}
        for u in units:
            area_by_prop.setdefault(u["property_id"], 0.0)
            area_by_prop[u["property_id"]] += u["area_m2"] or 0.0

        result = []
        for u in units:
            area = u["area_m2"] or 0.0
            prop_total = prop_costs.get(u["property_id"], 0.0)
            prop_area = area_by_prop.get(u["property_id"], 0.0)
            share = prop_total * (area / prop_area) if prop_area else 0.0
            direct = unit_costs.get(u["id"], 0.0)
            prepaid = voraus.get(u["id"], 0.0)
            allocated = share + direct
            result.append({
                **u,
                "prepaid": prepaid,
                "allocated": allocated,
                "share": share,
                "direct": direct,
                "diff": prepaid - allocated,
            })
        return {"year": year, "units": result}
    finally:
        conn.close()


# ---------------------------------------------------------------- Controlling
@app.get("/api/controlling")
def controlling(year: str | None = None):
    y = year or datetime.now().strftime("%Y")
    conn = get_connection()
    try:
        rows = to_dicts(conn.execute(
            """
            SELECT p.id, p.code, p.name, p.purchase_price,
              (SELECT COALESCE(SUM(area_m2),0) FROM units WHERE property_id=p.id) AS area_m2,
              (SELECT COUNT(*) FROM units WHERE property_id=p.id) AS units_total,
              (SELECT COUNT(*) FROM units WHERE property_id=p.id AND status='vermietet') AS units_leased,
              (SELECT COALESCE(SUM(l.rent_net+COALESCE(l.rent_nk,0)),0) FROM leases l
                 JOIN units u ON u.id=l.unit_id WHERE u.property_id=p.id AND l.status='aktiv') AS monthly_rent,
              (SELECT COALESCE(SUM(c.amount),0) FROM costs c
                 WHERE c.property_id=p.id AND substr(c.date,1,4)=:y) AS costs_year,
              (SELECT COALESCE(SUM(pay.amount),0) FROM payments pay
                 JOIN leases l ON l.id=pay.lease_id JOIN units u ON u.id=l.unit_id
                 WHERE u.property_id=p.id AND substr(pay.date,1,4)=:y
                   AND pay.status != 'ruecklaeufig') AS payments_year
            FROM properties p ORDER BY p.code
            """,
            {"y": y},
        ).fetchall())
        for r in rows:
            annual_rent = (r["monthly_rent"] or 0.0) * 12
            costs = r["costs_year"] or 0.0
            r["annual_rent"] = annual_rent
            r["net_cashflow"] = annual_rent - costs
            price = r["purchase_price"] or 0.0
            r["yield_percent"] = ((annual_rent - costs) / price * 100) if price else None
            area = r["area_m2"] or 0.0
            r["rent_per_m2"] = ((r["monthly_rent"] or 0.0) / area) if area else None
            r["costs_per_m2"] = (costs / area) if area else None
            r["occupancy_percent"] = (
                (r["units_leased"] / r["units_total"] * 100) if r["units_total"] else None
            )
        return {"year": y, "properties": rows}
    finally:
        conn.close()


# ---------------------------------------------------------------- Aufgaben
@app.get("/api/tasks")
def list_tasks():
    conn = get_connection()
    try:
        rows = to_dicts(conn.execute(
            "SELECT * FROM tasks ORDER BY done, due_date IS NULL, due_date"
        ).fetchall())
        return rows
    finally:
        conn.close()


class TaskIn(BaseModel):
    title: str
    due_date: str | None = None


@app.post("/api/tasks", status_code=201)
def create_task(t: TaskIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO tasks (title, due_date) VALUES (?,?)", (t.title, t.due_date)
        )
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.patch("/api/tasks/{task_id}/toggle")
def toggle_task(task_id: int):
    conn = get_connection()
    try:
        conn.execute("UPDATE tasks SET done = 1 - done WHERE id=?", (task_id,))
        conn.commit()
        return {"status": "toggled"}
    finally:
        conn.close()


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Aufgabe nicht gefunden")
        conn.commit()
        return {"status": "deleted"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Kontakte
CONTACT_KINDS = ["Handwerker", "Firma", "Behörde", "Versicherung", "Notar", "Verwalter", "Sonstiges"]


@app.get("/api/contacts")
def list_contacts(kind: str | None = None):
    conn = get_connection()
    try:
        if kind:
            rows = conn.execute("SELECT * FROM contacts WHERE kind=? ORDER BY name", (kind,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM contacts ORDER BY kind, name").fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


class ContactIn(BaseModel):
    kind: str = "Sonstiges"
    name: str
    company: str | None = None
    email: str | None = None
    phone: str | None = None
    street: str | None = None
    zip: str | None = None
    city: str | None = None
    notes: str | None = None


@app.post("/api/contacts", status_code=201)
def create_contact(c: ContactIn):
    if c.kind not in CONTACT_KINDS:
        raise HTTPException(400, "Unbekannte Kontaktart")
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO contacts (kind, name, company, email, phone, street, zip, city, notes) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (c.kind, c.name, c.company, c.email, c.phone, c.street, c.zip, c.city, c.notes),
        )
        audit(conn, f"Kontakt angelegt: {c.kind} - {c.name}")
        conn.commit()
        return {"id": cur.lastrowid}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


@app.delete("/api/contacts/{contact_id}")
def delete_contact(contact_id: int):
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Kontakt nicht gefunden")
        conn.commit()
        return {"status": "deleted"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Dokumente
@app.get("/api/documents")
def list_documents():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, folder, doc_type, title, ai_status, amount, doc_date, creditor, "
            "created_at, steuerlich, nk_relevant FROM documents ORDER BY id DESC"
        ).fetchall()
        return to_dicts(rows)
    finally:
        conn.close()


# ---------------------------------------------------------------- Statisch
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
