"""Cruza los originales de estudio con copias íntegras que ya están en el proyecto."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from archivo_fuentes import (
    ARCHIVO, BIB, FUENTES_LOCALES, PROYECTO, REGISTRO, archivar, cargar,
    clave_ruta, guardar_copia, guardar_json, huella, ruta_por_huella,
)
from inventario_maestro import IMAGEN, SALIDA, archivos, leer

USUARIO = Path.home()
BRUTO = Path("E:/bruto")
DESCARGAS = USUARIO / "Downloads"
ESCRITORIOS = (USUARIO / "Desktop", USUARIO / "OneDrive" / "Escritorio")
RAICES = (BRUTO, DESCARGAS, *ESCRITORIOS)
SALIDA_CRUCE = PROYECTO / "informes" / "cruce-recursos-locales.json"
CACHE = {}


def huella_actual(ruta, fichas):
    clave = clave_ruta(ruta)
    st = ruta.stat()
    if clave in CACHE:
        vigente = CACHE[clave]
        if vigente[:2] == (st.st_size, st.st_mtime_ns):
            return vigente[-1]
    ficha = fichas.get(clave, {})
    if ficha.get("bytes") == st.st_size and ficha.get("mtime_ns") == st.st_mtime_ns and ficha.get("sha256"):
        digest = ficha["sha256"]
    else:
        digest = huella(ruta)
    CACHE[clave] = (st.st_size, st.st_mtime_ns, digest)
    return digest


def migrar_archivo(registro):
    anterior = PROYECTO.parent / "archivo-recursos-opofuente"
    migradas = 0
    pendientes = set()
    for entrada in registro.values():
        vieja = Path(entrada["copia"]).resolve()
        if not vieja.is_relative_to(anterior.resolve()) or not vieja.is_file():
            continue
        sha = entrada["sha256"]
        activa = guardar_copia(vieja, ruta_por_huella(FUENTES_LOCALES / "verificados", sha, vieja.suffix), sha)
        archivada = guardar_copia(vieja, ruta_por_huella(ARCHIVO, sha, vieja.suffix), sha)
        entrada.update(fuente=str(activa), copia=str(archivada))
        pendientes.add((vieja, sha))
        migradas += 1
    if migradas:
        guardar_json(REGISTRO, {"schema": 1, "rutas": registro}, indent=2)
        for vieja, sha in pendientes:
            if huella(vieja) == sha:
                vieja.unlink()
    return migradas


def candidatos(inventario):
    for fila in inventario:
        if fila.get("miembro") or not fila.get("disponible"):
            continue
        p = Path(fila["ruta"])
        if p.suffix.lower() in {".html", ".htm"} and p.name.lower().startswith("messages"):
            continue
        if len(p.suffix) < 3:
            continue
        if p.suffix.lower() in IMAGEN and p.is_relative_to(BRUTO):
            continue  # Las fotos de los chats se cotejan con su mensaje y exportación.
        if not any(p.is_relative_to(r) for r in RAICES):
            continue
        if p.is_file() and not p.is_symlink() and any(p.resolve().is_relative_to(r.resolve()) for r in RAICES):
            yield p, fila


def copias_por_tamano(tamanos):
    bases = [BIB / "fuentes", PROYECTO / "entrada", PROYECTO / "datos" / "bruto",
             PROYECTO / "datos" / "c_all", PROYECTO / "datos" / "fondo"]
    resultado = defaultdict(list)
    for base in bases:
        for ruta in archivos(base):
            if ruta.is_symlink() or not ruta.resolve().is_relative_to(PROYECTO.resolve()):
                continue
            tamano = ruta.stat().st_size
            if tamano in tamanos:
                resultado[tamano].append(ruta)
    return resultado


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--aplicar", action="store_true", help="retira los originales con copia comprobada")
    args = ap.parse_args()
    inventario = leer(SALIDA, {})["archivos"]
    registro = cargar()
    fichas = {clave_ruta(f["ruta"]): f for f in inventario if not f.get("miembro")}
    migradas = migrar_archivo(registro) if args.aplicar else 0
    externos = list(candidatos(inventario))
    tamanos = {p.stat().st_size for p, f in externos}
    grupos = copias_por_tamano(tamanos)
    por_huella = {t: {} for t in grupos}
    filas = []
    errores = []
    for p, ficha in externos:
        try:
            tamano = p.stat().st_size
            previo = registro.get(clave_ruta(p), {})
            fuente = Path(previo["fuente"]) if previo.get("fuente") else None
            if not (fuente and fuente.is_file()) and tamano not in grupos:
                continue
            sha = huella_actual(p, fichas)
            if not (fuente and fuente.is_file() and huella_actual(fuente, fichas) == sha):
                if tamano not in grupos:
                    continue
                if not por_huella[tamano]:
                    for c in grupos[tamano]:
                        por_huella[tamano].setdefault(huella_actual(c, fichas), c)
                fuente = por_huella[tamano].get(sha)
            if not fuente:
                continue
            fila = {"origen": str(p), "fuente": str(fuente), "sha256": sha, "bytes": tamano,
                    "clase": ficha["clase"], "origenes": ficha["origenes"]}
            if args.aplicar:
                entrada = archivar(p, sha, "Copia idéntica por SHA-256 dentro del proyecto.",
                                   mover=True, fuente=fuente, registro=registro)
                fila["copia"] = entrada["copia"]
            filas.append(fila)
            if len(filas) % 25 == 0:
                print(f"{len(filas)} originales cotejados", flush=True)
        except (OSError, ValueError) as exc:
            errores.append({"origen": str(p), "motivo": str(exc)})
    total = Counter(f["origenes"][0] for f in filas)
    guardar_json(SALIDA_CRUCE, {"aplicado": args.aplicar, "origenes_revisados": len(externos),
                              "migradas": migradas, "coincidencias": len(filas),
                              "por_origen": dict(total), "filas": filas, "errores": errores}, indent=2)
    print(f"{len(externos)} rutas comparadas. {len(filas)} coincidencias exactas: {dict(total)}.")
    print(f"{migradas} rutas trasladadas al nuevo registro. {len(errores)} errores.")


if __name__ == "__main__":
    main()
