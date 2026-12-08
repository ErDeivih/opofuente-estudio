"""Registra materiales y extrae candidatos de fotos con página y método de lectura."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from rutas_fondo import ruta_escaneo
import re

from publicar_estudio import D, ROOT, atomic_json, encode, load, normalize, options_valid
RESULTS = ROOT / "informes"
BOOK = ruta_escaneo() / "data" / "books" / "cuestionarios"
RECORDS = ROOT / "datos" / "estudio-ocr-revision.json"
MEDIA = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".mp4", ".mov"}
DOCUMENTS = MEDIA | {".pdf", ".txt", ".md", ".docx", ".doc", ".odt", ".zip", ".rar", ".7z", ".apkg"}
CHOICE = re.compile(r"^\s*([a-d])\s*[).]\s*(\S.*)$", re.I)
ITEM = re.compile(r"^\s*(\d{1,3})[.)]\s*(\D.{7,})$")
KEY = re.compile(r"^\s*(\d{1,3})[.)]\s*([a-d])\s*[).]\s*(\S.*)$", re.I)
HEADER = re.compile(r"^\s*(test de tema\s*\d+|test parcial(?:\s*\d+)?|test de examen(?:\s*\d+)?|supuesto pr[aá]ctico(?:\s*\d+)?)\s*[.:—-]?\s*$", re.I)
BLOCK = re.compile(r"^\s*bloque\s+([iv]{1,4})\s*$", re.I)
NOISE = re.compile(r"^\s*(?:adams|enunciados|soluciones|\d{1,3}|id\s*\d+|test de temas\.\s*enunciados)\s*$", re.I)
UNREADABLE = re.compile(r"\[\?\]|\bilegible\b|\ufffd", re.I)
MANUAL_PAGES = {
    "pagina_0223.jpg": "Simulacros de examen · Enunciados",
    "pagina_0263.jpg": "Simulacros de examen · Soluciones",
}


def file_report(root, select=None):
    files = [p for p in root.rglob("*") if p.is_file() and (select is None or p.suffix.lower() in select)]
    extensions = Counter(p.suffix.lower() or "(sin extensión)" for p in files)
    placeholders = [str(p.relative_to(root)) for p in files if p.stat().st_size <= 1]
    return {"path": str(root), "available": root.is_dir(), "count": len(files),
            "extensions": dict(extensions), "placeholders": placeholders}


def read_text(p):
    if not p.is_file():
        return ""
    return p.read_text(encoding="utf-8-sig", errors="replace").strip()


def book_report(folder):
    captures = [p for p in (folder / "capturas").glob("*") if p.suffix.lower() in MEDIA]
    pages = [p for p in (folder / "20-pages").glob("*") if p.suffix.lower() in MEDIA]
    original = [p for p in (folder / "raw").glob("*") if p.suffix.lower() in MEDIA]
    texts = {
        lane: {p.stem for p in (folder / lane).glob(glob) if len(read_text(p)) > 10}
        for lane, glob in [("texto_ia", "*.md"), ("ocr_local", "*.txt"), ("ocr_tesseract", "*.txt"),
                           ("ocr_tesseract_pliegos", "*.txt"), ("30-text", "*.txt"),
                           ("ocr_orientado", "*.txt"), ("ocr_tesseract_rectificadas", "*.txt")]
    }
    scan_ocr = texts["30-text"] | texts["ocr_orientado"] | texts["ocr_tesseract_rectificadas"]
    capture_ocr = texts["texto_ia"] | texts["ocr_local"] | texts["ocr_tesseract"] | texts["ocr_tesseract_pliegos"]
    if folder == BOOK:
        texts["lectura_manual"] = {p.stem for p in captures if p.name in MANUAL_PAGES}
        capture_ocr |= texts["lectura_manual"]
    return {"capturas": len(captures), "paginas_rectificadas": len(pages), "originales_en_raw": len(original),
            "texto_por_metodo": {lane: len(ids) for lane, ids in texts.items()},
            "capturas_sin_texto_directo": [p.name for p in sorted(captures) if p.stem not in capture_ocr],
            "paginas_rectificadas_sin_texto": [p.name for p in sorted(pages) if p.stem not in scan_ocr]}


def candidates(text):
    pending = None
    rows = []
    for raw in text.splitlines():
        line = raw.strip().lstrip("*").rstrip("*").strip()
        if not line or NOISE.fullmatch(line) or HEADER.fullmatch(line) or BLOCK.fullmatch(line):
            continue
        start = ITEM.match(line)
        option = CHOICE.match(line)
        if start:
            if pending:
                rows.append(pending)
            pending = {"number": int(start[1]), "e": start[2], "o": []}
            continue
        if not pending:
            continue
        if option:
            # Si falta una letra o el OCR invierte las columnas, conserva el registro como incompleto.
            position = ord(option[1].casefold()) - ord("a")
            if position == len(pending["o"]):
                pending["o"].append(option[2])
            else:
                pending["out_of_order"] = True
            continue
        if not pending["o"]:
            pending["e"] += " " + line
        elif len(pending["o"]) < 4:
            pending["o"][-1] += " " + line
    if pending:
        rows.append(pending)
    return rows


def photo_structure(candidate):
    _, text = candidate
    rows = [row for spread in text.split("\f") for row in candidates(spread)]
    complete = sum(options_valid(row) and not row.get("out_of_order") for row in rows)
    keys = sum(bool(KEY.match(line)) for line in text.splitlines())
    return max(2 * complete, keys), min(len(text), 2500)


def review_photos():
    pages, rows, solution_rows = [], [], []
    seen = set()
    active_block = ""
    sections = {"questions": "", "solutions": ""}
    for img in sorted((BOOK / "capturas").glob("*.jpg")):
        if img.name in MANUAL_PAGES:
            active_block = "simulacros"
            sections = {"questions": "", "solutions": ""}
            pages.append({"photo": img.name, "method": "lectura_manual", "kind": "separador",
                          "heading": MANUAL_PAGES[img.name]})
            continue
        options = [(method, read_text(BOOK / method / f"{img.stem}.{ext}"))
                   for method, ext in [("texto_ia", "md"), ("ocr_tesseract_pliegos", "txt"),
                                       ("ocr_tesseract", "txt"), ("ocr_local", "txt")]]
        viable = [(method, text) for method, text in options if len(text) > 10]
        if not viable:
            pages.append({"photo": img.name, "kind": "sin texto"})
            continue
        source, text = max(viable, key=photo_structure)
        lines = text.splitlines()
        parsed_blocks = [m[1].lower() for line in lines if (m := BLOCK.fullmatch(line))]
        if parsed_blocks and parsed_blocks[-1] != active_block:
            active_block = parsed_blocks[-1]
            sections = {"questions": "", "solutions": ""}
        headings = [m[1] for line in lines if (m := HEADER.fullmatch(line.strip("#* ")))]
        key_rows = [m for line in lines if (m := KEY.match(line))]
        matches = [row for spread in text.split("\f") for row in candidates(spread)]
        if any(stripped in ("soluciones", "test de temas test parcial soluciones")
               for line in lines if (stripped := normalize(line))) or len(key_rows) >= 3:
            kind = "soluciones"
            if headings:
                sections["solutions"] = headings[-1]
            solution_rows.extend({"photo": img.name, "section": sections["solutions"], "block": active_block,
                                  "number": int(m[1]), "choice": m[2].lower(), "answer": m[3]} for m in key_rows)
        elif matches or headings:
            kind = "supuesto" if any(h.casefold().startswith("supuesto") for h in headings) else "cuestionario"
            if headings:
                sections["questions"] = headings[-1]
            for row in matches:
                if row.get("out_of_order") or not options_valid(row) or UNREADABLE.search(row["e"] + " ".join(row["o"])):
                    continue
                signature = normalize(row["e"]), tuple(normalize(s) for s in row["o"])
                if signature in seen:
                    continue
                seen.add(signature)
                identity = sha256(encode(signature)).hexdigest()[:16]
                rows.append({**row, "id": f"adams-{identity}", "photo": img.name, "method": source,
                             "block": active_block, "section": sections["questions"], "status": "pendiente de cotejo"})
        else:
            kind = "portada o índice" if "indice" in normalize(text[:120]) or "presentacion" in normalize(text[:120]) else "texto por clasificar"
        pages.append({"photo": img.name, "method": source, "kind": kind})
    keys = defaultdict(list)
    for key in solution_rows:
        if key["block"] and key["section"]:
            identifier = key["block"], normalize(key["section"]), key["number"]
            keys[identifier].append(key)
    for row in rows:
        identifier = row["block"], normalize(row["section"]), row["number"]
        hints = []
        for key in keys[identifier]:
            index = ord(key["choice"]) - ord("a")
            answer = normalize(re.sub(r"\(Tema \d+\)\s*$", "", key["answer"], flags=re.I))
            if len(answer.split()) >= 3 and answer == normalize(row["o"][index]):
                hints.append({"photo": key["photo"], "choice": key["choice"], "answer": key["answer"]})
        if len(hints) == 1:
            row["possible_solution"] = hints[0]
    return {"pages": pages, "questions": rows, "solutions": solution_rows}


def main():
    books = BOOK.parent
    paths = [ROOT / "entrada", D / "bruto", D / "bruto-docs", D / "bruto-texto",
             D / "fuentes", D / "c_all", D / "web", D / "cyl",
             Path.home() / "Desktop", books.parent / "inbox"]
    scans = {p.name: book_report(p) for p in sorted(books.iterdir())
             if p.is_dir() and not p.name.startswith(("_", "demo", "prueba", "test", "simfotos"))}
    duplicates = RESULTS / "capturas-equivalentes.json"
    if duplicates.is_file():
        for book, matches in load(duplicates).items():
            if book not in scans:
                continue
            report = scans[book]
            exact = matches["exact_duplicates"]
            report["duplicados_exactos"] = len(exact)
            report["capturas_sin_texto_ni_equivalente"] = [p for p in report["capturas_sin_texto_directo"] if p not in exact]
    report = {"paths": [file_report(p, DOCUMENTS) for p in paths], "books": scans}
    for path in [D / "catalogo.json", D / "escaneo_ingerido.json"]:
        report.setdefault("indexes", {})[path.name] = str(path)
    review = review_photos()
    report["cuestionarios"] = {"clases": dict(Counter(p["kind"] for p in review["pages"])),
                              "candidatas": len(review["questions"]), "respuestas_extraidas": len(review["solutions"]),
                              "candidatas_con_posible_solucion": sum("possible_solution" in row for row in review["questions"])}
    atomic_json(RESULTS / "inventario-estudio.json", encode(report))
    atomic_json(RECORDS, encode(review))
    print(report["cuestionarios"])


if __name__ == "__main__":
    main()
