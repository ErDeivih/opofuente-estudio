"""OCR en castellano con detección de orientación y salidas reanudables por foto."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path

from rutas_fondo import ruta_escaneo
import re
import subprocess

from PIL import Image, ImageOps

from publicar_estudio import ROOT, atomic_json

BOOK = ruta_escaneo() / "data" / "books" / "cuestionarios"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libro", type=Path, default=BOOK)
    parser.add_argument("--tesseract", default="C:/Program Files/Tesseract-OCR/tesseract.exe")
    parser.add_argument("--tessdata", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--rectificadas", action="store_true", help="solo páginas rectificadas sin OCR previo")
    parser.add_argument("--pliegos", action="store_true", help="lee por separado las dos páginas de cada captura")
    parser.add_argument("--foto", action="append", help="procesa únicamente el nombre de foto indicado")
    args = parser.parse_args()
    tessdata = args.tessdata
    if not all((tessdata / f"{lang}.traineddata").is_file() for lang in ("spa", "osd")):
        parser.error("La carpeta tessdata debe contener spa.traineddata y osd.traineddata.")
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    if args.rectificadas and args.pliegos:
        parser.error("Las páginas rectificadas ya están separadas.")
    lane = "ocr_tesseract_pliegos" if args.pliegos else "ocr_tesseract"
    output = args.libro / ("ocr_tesseract_rectificadas" if args.rectificadas else lane)
    photos = sorted((args.libro / ("20-pages" if args.rectificadas else "capturas")).glob("*.jpg"))
    if args.rectificadas:
        prior = {p.stem for lane in ("30-text", "ocr_orientado")
                 for p in (args.libro / lane).glob("*.txt") if p.stat().st_size > 12}
        photos = [p for p in photos if p.stem not in prior]
    if args.foto:
        photos = [p for p in photos if p.name in args.foto]

    def recognize(image, lang, mode):
        buf = BytesIO()
        image.save(buf, "png", compress_level=1)
        proc = subprocess.run([args.tesseract, "stdin", "stdout", "--tessdata-dir", str(tessdata),
                               "-l", lang, "--psm", str(mode)], input=buf.getvalue(), capture_output=True,
                              timeout=70, env=env)
        return proc.stdout.decode("utf-8", errors="replace")

    def page(photo):
        target = output / f"{photo.stem}.txt"
        if target.exists() and target.stat().st_size >= 10:
            return True
        try:
            with Image.open(photo) as raw:
                img = ImageOps.exif_transpose(raw).convert("L")
            img.thumbnail((2250, 2250))
            orientation = img.copy()
            orientation.thumbnail((1050, 1050))
            osd = recognize(orientation, "osd", 0)
            angle = re.search(r"Rotate:\s*(\d+)", osd)
            matched = int(angle[1]) if angle else 0
            def read_turn(degrees):
                rotated = ImageOps.autocontrast(img.rotate(degrees, expand=True))
                w, h = rotated.size
                if args.pliegos and w / h > 1.12:
                    crops = [rotated.crop((x1, 0, x2, h)) for x1, x2 in ((0, w // 2), (w // 2, w))]
                    return "\f".join(recognize(crop, "spa", 6).strip() for crop in crops).strip()
                return recognize(rotated, "spa", 3).strip()

            text = read_turn(-matched)
            def signal(s):
                return len(re.findall(r"\b(?:que|por|del|los|las|para|con|una|datos)\b", s, re.I))

            if signal(text) < 5:
                other = read_turn(180 - matched)
                if signal(other) > signal(text):
                    text = other
            if len(text) <= 10 and not args.rectificadas:
                for degrees in (90, 270):
                    other = read_turn(degrees)
                    if signal(other) > signal(text):
                        text = other
            atomic_json(target, text.encode("utf-8"))
            return len(text) >= 10
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"{photo.name}: {error}", flush=True)
            return False

    print(f"Fotos: {len(photos)}", flush=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        success = 0
        for i, okay in enumerate(pool.map(page, photos), start=1):
            success += okay
            if i % 20 == 0 or i == len(photos):
                print(f"{i}/{len(photos)} fotos · {success} con texto", flush=True)
    return int(success != len(photos))


if __name__ == "__main__":
    raise SystemExit(main())
