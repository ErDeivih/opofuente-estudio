"""Cruza capturas con sus transcripciones y ejecuta OCR de contraste cuando falta texto."""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rutas_fondo import ruta_escaneo

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
LIBROS = ruta_escaneo() / "data" / "books"
SALIDA = ROOT / "datos" / "fondo" / "ocr-cotejo-capturas"
INFORME = ROOT / "informes" / "auditoria-capturas-libros.json"
TESSERACT = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
TESSDATA = ROOT / ".ocr" / "tessdata-recursos"
ESTUDIO = ("4-der", "4-der-bueno", "4-izq", "4.1", "bloq3", "bloque1y2", "bloque3",
           "bloque4", "cuestionarios", "sup4", "tema-01-03")
IMAGEN = {".jpg", ".jpeg", ".png", ".webp", ".tiff"}


def caracteres(texto):
    return len(re.findall(r"[a-záéíóúüñ]", texto, re.I))


def leer(ruta):
    return ruta.read_text(encoding="utf-8-sig", errors="replace").strip()


def evidencia(libro, etapa, imagen):
    carpetas = ("30-text", "ocr_orientado") if etapa == "20-pages" else (
        "texto_ia", "ocr_local", "ocr_tesseract", "ocr_tesseract_pliegos", "ocr_tesseract_rectificadas"
    )
    fuentes = []
    for d in carpetas:
        for sufijo in (".txt", ".md"):
            p = libro / d / (imagen.stem + sufijo)
            if p.is_file():
                fuentes.append((caracteres(leer(p)), p))
    return max(fuentes, default=(0, None), key=lambda x: x[0])


def ocr(imagen):
    with Image.open(imagen) as entrada:
        base = ImageOps.exif_transpose(entrada).convert("L")
    base.thumbnail((2300, 2300))
    mejor = ("", 0)
    for giro in (0, 180, 90, 270):
        img = base if giro == 0 else base.rotate(giro, expand=True)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        r = subprocess.run([str(TESSERACT), "stdin", "stdout", "--tessdata-dir", str(TESSDATA),
                            "-l", "spa", "--psm", "3"], input=buf.getvalue(), capture_output=True,
                           check=True, timeout=80, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        txt = r.stdout.decode("utf-8", errors="replace").strip()
        if caracteres(txt) > caracteres(mejor[0]):
            mejor = (txt, giro)
        if caracteres(txt) >= 140:
            break
    return mejor


def procesar(artefacto):
    libro, etapa, imagen = artefacto
    n, previa = evidencia(libro, etapa, imagen)
    fila = {"libro": libro.name, "etapa": etapa, "captura": str(imagen), "caracteres": n,
            "ocr": str(previa) if previa else None}
    if n >= 100:
        fila["estado"] = "lectura localizada"
        return fila
    destino = SALIDA / libro.name / etapa / (imagen.stem + ".json")
    stamp = imagen.stat()
    sello = [stamp.st_size, stamp.st_mtime_ns]
    try:
        repetida = json.loads(leer(destino)) if destino.is_file() else {}
        if repetida.get("sello") == sello:
            texto, giro = repetida["texto"], repetida["giro"]
        else:
            texto, giro = ocr(imagen)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(json.dumps({"captura": str(imagen), "sello": sello, "giro": giro,
                                           "texto": texto}, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError, subprocess.SubprocessError) as ex:
        fila.update(estado="error OCR", incidencia=str(ex)[:250])
    else:
        recuperados = caracteres(texto)
        if recuperados > n:
            fila.update(caracteres=recuperados, ocr=str(destino))
        fila["estado"] = "OCR de contraste" if fila["caracteres"] >= 100 else "requiere lectura visual"
    return fila


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hilos", type=int, default=5)
    args = parser.parse_args()
    if not (TESSDATA / "spa.traineddata").is_file():
        parser.error("Falta el modelo español de Tesseract.")
    trabajo = [(LIBROS / libro, etapa, p) for libro in ESTUDIO for etapa in ("capturas", "20-pages")
               for p in sorted((LIBROS / libro / etapa).glob("*")) if p.is_file() and p.suffix.lower() in IMAGEN]
    print(len(trabajo), "capturas y derivados para cotejo", flush=True)
    filas = []
    with ThreadPoolExecutor(max_workers=args.hilos) as pool:
        for i, fila in enumerate(pool.map(procesar, trabajo), 1):
            filas.append(fila)
            if i % 100 == 0:
                print(f"{i}/{len(trabajo)}", flush=True)
    contadores = {}
    for grupo in ESTUDIO:
        contadores[grupo] = dict(Counter(f["estado"] for f in filas if f["libro"] == grupo))
    INFORME.write_text(json.dumps({"por_libro": contadores, "capturas": filas, "criterio":
                                  "La suficiencia del texto orienta la lectura. No acredita numeración impresa ni ausencia física."},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print(contadores)


if __name__ == "__main__":
    main()
