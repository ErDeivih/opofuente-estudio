"""Cataloga por tema todos los documentos del fondo (bruto de Telegram y Drive, Escritorio) y de las
carpetas que se indiquen, para que el lector muestre en cada tema sus recursos relacionados.

  python -B biblioteca/herramientas/catalogar_recursos.py [--carpeta RUTA ...]

Lee (sin modificarla) la cola del fondo datos/fondo/cola.json. Extrae el texto de cada documento una
sola vez (caché por identidad en biblioteca/cache/texto), detecta qué clase de recurso es (test,
plantilla de respuestas, supuesto, norma, temario...) y propone los temas de TAI y de Soporte CyL más
parecidos. Escribe biblioteca/recursos/recursos.json y biblioteca/lector/recursos.js.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import zlib
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from archivo_fuentes import cargar as cargar_archivo, clave_ruta, guardar_json, resolver_original

BIB = Path(__file__).resolve().parents[1]
ROOT = BIB.parent
COLA = ROOT / "datos" / "fondo" / "cola.json"
CACHE = BIB / "cache" / "texto"
SALIDA = BIB / "recursos" / "recursos.json"
INVENTARIO = BIB / "recursos" / "inventario-maestro.json"
LOCALES = BIB / "recursos" / "incorporados-locales.json"
DOCS = {".pdf", ".docx", ".doc", ".txt", ".md", ".html", ".htm", ".odt", ".rtf", ".pptx", ".xlsx", ".xls", ".csv"}
LEIBLES = {".pdf", ".docx", ".txt", ".md", ".html", ".htm", ".odt", ".rtf", ".pptx"}


def identidad(p: Path) -> str:
    crc = 0
    with open(p, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            crc = zlib.crc32(bloque, crc)
    return f"{p.stat().st_size:x}-{crc & 0xffffffff:08x}"


def extraer(p: Path, ident: str, miembro=None) -> dict:
    c = CACHE / f"{ident}.json"
    if c.exists():
        try:
            return json.loads(c.read_text(encoding="utf-8"))
        except Exception:
            pass
    ext = Path(miembro or p).suffix.lower()
    res = {"paginas": None, "texto": "", "metodo": ""}
    try:
        datos = None
        if miembro:
            with ZipFile(p) as z:
                datos = z.read(miembro)
        if ext == ".pdf":
            import pymupdf
            pdf = pymupdf.open(stream=datos, filetype="pdf") if miembro else pymupdf.open(p)
            with pdf as d:
                res["paginas"] = len(d)
                res["texto"] = "\n".join(d[i].get_text() for i in range(min(len(d), 80)))
                res["metodo"] = "capa de texto"
        elif ext in (".docx", ".odt", ".rtf", ".pptx", ".html", ".htm"):
            fmt = {".docx": "docx", ".odt": "odt", ".rtf": "rtf", ".pptx": "pptx", ".html": "html", ".htm": "html"}[ext]
            r = subprocess.run(["pandoc", "-f", fmt, "-t", "plain", "--wrap=none", "-" if miembro else str(p)],
                               input=datos, capture_output=True, timeout=180)
            res["texto"], res["metodo"] = r.stdout.decode("utf-8", errors="replace"), "pandoc"
        elif ext in (".txt", ".md"):
            res["texto"], res["metodo"] = (datos if miembro else p.read_bytes()).decode("utf-8", errors="replace"), "texto"
    except Exception as e:
        res["metodo"] = f"error: {e}"[:200]
    res["texto"] = res["texto"][:120000]
    CACHE.mkdir(parents=True, exist_ok=True)
    c.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


def clase_de(nombre: str, texto: str) -> str:
    n = nombre.lower()
    t = texto[:40000].lower()
    preguntas = len(re.findall(r"(?m)^\s*\d{1,3}\s*[.)-]\s*\S", texto[:60000]))
    opciones = len(re.findall(r"(?m)^\s*[a-d]\s*[).]\s*\S", texto[:60000]))
    if re.search(r"plantilla|respuestas|soluci[oó]n|solucionario|clave", n):
        return "soluciones"
    if "supuesto" in n or "caso práctico" in t[:3000] or "supuesto práctico" in t[:3000]:
        return "supuesto"
    if opciones >= 12 and preguntas >= 8 or re.search(r"\btest\b|examen|cuestionario|simulacro|pregunta", n):
        return "test"
    if re.search(r"\bboe\b|ley |real decreto|reglamento|orden ", n) or "boletín oficial del estado" in t[:4000]:
        return "norma"
    if re.search(r"anki|mazo|flashcard", n):
        return "tarjetas"
    if re.search(r"resumen|esquema|chuleta|infograf|mapa", n):
        return "resumen"
    return "temario" if len(texto) > 3000 else "otro"


def cargar_temas():
    docs, ids, titulos = [], [], {}
    for prog in ("tai-2026", "cyl-soporte-2026"):
        pr = json.loads((BIB / "programas" / f"{prog}.json").read_text(encoding="utf-8"))
        for t in pr["temas"]:
            extra = ""
            f = BIB / "tex" / prog / t["id"] / "tema.tex"
            if f.exists():
                extra = re.sub(r"\\[a-zA-Z]+|[{}\[\]]", " ", f.read_text(encoding="utf-8", errors="replace")[:200000])
            docs.append((t["epigrafe"] + " ") * 10 + extra)
            ids.append(f"{prog}/{t['id']}")
            titulos[f"{prog}/{t['id']}"] = t["epigrafe"]
    return docs, ids, titulos


def candidatos(carpetas: list[Path]):
    vistos = set()
    archivo = cargar_archivo()
    if COLA.exists():
        for e in json.loads(COLA.read_text(encoding="utf-8")):
            if e.get("type") not in ("documento", "tabla"):
                continue
            rf = e.get("read_from") or {}
            rutas = []
            if "member_offset" not in rf and rf.get("path"):
                rutas.append(Path(rf["path"]))
            rutas += [Path(x["path"]) for x in e.get("existing") or [] if x.get("path")]
            ruta = next((r for r in rutas if resolver_original(r, archivo).is_file()), None)
            nombre = Path(rf.get("name") or (str(ruta) if ruta else e["id"])).name
            origen = rf.get("origin", "fondo")
            yield {"identity": e["id"], "nombre": nombre, "origen": origen, "ruta": str(ruta) if ruta else None,
                   "dentro_de": rf.get("path") if "member_offset" in rf else None, "estado_fondo": e.get("state")}
            vistos.add(e["id"])
    for c in carpetas:
        raiz = clave_ruta(c)
        originales = [Path(e["origen"]) for k, e in archivo.items() if k.startswith(raiz + os.sep)]
        for original in sorted(set(c.rglob("*")).union(originales)):
            p = resolver_original(original, archivo)
            if p.is_file() and p.suffix.lower() in DOCS:
                try:
                    ident = identidad(p)
                except OSError:
                    continue
                if ident in vistos:
                    continue
                vistos.add(ident)
                yield {"identity": ident, "nombre": original.name, "origen": "nuevo: " + c.name, "ruta": str(original),
                       "dentro_de": None, "estado_fondo": "no catalogado"}


def incorporar_documentos(items):
    filas = json.loads(INVENTARIO.read_text(encoding="utf-8"))["archivos"]
    por_id = {f["identity"]: f for f in items}
    for f in sorted(filas, key=lambda fila: bool(fila.get("miembro"))):
        ident = f.get("identidad_crc32")
        if (not ident or not f["disponible"] or Path(f["nombre"]).suffix.lower() not in LEIBLES
                or f.get("bytes", 0) > 128 * 1024 * 1024):
            continue
        previo = por_id.get(ident)
        if previo and previo["ruta"]:
            continue
        miembro = f.get("miembro")
        por_id[ident] = {"identity": ident, "nombre": f["nombre"], "origen": f["origenes"][0], "ruta": f["ruta"],
                         "miembro": miembro, "dentro_de": f["ruta"] if miembro else None}
    return list(por_id.values())


def publicar_catalogo(salida):
    por_id = {s["id"]: s for s in salida}
    if LOCALES.exists():
        fuentes = json.loads(LOCALES.read_text(encoding="utf-8"))["fuentes"]
        for ficha in fuentes.values():
            if ficha.get("reservada"):
                por_id.pop(ficha["id"], None)
            else:
                por_id[ficha["id"]] = ficha
    salida = list(por_id.values())
    resumen = {
        "documentos": len(salida),
        "con_texto": sum(1 for s in salida if s["caracteres"] >= 300),
        "necesitan_ocr": sum(1 for s in salida if s["necesita_ocr"]),
        "sin_copia": sum(1 for s in salida if not s["ruta"]),
        "por_clase": {},
    }
    por_tema = {}
    for s in salida:
        resumen["por_clase"][s["clase"]] = resumen["por_clase"].get(s["clase"], 0) + 1
        for t in s["temas"]:
            por_tema.setdefault(t["tema"], []).append(s["id"])
    datos = {"generado": time.strftime("%Y-%m-%d %H:%M"), "resumen": resumen, "recursos": salida,
             "por_tema": {k: len(v) for k, v in por_tema.items()}}
    guardar_json(SALIDA, datos)
    ligero = {"generado": datos["generado"], "resumen": resumen,
              "recursos": [{k: s[k] for k in ("id", "nombre", "origen", "paginas", "clase", "necesita_ocr", "temas", "caracteres")}
                           | {"legible": bool(s["ruta"])} for s in salida]}
    (BIB / "lector" / "recursos.js").write_text("window.OPO_RECURSOS = " + json.dumps(ligero, ensure_ascii=False) + ";\n",
                                              encoding="utf-8")
    return resumen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--carpeta", action="append", default=[], help="carpeta adicional que recorrer")
    ap.add_argument("--inventario", action="store_true", help="incluye todos los documentos legibles del inventario, también en ZIP")
    ap.add_argument("--hilos", type=int, default=8)
    a = ap.parse_args()
    t0 = time.time()
    items = list(candidatos([Path(x) for x in a.carpeta]))
    if a.inventario:
        items = incorporar_documentos(items)
    print(f"{len(items)} documentos candidatos", flush=True)

    def procesar(it):
        r = it["ruta"]
        if not r:
            return {**it, "texto": "", "metodo": "sin copia legible", "paginas": None}
        p = resolver_original(r)
        miembro = it.get("miembro")
        if Path(miembro or p).suffix.lower() not in LEIBLES:
            return {**it, "texto": "", "metodo": "formato sin extractor", "paginas": None}
        x = extraer(p, it["identity"], miembro)
        return {**it, **x}

    with ThreadPoolExecutor(max_workers=a.hilos) as ex:
        hechos = list(ex.map(procesar, items))
    print(f"texto extraído en {time.time() - t0:.0f} s", flush=True)

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel
    docs, ids, titulos = cargar_temas()
    v = TfidfVectorizer(strip_accents="unicode", lowercase=True, sublinear_tf=True, max_features=80000,
                        ngram_range=(1, 2), max_df=0.6)
    X = v.fit_transform(docs)
    salida = []
    for h in hechos:
        txt = h.get("texto") or ""
        nombre = re.sub(r"[_@\-]+", " ", Path(h["nombre"]).stem)
        clase = clase_de(h["nombre"], txt)
        temas = []
        if txt.strip() or nombre:
            s = linear_kernel(v.transform([(nombre + " ") * 6 + txt[:60000]]), X).ravel()
            for prog in ("tai-2026", "cyl-soporte-2026"):
                idx = [i for i, k in enumerate(ids) if k.startswith(prog)]
                orden = sorted(idx, key=lambda i: -s[i])[:3]
                temas += [{"tema": ids[i], "p": round(float(s[i]), 3)} for i in orden if s[i] >= 0.04]
        legible = len(txt.strip()) >= 300
        salida.append({"id": h["identity"], "nombre": h["nombre"], "origen": h["origen"], "ruta": h["ruta"],
                       "dentro_de": h["dentro_de"], "miembro": h.get("miembro"), "paginas": h.get("paginas"), "caracteres": len(txt),
                       "clase": clase, "necesita_ocr": bool(h["ruta"]) and not legible and Path(h["nombre"]).suffix.lower() == ".pdf",
                       "metodo": h.get("metodo"), "temas": temas,
                       "extracto": re.sub(r"\s+", " ", txt[:400]).strip()})
    resumen = publicar_catalogo(salida)
    print(json.dumps(resumen, ensure_ascii=False, indent=1))
    print(f"Hecho en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
