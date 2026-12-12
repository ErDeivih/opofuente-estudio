"""Crea un ZIP con los únicos archivos que necesita el servidor de estudio."""

import argparse
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

from publicar_estudio import OUT, ROOT, load

ASSETS = [
    "estudio.html", "estudio.css", "estudio-tokens.css", "estudio-shell.css", "estudio-tema.css", "estudio-practica.css", "estudio-extras.css", "estudio.mjs", "estudio-progreso.mjs", "estudio-orientacion.mjs", "estudio-recorrido.mjs",
    "estudio-pdf.mjs", "estudio-sw.mjs", "estudio-descargas.mjs", "estudio-tema.mjs", "estudio-tema-vista.mjs",
    "estudio.webmanifest", "estudio-icon-192.png", "estudio-icon-512.png",
    "vendor/ts-fsrs.mjs", "vendor/ts-fsrs.LICENSE",
    "vendor/pdfjs/pdf.min.mjs", "vendor/pdfjs/pdf.worker.min.mjs", "vendor/pdfjs/LICENSE",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=ROOT / "publicacion" / "opofuente-estudio.zip")
    parser.add_argument("--con-pdf", action="store_true", help="Incluye la biblioteca para uso privado.")
    args = parser.parse_args()
    app = ROOT / "app"
    index = OUT / "indice.json"
    manifest = load(index)
    names = [name for name in (manifest["caseFile"], manifest["theoryFile"], manifest.get("openFile"),
             manifest.get("examenesFile"),
             *(b["file"] for b in manifest["blocks"]), *manifest.get("materialFiles", {}).values()) if name]
    names.extend(pack["file"] for pack in manifest.get("downloads", []))
    names.extend(item["file"] for item in manifest.get("repositoryCollection", {}).get("topics", {}).values())
    if any(not re.fullmatch(r"[a-z0-9-]+-[0-9a-f]{16}\.json", name) for name in names):
        raise ValueError("Hay nombres inválidos en el índice de datos.")
    figures = manifest.get("figureFiles", [])
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:png|webp|jpe?g|gif|svg)", name, re.I) for name in figures):
        raise ValueError("Hay nombres de figuras inválidos.")
    assets = [*(app / name for name in ASSETS), *(OUT / name for name in names),
              *(OUT / "figuras" / name for name in figures)]
    files = [(path, path.relative_to(app).as_posix()) for path in assets]
    if args.con_pdf:
        manifest["pdfBase"] = "./biblioteca/"
        for topic in manifest.get("pdfTopics", []):
            name = topic["pdf"]
            if not re.fullmatch(r"pdf/(?:tai-2026|cyl-soporte-2026)/[a-z0-9-]+\.pdf", name):
                raise ValueError(f"Ruta de PDF inválida: {name}")
            path = (ROOT / "biblioteca" / name).resolve()
            if not path.is_relative_to((ROOT / "biblioteca" / "pdf").resolve()):
                raise ValueError(f"PDF fuera de la biblioteca: {name}")
            files.append((path, "biblioteca/" + name))
            if reading := topic.get("reading"):
                name = reading["pdf"]
                if not re.fullmatch(r"pdf/lecturas/[a-z0-9-]+\.pdf", name):
                    raise ValueError(f"Ruta de lectura inválida: {name}")
                path = (ROOT / "biblioteca" / name).resolve()
                if not path.is_relative_to((ROOT / "biblioteca" / "pdf" / "lecturas").resolve()):
                    raise ValueError(f"Lectura fuera de la biblioteca: {name}")
                files.append((path, "biblioteca/" + name))
        for doc in (manifest.get("pdfCollection") or {}).get("documents", {}).values():
            name = doc["pdf"]
            if not re.fullmatch(r"pdf/colecciones/telegram-tai-2026/[A-Za-z0-9-]+\.pdf", name):
                raise ValueError(f"Ruta de PDF de colección inválida: {name}")
            path = (ROOT / "biblioteca" / name).resolve()
            collection = (ROOT / "biblioteca/pdf/colecciones/telegram-tai-2026").resolve()
            if not path.is_relative_to(collection):
                raise ValueError(f"PDF fuera de la colección: {name}")
            files.append((path, "biblioteca/" + name))
    else:
        manifest["pdfBase"] = None
        manifest.pop("pdfCollection", None)
        for pack in manifest.get("downloads", []):
            pack["pdfs"] = []
    if any(not path.is_file() for path, _ in files):
        raise ValueError("Faltan archivos para preparar la publicación.")
    dest = args.destination.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(".tmp")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED, compresslevel=7) as zip_file:
        zip_file.writestr("index.html", """<!doctype html><html lang="es"><meta charset="utf-8">
<link rel="icon" href="./estudio-icon-192.png">
<meta http-equiv="refresh" content="0; url=./estudio.html"><title>Opofuente</title>
<a href="./estudio.html">Abrir Opofuente</a></html>""")
        zip_file.writestr(index.relative_to(app).as_posix(), json.dumps(manifest, ensure_ascii=False))
        for path, name in files:
            zip_file.write(path, arcname=name)
    with ZipFile(temp) as zip_file:
        if zip_file.testzip() is not None:
            raise ValueError("El ZIP generado no ha pasado la comprobación.")
    temp.replace(dest)
    print(dest)


if __name__ == "__main__":
    main()
