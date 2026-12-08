"""Extrae por páginas y guarda evidencia reanudable a partir de la cola de originales."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import zipfile
import zlib
from xml.etree import ElementTree

import cv2
import numpy as np
import pymupdf
from PIL import Image, ImageOps

from catalogar_fondo import FONDO, make_key, resolver_original
from publicar_estudio import ROOT, atomic_json, encode, load, normalize

SUPPORTED = {".pdf", ".docx", ".txt", ".md", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
OUTPUT = FONDO / "extracciones"


def read_original(entry):
    src = entry["read_from"]
    path = resolver_original(src["path"])
    if "member_offset" in src:
        with zipfile.ZipFile(path) as archive:
            info = next((i for i in archive.infolist() if i.header_offset == src["member_offset"]), None)
            if not info or info.filename != src["name"] or info.file_size != src["size"]:
                raise ValueError("El miembro del ZIP ha cambiado. Actualiza el catálogo.")
            data = archive.read(info)
    else:
        data = path.read_bytes()
    if make_key(len(data), zlib.crc32(data)) != entry["id"]:
        raise ValueError("El original ha cambiado. Actualiza el catálogo.")
    return data


def word_text(data):
    with zipfile.ZipFile(BytesIO(data)) as document:
        xml = ElementTree.fromstring(document.read("word/document.xml"))
        paragraphs = []
        for item in xml.iter(f"{WORD}p"):
            parts = [node.text or "" for node in item.iter(f"{WORD}t")]
            if parts:
                paragraphs.append("".join(parts))
        media = sum(name.startswith("word/media/") for name in document.namelist())
    return "\n\n".join(paragraphs), media


def image_ocr(gray, args, *, rotate=False):
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    def run(img, language, mode):
        okay, encoded = cv2.imencode(".png", img)
        if not okay:
            return ""
        proc = subprocess.run([args.tesseract, "stdin", "stdout", "--tessdata-dir", str(args.ocr),
                               "-l", language, "--psm", str(mode)], input=encoded.tobytes(),
                              capture_output=True, env=env, timeout=65)
        return proc.stdout.decode("utf8", "replace").strip()
    if rotate and (args.ocr / "osd.traineddata").is_file():
        info = run(gray, "osd", 0)
        match = re.search(r"Rotate:\s*(90|180|270)", info)
        if match:
            cv_angle = {"90": cv2.ROTATE_90_CLOCKWISE, "180": cv2.ROTATE_180, "270": cv2.ROTATE_90_COUNTERCLOCKWISE}
            gray = cv2.rotate(gray, cv_angle[match[1]])
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 51, 12)
    return run(binary, "spa", 3)


def extract(data, suffix, args):
    if suffix == ".pdf":
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for page in doc:
                prose = page.get_text(sort=True).strip()
                method = "texto PDF"
                if len(re.sub(r"\W+", "", prose)) < 60 and page.get_images():
                    method = "OCR pendiente"
                    if args.ocr:
                        pix = page.get_pixmap(dpi=180, colorspace=pymupdf.csGRAY)
                        gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
                        ocr = image_ocr(gray, args, rotate=True)
                        if len(ocr) > len(prose):
                            prose = ocr
                        method = "OCR" if ocr else "OCR sin texto"
                yield {"page": page.number + 1, "text": prose, "method": method}
    elif suffix == ".docx":
        prose, media = word_text(data)
        yield {"page": None, "text": prose, "method": "texto DOCX", "embedded_media": media}
    elif suffix in IMAGES:
        with Image.open(BytesIO(data)) as raw:
            img = ImageOps.exif_transpose(raw).convert("L")
            img.thumbnail((2400, 2400))
            prose = image_ocr(np.asarray(img), args, rotate=True)
            yield {"page": 1, "text": prose, "method": "OCR" if prose else "OCR sin texto"}
    else:
        try:
            prose = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            prose = data.decode("cp1252", errors="replace")
        yield {"page": None, "text": prose, "method": "texto"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=20)
    parser.add_argument("--max-mib", type=int, default=128)
    parser.add_argument("--filtro", action="append", default=[])
    parser.add_argument("--ids", type=Path, help="archivo JSON con los identificadores que se extraerán")
    parser.add_argument("--tipo", choices=("documento", "imagen"), default="documento")
    parser.add_argument("--ocr", type=Path, help="carpeta tessdata con spa.traineddata y osd.traineddata")
    parser.add_argument("--tesseract", default="C:/Program Files/Tesseract-OCR/tesseract.exe")
    args = parser.parse_args()
    if args.ocr and not (args.ocr / "spa.traineddata").is_file():
        parser.error("Falta spa.traineddata.")
    if args.tipo == "imagen" and not args.ocr:
        parser.error("Indica --ocr para procesar imágenes.")
    queue = load(FONDO / "cola.json")
    ids = set(load(args.ids)) if args.ids else None
    selected = []
    filters = [normalize(word) for word in args.filtro]
    for row in queue:
        if ids is not None and row["id"] not in ids:
            continue
        source = row["read_from"]
        ext = Path(source["name"]).suffix.lower()
        if row["state"] == "texto localizado" or row["type"] != args.tipo or ext not in SUPPORTED:
            continue
        if source["size"] > args.max_mib * 1024**2 or (filters and not any(word in normalize(source["name"]) for word in filters)):
            continue
        dst = OUTPUT / f"{row['id']}.json"
        if dst.is_file():
            prior = load(dst)
            methods = {p["method"] for p in prior.get("pages", [])}
            if not ("OCR pendiente" in methods and args.ocr):
                continue
        selected.append((row, ext, dst))
    report = []
    for index, (row, ext, dst) in enumerate(selected[:args.limite], 1):
        source = row["read_from"]
        try:
            data = read_original(row)
            pages = list(extract(data, ext, args))
            state = "OCR pendiente" if any(p["method"] == "OCR pendiente" for p in pages) else (
                "extraído" if any(p["text"].strip() for p in pages) else "sin texto")
            atomic_json(dst, encode({"id": row["id"], "source": source, "sha256": sha256(data).hexdigest(),
                                     "role_hint": row["role_hint"], "status": state, "pages": pages}))
            report.append({"id": row["id"], "status": state, "pages": len(pages),
                           "methods": dict(Counter(p["method"] for p in pages))})
        except (OSError, ValueError, RuntimeError, pymupdf.mupdf.FzErrorBase, zipfile.BadZipFile,
                ElementTree.ParseError, subprocess.TimeoutExpired) as exc:
            report.append({"id": row["id"], "status": "error", "error": str(exc)})
        if index % 50 == 0:
            print(f"{index}/{min(args.limite, len(selected))} recursos procesados", flush=True)
    audit = ROOT / "informes" / f"fondo-extraccion-{os.getpid()}.json"
    atomic_json(audit, encode(report))
    print(f"{len(report)} procesados de {len(selected)} seleccionados · {audit.name}")
    print(dict(Counter(r["status"] for r in report)))


if __name__ == "__main__":
    main()
