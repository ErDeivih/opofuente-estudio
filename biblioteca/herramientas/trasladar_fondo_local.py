"""Conserva los lotes originales completos y documenta el cotejo de cada miembro."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from archivo_fuentes import (
    ARCHIVO, ARBOLES, BIB, FUENTES_LOCALES, PROYECTO, archivar, cargar, clave_ruta, guardar_copia,
    guardar_json, huella, resolver_original,
)
from cruzar_recursos_locales import BRUTO, DESCARGAS

sys.path.insert(0, str(PROYECTO / "herramientas"))
from catalogar_fondo import identify

EVIDENCIAS = FUENTES_LOCALES / "cotejos"
ARBOL_BRUTO = FUENTES_LOCALES / "bruto"


def catalogo():
    datos = json.loads((BIB / "recursos" / "recursos.json").read_text(encoding="utf-8"))
    return {f["id"]: f for f in datos["recursos"]}


def descripcion(nombre, sha, tamano, recurso=None):
    tipo, rol = identify(nombre)
    fila = {"nombre": nombre, "sha256": sha, "bytes": tamano, "tipo": tipo, "rol": rol}
    if recurso:
        fila["catalogo"] = recurso["id"]
        fila["lectura"] = ("OCR pendiente" if recurso["necesita_ocr"] else
                           "texto extraído" if recurso["caracteres"] >= 300 else "lectura pendiente")
        fila["temas_sugeridos"] = recurso["temas"]
    elif tipo in {"imagen", "documento", "tabla", "presentacion", "mazo"}:
        fila["lectura"] = "lectura pendiente"
    else:
        fila["lectura"] = "adjunto auxiliar"
    return fila


def cotejar_zip(origen, catalogados, directorio=None):
    with ZipFile(origen) as z:
        for m in z.infolist():
            if m.is_dir():
                continue
            with z.open(m) as flujo:
                sha = hashlib.file_digest(flujo, "sha256").hexdigest()
            recurso = catalogados.get(f"{m.file_size:x}-{m.CRC:08x}")
            fila = descripcion(m.filename, sha, m.file_size, recurso)
            if directorio:
                copia = (directorio / m.filename).resolve()
                if not copia.is_relative_to(directorio.resolve()) or not copia.is_file() or huella(copia) != sha:
                    raise ValueError(f"Miembro sin copia idéntica en {directorio}: {m.filename}")
                fila["copia_cotejada"] = str(copia)
            yield fila


def trasladar_zip(origen, activa, catalogados, registro, directorio=None):
    nombre = origen.name
    digest = huella(origen)
    e = EVIDENCIAS / f"{nombre}-{digest[:12]}.json"
    if e.is_file():
        filas = json.loads(e.read_text(encoding="utf-8"))["miembros"]
    else:
        filas = list(cotejar_zip(origen, catalogados, directorio))
        if not filas:
            raise ValueError("Paquete vacío")
        guardar_json(e, {"origen": str(origen), "sha256": digest, "miembros": filas})
    guardar_copia(origen, activa, digest)
    archivar(origen, digest, f"{len(filas)} miembros cotejados con SHA-256. Fichas en {e.relative_to(PROYECTO)}.",
             mover=True, registro=registro, fuente=activa)
    return len(filas)


def ficheros_seguros(raiz):
    for d, carpetas, nombres in os.walk(raiz, followlinks=False):
        base = Path(d)
        for nombre in carpetas + nombres:
            p = base / nombre
            if p.is_symlink() or p.is_junction() or not p.resolve().is_relative_to(raiz):
                raise ValueError(f"El lote contiene un enlace o una ruta ajena: {p}")
        for nombre in nombres:
            yield base / nombre


def trasladar_carpeta(origen, activa, retirada, registro, catalogados, historico):
    origen = origen.resolve(strict=True)
    activa = activa.resolve()
    retirada = retirada.resolve()
    bases = (BRUTO.resolve(), DESCARGAS.resolve())
    if not any(origen != b and origen.is_relative_to(b) for b in bases):
        raise ValueError(f"Carpeta externa ajena al lote: {origen}")
    if not activa.is_relative_to(FUENTES_LOCALES.resolve()) or not retirada.is_relative_to(ARCHIVO.resolve()):
        raise ValueError("Destino de carpeta fuera del proyecto o del archivo.")
    if retirada.exists():
        raise FileExistsError(retirada)
    filas = []
    estado = {}

    def copiar(fichero, original):
        relativo = original.relative_to(origen)
        st = fichero.stat()
        sha = huella(fichero)
        destino = activa / relativo
        guardar_copia(fichero, destino, sha)
        recurso = catalogados.get(historico.get(clave_ruta(original)))
        fila = descripcion(relativo.as_posix(), sha, st.st_size, recurso)
        fila["retirado_antes"] = fichero != original
        filas.append(fila)
        if fichero == original:
            estado[original] = (st.st_size, st.st_mtime_ns)

    for p in sorted(ficheros_seguros(origen)):
        copiar(p, p)
    for fila in registro.values():
        p = Path(fila["origen"])
        if p.is_relative_to(origen) and not p.is_file():
            conservada = resolver_original(p, registro)
            if not conservada.is_file() or huella(conservada) != fila["sha256"]:
                raise OSError(f"Falta una copia válida de {p}.")
            copiar(conservada, p)

    e = EVIDENCIAS / f"carpeta-{origen.name}.json"
    informe = {"origen": str(origen), "fuente": str(activa), "copia": str(retirada),
               "archivos": len(filas), "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
               "evidencia": str(e), "tipos": dict(Counter(f["tipo"] for f in filas))}
    guardar_json(e, {**informe, "miembros": filas})
    actual = {}
    for p in ficheros_seguros(origen):
        st = p.stat()
        actual[p] = (st.st_size, st.st_mtime_ns)
    if actual != estado:
        raise OSError(f"La carpeta original cambió mientras se copiaba: {origen}")
    arboles = json.loads(ARBOLES.read_text(encoding="utf-8"))["carpetas"] if ARBOLES.is_file() else {}
    arboles[clave_ruta(origen)] = informe
    guardar_json(ARBOLES, {"schema": 1, "carpetas": arboles}, indent=2)
    retirada.parent.mkdir(parents=True, exist_ok=True)
    os.rename(origen, retirada)
    return len(filas)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bruto", action="store_true", help="depósitos de Drive y las cuatro exportaciones de estudio")
    ap.add_argument("--descargas", action="store_true", help="paquetes completos de Alfon y Repaso")
    args = ap.parse_args()
    recursos = catalogo()
    registro = cargar()
    maestro = json.loads((BIB / "recursos" / "inventario-maestro.json").read_text(encoding="utf-8"))
    historico = {clave_ruta(f["ruta"]): f.get("identidad_crc32") for f in maestro["archivos"] if not f.get("miembro")}
    errores = []
    lotes = []

    def comprobar(p, operacion):
        if not p.exists():
            return
        try:
            n = operacion()
            lotes.append({"origen": str(p), "miembros": n})
            print(f"{p.name}: {n} miembros cotejados y lote retirado", flush=True)
        except (OSError, BadZipFile, ValueError, RuntimeError) as exc:
            errores.append({"origen": str(p), "motivo": str(exc)})
            print(f"{p.name}: {exc}", flush=True)

    if args.descargas:
        paquetes = (("temario_alfon1408.zip", BIB / "fuentes" / "alfon"),
                    ("TAI-repaso-portable.zip", DESCARGAS))
        for nombre, contra in paquetes:
            p = DESCARGAS / nombre
            comprobar(p, lambda: trasladar_zip(p, FUENTES_LOCALES / "descargas" / nombre, recursos, registro, contra))
        p = DESCARGAS / "TAI-repaso-portable"
        if p.is_dir() and not p.is_junction() and not p.is_symlink():
            for nombre in ("index.html", "LEEME.txt"):
                origen = p / nombre

                def trasladar_portable():
                    sha = huella(origen)
                    destino = FUENTES_LOCALES / "descargas" / p.name / nombre
                    guardar_copia(origen, destino, sha)
                    archivar(origen, sha, "Componente cotejado del banco TAI Repaso de 1.125 preguntas.",
                             mover=True, fuente=destino, registro=registro)
                    return 1

                comprobar(origen, trasladar_portable)
            if not any(p.iterdir()):
                p.rmdir()
    if args.bruto:
        archivos = sorted(BRUTO.glob("drive-download-20261123*.zip"))
        for p in archivos:
            if p.is_symlink() or p.resolve().parent != BRUTO.resolve():
                continue
            comprobar(p, lambda: trasladar_zip(p, ARBOL_BRUTO / p.name, recursos, registro))
        for nombre in ("ChatExport_2026-11-23", "ChatExport_2026-11-23 (1)", "telegram"):
            p = BRUTO / nombre
            if p.is_junction() or p.is_symlink():
                continue
            comprobar(p, lambda: trasladar_carpeta(p, ARBOL_BRUTO / nombre,
                                                   ARCHIVO / "bruto" / nombre, registro, recursos, historico))
    nombre_informe = "bruto" if args.bruto else "descargas"
    guardar_json(PROYECTO / "informes" / f"traslado-lotes-{nombre_informe}.json",
                 {"lotes": lotes, "errores": errores}, indent=2)
    if errores:
        sys.exit(1)


if __name__ == "__main__":
    main()
