"""Compara adjuntos seleccionados y ya locales con el inventario de Opofuente."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote

from archivo_fuentes import BIB, guardar_json, huella
from inventario_maestro import IMAGEN, archivos, tipo
from servidor_biblioteca import MAX_BYTES, inventario_actual

ADJUNTOS = IMAGEN | set(".pdf .doc .docx .odt .rtf .txt .md .epub .ppt .pptx .xls .xlsx .csv .apkg .colpkg .zip .rar .7z".split())
INFORME = BIB.parent / "informes" / "telegram-lote-local.json"


def enviar_a_bandeja(puerto: int, nombre: str, datos: bytes):
    with closing(HTTPConnection("127.0.0.1", puerto, timeout=180)) as conexion:
        conexion.request("POST", "/api/subir", body=datos, headers={"X-Nombre": quote(nombre)})
        respuesta = conexion.getresponse()
        if respuesta.status != 200:
            raise OSError(f"La bandeja respondió HTTP {respuesta.status}")
        return json.load(respuesta)


def catalogar(carpeta: Path, incorporar: bool, puerto: int = 8766):
    conocidos = inventario_actual().get("copias", {})
    vistos = {}
    filas = []
    for p in sorted(archivos(carpeta)):
        if p.suffix.casefold() not in ADJUNTOS or p.is_symlink() or not p.resolve().is_relative_to(carpeta):
            continue
        relativo = p.relative_to(carpeta)
        ficha = {"archivo": relativo.as_posix(), "carpeta": relativo.parent.as_posix(), "clase": tipo(p.name)}
        filas.append(ficha)
        try:
            ficha["sha256"] = sha = huella(p)
            if sha in vistos:
                ficha.update(estado="repetido en este lote", coincide_con=vistos[sha])
                continue
            vistos[sha] = ficha["archivo"]
            if previo := conocidos.get(sha):
                ficha.update(estado="figura en el inventario", coincide_con=previo["ruta"],
                             integracion=previo["integracion"], temas=previo["temas_sugeridos"], usos=previo["usos"])
            elif incorporar and p.stat().st_size <= MAX_BYTES:
                datos = p.read_bytes()
                if sha256(datos).hexdigest() != sha:
                    raise OSError("El archivo cambió durante la lectura")
                entrada = enviar_a_bandeja(puerto, p.name, datos)
                ficha.update(estado="ya en bandeja" if entrada.get("repetido") else "en bandeja",
                             id_bandeja=entrada["id"], temas=entrada.get("sugerencias", []))
            else:
                ficha["estado"] = "archivo grande" if p.stat().st_size > MAX_BYTES else "nuevo para revisar"
        except OSError as exc:
            ficha.update(estado="error de lectura", detalle=str(exc))
    return {"carpeta": str(carpeta), "por_estado": dict(Counter(f["estado"] for f in filas)), "archivos": filas}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("carpeta", type=Path, help="Carpeta local con adjuntos de estudio seleccionados")
    ap.add_argument("--incorporar", action="store_true", help="Añade solo archivos nuevos a la bandeja para revisar")
    ap.add_argument("--puerto", type=int, default=8766, help="Puerto del servidor local de la biblioteca")
    ap.add_argument("--informe", type=Path, default=INFORME)
    a = ap.parse_args()
    carpeta = a.carpeta.resolve()
    if not carpeta.is_dir():
        ap.error(f"Carpeta no disponible: {carpeta}")
    if not inventario_actual().get("resumen"):
        ap.error("Falta el inventario maestro. Ejecuta inventario_maestro.py primero.")
    informe = catalogar(carpeta, a.incorporar, a.puerto)
    guardar_json(a.informe, informe, indent=2)
    print(informe["por_estado"], a.informe)


if __name__ == "__main__":
    main()
