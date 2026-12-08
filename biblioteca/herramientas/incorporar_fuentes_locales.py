"""Incorpora un lote de fuentes locales con clasificación revisada y copia verificable."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from archivo_fuentes import (
    BIB, FUENTES_LOCALES, archivar, cargar, clave_ruta, guardar_copia, guardar_json, huella, resolver_original,
    ruta_por_huella,
)
from catalogar_recursos import LOCALES, SALIDA as CATALOGO, identidad, publicar_catalogo
from cruzar_recursos_locales import BRUTO, DESCARGAS, ESCRITORIOS

FICHAS = LOCALES
CARPETAS = {
    "telegram": DESCARGAS / "Telegram Desktop",
    "descargas": DESCARGAS,
    "escritorio": ESCRITORIOS[1],
    "bruto": BRUTO,
    "certificacion-ens": FUENTES_LOCALES / "certificacion-ens",
    "pastillas-pony": FUENTES_LOCALES / "pastillas-pony",
}
PLANO = {".txt", ".md", ".csv", ".tsv"}
PANDOC = {".docx": "docx", ".pptx": "pptx", ".odt": "odt", ".rtf": "rtf", ".html": "html"}
IMAGENES = {".jpg", ".jpeg", ".png", ".webp"}
TESSERACT = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
ADMINISTRATIVO = "documentación administrativa reservada"


def leer_fichas():
    return json.loads(FICHAS.read_text(encoding="utf-8"))["fuentes"] if FICHAS.is_file() else {}


def texto_pdf(ruta):
    import pymupdf

    partes = []
    revisar = []
    with pymupdf.open(ruta) as doc:
        for i, pagina in enumerate(doc, 1):
            texto = pagina.get_text(sort=True).strip()
            if len(texto) < 30 and pagina.get_images():
                revisar.append(i)
            partes.append(f"--- Página {i} ---\n{texto}")
    return {"metodo": "texto por página", "paginas": len(partes), "paginas_ocr": revisar,
            "texto": "\n\n".join(partes), "caracteres": sum(len(p.split("\n", 1)[1]) for p in partes)}


def texto_xlsx(ruta):
    espacio = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    lineas = []
    with ZipFile(ruta) as z:
        if "xl/sharedStrings.xml" in z.namelist():
            comun = ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
            textos = ["".join(n.itertext()) for n in comun.findall("x:si", espacio)]
        else:
            textos = []
        for nombre in sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            lineas.append(Path(nombre).name)
            hoja = ElementTree.fromstring(z.read(nombre))
            for fila in hoja.findall(".//x:row", espacio):
                campos = []
                for c in fila.findall("x:c", espacio):
                    valor = c.findtext("x:v", default="", namespaces=espacio)
                    if c.get("t") == "s" and valor:
                        valor = textos[int(valor)]
                    elif c.get("t") == "inlineStr":
                        cadena = c.find("x:is", espacio)
                        valor = "".join(cadena.itertext()) if cadena is not None else ""
                    f = c.findtext("x:f", default="", namespaces=espacio)
                    if valor or f:
                        campos.append(f"{c.get('r', '')} {valor}" + (f" (fórmula ={f})" if f else ""))
                if campos:
                    lineas.append("\t".join(campos))
    return "\n".join(lineas)


def extraer_fuente(ruta, id_fuente, clase):
    salida = FUENTES_LOCALES / "lectura" / f"{id_fuente}.json"
    if salida.exists():
        return salida, json.loads(salida.read_text(encoding="utf-8"))
    ext = ruta.suffix.lower()
    res = {"metodo": "fuente íntegra", "paginas": None, "paginas_ocr": [], "texto": ""}
    if clase == ADMINISTRATIVO:
        res["metodo"] = "copia administrativa reservada"
    elif ext == ".pdf":
        res = texto_pdf(ruta)
    elif ext in PLANO:
        datos = ruta.read_bytes()
        try:
            res["texto"] = datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            res["texto"] = datos.decode("cp1252")
        res["metodo"] = "texto íntegro"
    elif ext in PANDOC and clase != "herramienta":
        # La copia original conserva tablas, imágenes y formato aunque difiera el texto extraído.
        r = subprocess.run(["pandoc", "-f", PANDOC[ext], "-t", "plain", "--wrap=none", str(ruta)],
                           capture_output=True, check=True, timeout=150)
        res["texto"] = r.stdout.decode("utf-8")
        res["metodo"] = "texto íntegro con Pandoc"
    elif ext in IMAGENES:
        res["metodo"] = "lámina conservada"
    elif ext == ".xlsx":
        res.update(texto=texto_xlsx(ruta), metodo="lectura de celdas de la hoja")
    res.setdefault("caracteres", len(res["texto"]))
    guardar_json(salida, res)
    return salida, res


def transcribir_ocr(ruta, datos, tessdata):
    import pymupdf

    def ocr(entrada):
        r = subprocess.run([str(TESSERACT), "stdin", "stdout", "--tessdata-dir", str(tessdata),
                            "-l", "spa", "--psm", "3"], input=entrada, check=True, capture_output=True, timeout=120,
                           env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        return r.stdout.decode("utf-8").strip()

    indices = datos["paginas_ocr"]
    if indices and ruta.suffix.lower() == ".pdf":
        paginas = re.split(r"(?m)^--- Página \d+ ---\n", datos["texto"])[1:]
        resultados = {r["pagina"]: r for r in datos.get("resultado_ocr", [])}
        with pymupdf.open(ruta) as pdf:
            for n in indices:
                texto = ocr(pdf[n - 1].get_pixmap(dpi=180, colorspace=pymupdf.csGRAY).tobytes("png"))
                if len(texto) > len(paginas[n - 1].strip()):
                    paginas[n - 1] = texto
                resultados[n] = {"pagina": n, "caracteres": len(texto)}
        datos["texto"] = "\n\n".join(f"--- Página {n} ---\n{t.strip()}" for n, t in enumerate(paginas, 1))
        datos["caracteres"] = sum(len(t.strip()) for t in paginas)
        datos["metodo"] = "texto por página y OCR local"
        datos["resultado_ocr"] = list(resultados.values())
        datos["paginas_ocr"] = [r["pagina"] for r in resultados.values() if r["caracteres"] < 20]
    elif ruta.suffix.lower() in IMAGENES and "resultado_ocr" not in datos:
        texto = ocr(ruta.read_bytes())
        datos.update(texto=texto, caracteres=len(texto), metodo="lámina y OCR local",
                     resultado_ocr=[{"pagina": 1, "caracteres": len(texto)}])
    return datos


def leer_lote(path):
    temas_validos = {
        f"{pid}/{t['id']}"
        for pid in ("tai-2026", "cyl-soporte-2026")
        for t in json.loads((BIB / "programas" / f"{pid}.json").read_text(encoding="utf-8"))["temas"]
    }
    for linea in path.read_text(encoding="utf-8-sig").splitlines():
        if not linea or linea.startswith("#"):
            continue
        ubicacion, clase, temas, nombre = linea.split("\t")
        base = CARPETAS[ubicacion].resolve()
        ruta = (base / nombre).resolve()
        ids = temas.split(",") if temas else []
        if not ruta.is_relative_to(base) or set(ids) - temas_validos:
            raise ValueError(f"Ruta o tema inválido en el lote: {linea}")
        yield ruta, clase, ids


def incorporar(lote, *, retirar=True, tessdata=None):
    fichas = leer_fichas()
    registro = cargar()
    nuevas = Counter()
    incidencias = []
    for ruta, clase, temas in leer_lote(lote):
        try:
            clave = clave_ruta(ruta)
            archivo = resolver_original(ruta, registro)
            if not archivo.is_file():
                raise FileNotFoundError(ruta)
            sha = huella(archivo)
            previa = fichas.get(sha, {})
            activa = archivo if archivo.is_relative_to(FUENTES_LOCALES) else guardar_copia(
                archivo, ruta_por_huella(FUENTES_LOCALES / "documentos", sha, ruta.suffix), sha)
            salida, lectura = extraer_fuente(activa, sha, clase)
            if clase != ADMINISTRATIVO and tessdata and (not lectura.get("resultado_ocr") or lectura["paginas_ocr"]):
                lectura = transcribir_ocr(activa, lectura, tessdata)
                guardar_json(salida, lectura)
            texto = lectura["texto"]
            anexos = list(dict.fromkeys([*previa.get("originales", []), str(ruta)]))
            ficha = {"id": identidad(activa), "sha256": sha, "nombre": previa.get("nombre") or ruta.name,
                     "origen": "fuente local cotejada", "ruta": str(activa), "dentro_de": None, "miembro": None,
                     "clase": clase, "originales": anexos, "lectura": str(salida),
                     "reservada": clase == ADMINISTRATIVO,
                     "metodo": lectura["metodo"], "paginas": lectura["paginas"], "caracteres": lectura["caracteres"],
                     "paginas_ocr": lectura["paginas_ocr"], "necesita_ocr": bool(lectura["paginas_ocr"]),
                     "temas": [{"tema": tid, "p": 1.0} for tid in dict.fromkeys([
                         *(t["tema"] for t in previa.get("temas", [])), *temas
                     ])],
                     "extracto": re.sub(r"\s+", " ", texto[:400]).strip()}
            if clase != ADMINISTRATIVO and activa.suffix.lower() == ".pdf" and not ficha["caracteres"]:
                ficha["necesita_ocr"] = True
            fichas[sha] = ficha
            guardar_json(FICHAS, {"schema": 1, "fuentes": fichas}, indent=2)
            if retirar and ruta.is_file() and not ficha["necesita_ocr"]:
                evidencia = "Fuente cotejada para consulta. Ficha y texto en incorporados-locales.json."
                archivar(ruta, sha, evidencia, mover=True, fuente=activa, registro=registro)
                nuevas["originales retirados"] += 1
            nuevas["fichas actualizadas"] += 1
        except (OSError, BadZipFile, ElementTree.ParseError, IndexError, subprocess.SubprocessError, ValueError) as exc:
            incidencias.append({"origen": str(ruta), "error": str(exc)})
    datos = json.loads(CATALOGO.read_text(encoding="utf-8")) if CATALOGO.exists() else {}
    publicar_catalogo(datos.get("recursos", []))
    return nuevas, incidencias


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lote", type=Path)
    ap.add_argument("--sin-retirar", action="store_true")
    ap.add_argument("--ocr", type=Path, help="directorio tessdata español")
    args = ap.parse_args()
    if args.ocr and not (args.ocr / "spa.traineddata").is_file():
        ap.error("Falta spa.traineddata en el directorio indicado.")
    cifras, incidencias = incorporar(args.lote, retirar=not args.sin_retirar, tessdata=args.ocr)
    print(dict(cifras))
    print(json.dumps(incidencias, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
