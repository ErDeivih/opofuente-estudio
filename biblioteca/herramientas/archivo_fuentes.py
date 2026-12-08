"""Archivo local de originales por contenido y resolución de sus rutas históricas."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

BIB = Path(__file__).resolve().parents[1]
REGISTRO = BIB / "recursos" / "archivo-originales.json"
PROYECTO = BIB.parent
ARCHIVO = PROYECTO / "borrar"
FUENTES_LOCALES = PROYECTO / "datos" / "fondo" / "originales-locales"
ARBOLES = BIB / "recursos" / "archivo-carpetas.json"


def clave_ruta(ruta: Path | str) -> str:
    return os.path.normcase(os.path.abspath(ruta))


def huella(ruta: Path) -> str:
    with ruta.open("rb") as flujo:
        return hashlib.file_digest(flujo, "sha256").hexdigest()


def cargar():
    if not REGISTRO.exists():
        return {}
    return json.loads(REGISTRO.read_text(encoding="utf-8"))["rutas"]


@lru_cache(maxsize=1)
def cargar_carpetas(_modificado: int):
    return json.loads(ARBOLES.read_text(encoding="utf-8"))["carpetas"]


def resolver_carpeta(ruta: Path) -> Path:
    if ruta.exists() or not ARBOLES.is_file():
        return ruta
    carpetas = cargar_carpetas(ARBOLES.stat().st_mtime_ns)
    for fila in carpetas.values():
        anterior = Path(fila["origen"])
        if ruta.is_relative_to(anterior):
            return Path(fila["fuente"]) / ruta.relative_to(anterior)
    return ruta


def guardar_json(destino: Path, datos, indent=None):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destino.parent, delete=False, mode="w", encoding="utf-8") as tmp:
        temporal = Path(tmp.name)
        try:
            json.dump(datos, tmp, ensure_ascii=False, indent=indent)
            tmp.write("\n")
            tmp.close()
            os.replace(temporal, destino)
        finally:
            temporal.unlink(missing_ok=True)


def resolver_original(ruta: Path | str, registro=None) -> Path:
    ruta = Path(ruta)
    if ruta.is_file():
        return ruta
    entrada = (cargar() if registro is None else registro).get(clave_ruta(ruta))
    if entrada:
        for campo in ("fuente", "copia"):
            if entrada.get(campo) and Path(entrada[campo]).is_file():
                return Path(entrada[campo])
    carpeta = resolver_carpeta(ruta)
    return carpeta if carpeta.is_file() else ruta


def guardar_copia(origen: Path, destino: Path, sha: str) -> Path:
    """Instala la copia solo después de comprobar su contenido."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists():
        with NamedTemporaryFile(dir=destino.parent, delete=False) as tmp:
            temporal = Path(tmp.name)
        try:
            shutil.copy2(origen, temporal)
            if huella(temporal) != sha:
                raise OSError("La copia difiere del original.")
            os.replace(temporal, destino)
        finally:
            temporal.unlink(missing_ok=True)
    elif huella(destino) != sha:
        raise OSError("La copia archivada no coincide con su huella.")
    return destino


def ruta_por_huella(raiz: Path, sha: str, sufijo: str) -> Path:
    raiz = raiz.resolve()
    destino = raiz / sha[:2] / f"{sha}{sufijo.lower()}"
    if not destino.resolve().is_relative_to(raiz):
        raise ValueError("La ruta de la copia sale de su carpeta.")
    return destino


def archivar(origen: Path, sha: str, evidencia: str, *, mover=False, fuente=None, registro=None) -> dict:
    """Verifica la copia de retirada y la fuente de trabajo antes de despejar el origen."""
    origen = origen.resolve(strict=True)
    if origen.is_relative_to(PROYECTO.resolve()):
        raise ValueError("Usa un original externo al proyecto.")
    if not evidencia or huella(origen) != sha:
        raise ValueError("El original cambió o falta evidencia de incorporación.")
    registro = cargar() if registro is None else registro
    anterior = next((e for e in registro.values() if e["sha256"] == sha), {})
    previa = Path(anterior["copia"]) if anterior else None
    destino = previa if previa and previa.resolve().is_relative_to(ARCHIVO.resolve()) else ruta_por_huella(ARCHIVO, sha, origen.suffix)
    fuente = Path(fuente).resolve(strict=True) if fuente else None
    if fuente and (not fuente.is_relative_to(PROYECTO.resolve()) or fuente.is_relative_to(ARCHIVO.resolve())
                   or huella(fuente) != sha):
        raise ValueError("La fuente de trabajo debe ser una copia íntegra del proyecto fuera de borrar.")
    guardar_copia(origen, destino, sha)
    entrada = {"origen": str(origen), "copia": str(destino), "sha256": sha,
               "evidencia": evidencia, "fecha": datetime.now().astimezone().isoformat(timespec="seconds")}
    if fuente:
        entrada["fuente"] = str(fuente)
    clave = clave_ruta(origen)
    previa = registro.get(clave, {})
    historial = previa.get("versiones_anteriores", [])
    if previa and previa["sha256"] != sha:
        historial = [*historial, {k: v for k, v in previa.items() if k != "versiones_anteriores"}]
    if historial:
        entrada["versiones_anteriores"] = historial
    registro[clave] = entrada
    guardar_json(REGISTRO, {"schema": 1, "rutas": registro}, indent=2)
    if mover:
        if huella(origen) != sha:
            raise OSError("El original cambió después de copiarse. Se conserva en su carpeta.")
        origen.unlink()
    return entrada
