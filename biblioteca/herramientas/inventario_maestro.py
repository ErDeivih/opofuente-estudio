"""Reconcilia el fondo existente, los originales de estudio y las fuentes web."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
import zlib
from hashlib import sha256
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from archivo_fuentes import ARBOLES, BIB, cargar, clave_ruta, guardar_json, resolver_original

ROOT = BIB.parent
sys.path.insert(0, str(ROOT / "herramientas"))
from rutas_fondo import ruta_escaneo
SALIDA = BIB / "recursos" / "inventario-maestro.json"
INFORME = ROOT / "informes" / "inventario-recursos.txt"
CARPETA_FONDO = ROOT / "datos" / "fondo"
EXTS = set(".pdf .docx .doc .pptx .ppt .odt .rtf .epub .txt .md .tex .html .htm .xlsx .xls "
           ".csv .tsv .json .apkg .colpkg .zip .rar .7z .jpg .jpeg .png .webp .heic .tif .tiff .mp4".split())
IMAGEN = set(".jpg .jpeg .png .webp .heic .tif .tiff".split())
TEMATICOS = re.compile(r"\b(?:tai|adams|alfon\w*|anki|jcyl|cyl|ccn|inap|test\w*|boe|bocyl)\b|"
                       r"convocatoria|oposicion|simulacro|temario|bloque\s*[ivx\d]+|soporte\+?\s*(?:\+| )?inform", re.I)
PERSONALES = re.compile(r"\b(?:dni|pasaporte|recibo|curr[ií]culum|nomina|vida laboral|justificante)\b|"
                        r"declaraciones[_ +]responsables[_ +]solicitud|finanzas cuantitativas|ingenier[ií]a cuantitativa", re.I)
TEMA = re.compile(r"\bb(?:loque[ _-]*)?([1-4])[ _-]+t(?:ema[ _-]*)?0?(\d{1,2})\b", re.I)
LIMITE_HUELLA = 128 * 1024 * 1024


def leer(ruta, defecto):
    return json.loads(ruta.read_text(encoding="utf-8-sig")) if ruta.is_file() else defecto


def clave(ruta, miembro=None):
    return clave_ruta(ruta) + ("::" + miembro.replace("\\", "/") if miembro else "")


def tipo(nombre):
    n = nombre.lower()
    ext = Path(nombre).suffix.lower()
    if ext in IMAGEN:
        return "imagen"
    if ext == ".mp4":
        return "vídeo"
    if ext in {".zip", ".rar", ".7z"}:
        return "archivo"
    if ext in {".apkg", ".colpkg"} or re.search(r"anki|mazos?", n):
        return "tarjetas"
    if re.search(r"plantilla|respuestas?|soluci[oó]n", n):
        return "solucionario"
    if re.search(r"supuesto|caso pr[aá]ctico", n):
        return "supuesto"
    if re.search(r"test|examen|cuestionario|simulacro", n):
        return "test"
    if re.search(r"boe|bocyl|estatuto|reglamento|\bley\b", n):
        return "norma"
    if re.search(r"esquema|resumen|mapa", n):
        return "resumen"
    if re.search(r"tema|bloque|apuntes", n):
        return "temario"
    return "por clasificar"


def archivos(directorio):
    for raiz, carpetas, ficheros in os.walk(directorio, followlinks=False):
        base = Path(raiz)
        carpetas[:] = [d for d in carpetas if not d.startswith(".") and not (base / d).is_symlink()
                       and not (base / d).is_junction()]
        for nombre in ficheros:
            p = base / nombre
            if p.suffix.lower() in EXTS and not PERSONALES.search(nombre):
                yield p


def ubicaciones():
    usuario = Path.home()
    descargas = usuario / "Downloads"
    base_libros = ruta_escaneo() / "data" / "books"
    yield "bruto", Path("E:/bruto"), True
    yield "telegram-descargas", descargas / "Telegram Desktop", True
    yield "anki-12-11", descargas / "12-11", True
    yield "convocatoria-descargas", descargas / "convocatoria noviembre", True
    yield "repaso-tai", descargas / "TAI-repaso-portable", True
    yield "descargas-estudio", descargas, False
    yield "escritorio-estudio", usuario / "OneDrive" / "Escritorio", False
    yield "escritorio-estudio", usuario / "Desktop", False
    for carpeta in ("fuentes", "bandeja/entrada"):
        yield "biblioteca", BIB / carpeta, True
    yield "entrada-estudio", ROOT / "entrada", True
    yield "baquedano-local", CARPETA_FONDO / "baquedano", True
    yield "fuente oficial local", CARPETA_FONDO / "fuentes-oficiales", True
    if base_libros.is_dir():
        for libro in sorted(base_libros.iterdir()):
            if libro.name.startswith("_") or not libro.is_dir():
                continue
            originales = libro / "raw"
            derivadas = libro / "20-pages"
            if originales.is_dir() and any(originales.glob("*.mp4")):
                yield "escaneo:" + libro.name, originales, True
                if derivadas.is_dir():
                    yield "escaneo:" + libro.name + ":derivadas", derivadas, True
                continue
            for nombre in ("capturas", "raw", "20-pages"):
                p = libro / nombre
                if p.is_dir():
                    yield "escaneo:" + libro.name, p, True
                    break


def escanear(recorrer_zip=True):
    anterior = leer(SALIDA, {}).get("archivos", [])
    cache = {clave(f["ruta"], f.get("miembro")): f for f in anterior if f.get("sha256")}
    ruta_catalogo = CARPETA_FONDO / "catalogo.json"
    catalogo = leer(ruta_catalogo, [])
    fecha_catalogo = ruta_catalogo.stat().st_mtime_ns if ruta_catalogo.is_file() else 0
    candidatos = leer(BIB / "recursos" / "recursos.json", {}).get("recursos", [])
    ocr = {f["id"]: f for f in leer(ROOT / "informes" / "fondo-ocr-cobertura.json", {}).get("filas", [])}
    indices = {f["id"]: f for f in candidatos}
    pasada = leer(ROOT / "informes" / "auditoria-capturas-libros.json", {})
    capturas_cotejadas = {clave_ruta(f["captura"]): f for f in pasada.get("capturas", [])}
    incorporados = leer(BIB / "recursos" / "incorporados-locales.json", {}).get("fuentes", {})
    arboles = leer(ARBOLES, {}).get("carpetas", {})
    imagenes_telegram = {}
    for ident in leer(ROOT / "informes" / "ocr-telegram-prioritario.json", {}):
        ruta = CARPETA_FONDO / "extracciones" / f"{ident}.json"
        extraido = leer(ruta, {})
        if extraido:
            imagenes_telegram[ident] = (str(ruta), extraido.get("status"))
    rutas_archivadas = cargar()
    filas, problemas, origenes = {}, [], []
    zips_catalogados, zips_visitados = set(), set()
    miembros_legados = defaultdict(set)

    def registrar(ruta, origen, miembro=None, identidad=None, tam=None):
        k = clave(ruta, miembro)
        nombre = Path(miembro).name if miembro else Path(ruta).name
        f = filas.setdefault(k, {"ruta": str(ruta), "nombre": nombre, "origenes": [], "clase": tipo(nombre),
                                 "lectura": "no documentada", "temas_sugeridos": [], "usos": []})
        if origen not in f["origenes"]:
            f["origenes"].append(origen)
        if miembro:
            f["miembro"] = miembro
        if identidad:
            f.setdefault("identidad_crc32", identidad)
        if tam is not None:
            f.setdefault("bytes", tam)
        return f

    for e in catalogo:
        orig = e.get("path")
        if not orig:
            continue
        miembro = e.get("name") if "member_offset" in e else None
        registrar(orig, e.get("origin", "fondo"), miembro, e.get("identity"), e.get("size"))
        if miembro:
            zips_catalogados.add(clave_ruta(orig))
            miembros_legados[clave_ruta(orig)].add(clave(orig, miembro))

    for grupo, carpeta, todo in ubicaciones():
        origenes.append({"grupo": grupo, "ruta": str(carpeta), "disponible": carpeta.is_dir()})
        if not carpeta.is_dir():
            continue
        if todo:
            paths = archivos(carpeta)
        else:
            paths = (p for d in carpeta.iterdir() if TEMATICOS.search(d.name) and not PERSONALES.search(d.name)
                     and d.name not in {"Telegram Desktop", "12-11", "convocatoria noviembre", "TAI-repaso-portable"}
                     for p in (archivos(d) if d.is_dir() and not d.is_junction() and not d.is_symlink()
                               else [d] if d.is_file() and d.suffix.lower() in EXTS else []))
        for p in paths:
            f = registrar(p, grupo)
            if recorrer_zip and p.suffix.lower() == ".zip" and (zk := clave_ruta(p)) not in zips_visitados:
                zips_visitados.add(zk)
                try:
                    if zk in zips_catalogados and p.stat().st_mtime_ns <= fecha_catalogo:
                        continue
                    with zipfile.ZipFile(p) as z:
                        actuales = set()
                        for m in z.infolist():
                            k = clave(p, m.filename)
                            if m.is_dir() or (k not in miembros_legados[zk] and (
                                    Path(m.filename).suffix.lower() not in EXTS or PERSONALES.search(m.filename))):
                                continue
                            miembro = registrar(p, grupo, m.filename)
                            miembro.update(identidad_crc32=f"{m.file_size:x}-{m.CRC:08x}", bytes=m.file_size)
                            actuales.add(k)
                        for retirado in miembros_legados[zk] - actuales:
                            filas.pop(retirado, None)
                except (OSError, zipfile.BadZipFile) as exc:
                    f["observacion"] = f"Inventario ZIP pendiente: {exc}"

    for c in candidatos:
        if c.get("ruta"):
            registrar(c["ruta"], c["origen"], miembro=c.get("miembro"), identidad=c["id"])

    programas = ROOT / "biblioteca" / "programas"
    for fn in ("fuentes-por-tema.json", "fuentes-extra.json"):
        for programa, temas in leer(programas / fn, {}).items():
            if programa not in {"tai-2026", "cyl-soporte-2026"}:
                continue
            for tema, roles in temas.items():
                if not isinstance(roles, dict):
                    continue
                for rol, rutas in roles.items():
                    if rol not in {"resumen", "desarrollo", "test", "mapa", "anexo", "extra"} or not isinstance(rutas, list):
                        continue
                    for rel in rutas:
                        p = BIB / "fuentes" / rel
                        f = registrar(p, "fuente del temario")
                        f["usos"].append({"destino": f"{programa}/{tema}", "rol": rol,
                                          "evidencia": f"biblioteca/programas/{fn}"})

    usados = [
        (Path.home() / "Downloads" / "12-11" / "Todos los mazos.txt", "anki-mazos.json", "tarjetas"),
        (Path.home() / "Downloads" / "TAI-repaso-portable" / "index.html", "repaso-tai.json", "test"),
    ]
    for ruta, banco, rol in usados:
        if (BIB / "preguntas" / banco).is_file() and resolver_original(ruta, rutas_archivadas).is_file():
            f = registrar(ruta, "banco importado")
            f["clase"] = rol
            f["usos"].append({"destino": f"biblioteca/preguntas/{banco}", "rol": rol,
                              "evidencia": "importar_preguntas.py", "alcance": "preguntas extraídas por el importador"})

    for caso in leer(BIB / "preguntas" / "supuestos-rest28.json", []):
        f = registrar(caso["origen"], "banco importado")
        for tema in sorted({p["t"] for p in caso["preguntas"]}):
            f["usos"].append({"destino": f"tai-2026/{tema}", "rol": "supuesto",
                              "evidencia": "biblioteca/preguntas/supuestos-rest28.json", "sha256": caso["sha256"]})

    web = leer(BIB / "recursos" / "fuentes-web.json", [])
    for fuente in web:
        evidencia = [p for p in fuente.get("evidencia", []) if (ROOT / p).is_file()]
        if fuente.get("ruta") and evidencia and fuente.get("sha256"):
            f = registrar(fuente["ruta"], "fuente web incorporada")
            for destino in fuente.get("temas") or evidencia[:1]:
                f["usos"].append({"destino": destino, "rol": "fuente de origen", "evidencia": evidencia[0],
                                  "sha256": fuente["sha256"]})
    for e in leer(CARPETA_FONDO / "baquedano.json", []):
        ruta = next((p for p in (e.get("existing"), e.get("destination")) if p and Path(p).is_file()), None)
        web.append({"url": e["url"], "fuente": "Baquedano", "nombre": e.get("title"),
                    "version": e.get("listed"), "estado": "copia local" if ruta else "sin copia",
                    **({"ruta": ruta} if ruta else {})})
        if ruta:
            registrar(ruta, "Baquedano")
    for e in leer(BIB / "bandeja" / "registro.json", {}).get("entradas", []):
        for url in e.get("urls", []):
            web.append({"url": url, "fuente": "Bandeja", "nombre": e.get("nombre"),
                        "version": e.get("sha256"), "estado": e.get("estado"), "ruta": str(BIB / e["ruta"])})
    for entrada in rutas_archivadas.values():
        f = registrar(entrada["origen"], "archivo de originales")
        f["archivo"] = entrada
        ruta = Path(entrada["origen"])
        for fuente in origenes:
            if ruta.is_relative_to(fuente["ruta"]):
                registrar(ruta, fuente["grupo"])

    for sha, ficha in incorporados.items():
        for ruta in [ficha["ruta"], *ficha["originales"]]:
            f = registrar(ruta, "consulta cotejada")
            f["ficha_local"] = sha
            for tema in ficha["temas"]:
                f["usos"].append({"destino": tema["tema"], "rol": ficha["clase"],
                                  "evidencia": "biblioteca/recursos/incorporados-locales.json", "sha256": sha})

    auditoria_anki = leer(ROOT / "informes" / "cotejo-anki-todos-los-mazos.json", {})
    coleccion = auditoria_anki.get("coleccion")
    if coleccion and coleccion["notas_totales"] == coleccion["equivalentes_al_txt"]:
        f = registrar(coleccion["origen"], "colección cotejada")
        f["usos"].append({"destino": "informes/cotejo-anki-todos-los-mazos.json", "rol": "tarjetas",
                          "evidencia": "Comparación completa con el TXT", "sha256": coleccion["sha256"]})

    hashes, crc = defaultdict(list), defaultdict(list)
    for n, (k, f) in enumerate(filas.items(), start=1):
        if n % 4000 == 0:
            print(f"Identidades comprobadas: {n}/{len(filas)}", file=sys.stderr, flush=True)
        ruta = resolver_original(f["ruta"], rutas_archivadas)
        f["disponible"] = ruta.is_file()
        if f["disponible"] and not f.get("miembro"):
            try:
                st = ruta.stat()
                f["bytes"], f["mtime_ns"] = st.st_size, st.st_mtime_ns
                p = cache.get(k, {})
                if p.get("bytes") == st.st_size and p.get("mtime_ns") == st.st_mtime_ns:
                    f["sha256"] = p["sha256"]
                    if p.get("identidad_crc32"):
                        f.setdefault("identidad_crc32", p["identidad_crc32"])
                elif st.st_size <= LIMITE_HUELLA:
                    with ruta.open("rb") as x:
                        digest = sha256()
                        check = 0
                        for bloque in iter(lambda: x.read(1024 * 1024), b""):
                            digest.update(bloque)
                            check = zlib.crc32(bloque, check)
                    actual = ruta.stat()
                    if actual.st_mtime_ns != st.st_mtime_ns or actual.st_size != st.st_size:
                        raise OSError("El archivo cambió mientras se verificaba la identidad.")
                    f["sha256"] = digest.hexdigest()
                    f["identidad_crc32"] = f"{st.st_size:x}-{check:08x}"
                else:
                    f["huella_pendiente"] = "archivo grande; comprobar SHA-256 antes de archivar"
            except OSError as exc:
                problemas.append({"ruta": str(ruta), "motivo": str(exc)})
        ident = f.get("identidad_crc32")
        if ident in indices:
            ficha = indices[ident]
            f["clase"] = ficha.get("clase") or f["clase"]
            f["temas_sugeridos"] = ficha.get("temas", [])
            if ficha.get("necesita_ocr"):
                f["lectura"] = "OCR pendiente"
            elif ficha.get("caracteres", 0) >= 300:
                parcial = (ficha.get("paginas") or 0) > 80 or ficha["caracteres"] >= 120000
                f["lectura"] = "texto parcial" if parcial else "texto extraído"
                f["extraccion"] = {k: ficha[k] for k in ("metodo", "paginas", "caracteres") if k in ficha}
            elif ficha.get("caracteres", 0) > 0:
                f["lectura"] = "texto breve"
        if ident in ocr:
            f["ocr"] = ocr[ident]
            f["lectura"] = "OCR completo" if ocr[ident]["estado"] == "completa" else "OCR parcial"
        if ident in imagenes_telegram:
            f["texto"], estado = imagenes_telegram[ident]
            f["lectura"] = "OCR local sin cotejo visual" if estado == "extraído" else "OCR sin texto"
        if local := incorporados.get(f.get("ficha_local")):
            f["clase"] = local["clase"]
            f["temas_sugeridos"] = local["temas"]
            f["lectura"] = "OCR pendiente" if local["necesita_ocr"] else local["metodo"]
            f["lectura_local"] = local["lectura"]
        if ruta.parent.name == "capturas" and ruta.suffix.lower() in IMAGEN:
            for carpeta, ext, metodo in (
                ("texto_ia", ".md", "transcripción localizada"),
                ("ocr_tesseract_pliegos", ".txt", "OCR localizado"),
                ("ocr_tesseract", ".txt", "OCR localizado"),
                ("ocr_local", ".txt", "OCR localizado"),
            ):
                transcripcion = ruta.parent.parent / carpeta / (ruta.stem + ext)
                if transcripcion.is_file() and transcripcion.stat().st_size:
                    f["lectura"] = metodo
                    f["texto"] = str(transcripcion)
                    break
        if foto := capturas_cotejadas.get(clave_ruta(ruta)):
            if foto["estado"] == "OCR de contraste" or foto["estado"] == "lectura localizada" and not f.get("texto"):
                f["lectura"], f["texto"] = foto["estado"], foto["ocr"]
        if not f["temas_sugeridos"] and not f["usos"]:
            m = TEMA.search(f["miembro"] if f.get("miembro") else f["nombre"])
            if m:
                f["temas_sugeridos"] = [{"tema": f"tai-2026/b{m[1]}-t{int(m[2]):02d}", "criterio": "nombre; revisar edición"}]
        f["usos"] = [u for u in f["usos"] if not u.get("sha256") or u["sha256"] == f.get("sha256")]
        if any(u["rol"] == "tarjetas" and u["destino"].startswith("informes/") for u in f["usos"]):
            f["lectura"] = "tarjetas cotejadas"
        f["integracion"] = "uso registrado" if f["usos"] else "pendiente de decisión"
        if f.get("archivo"):
            if not Path(f["ruta"]).exists():
                f["integracion"] = "original archivado"
            elif f.get("sha256") == f["archivo"]["sha256"]:
                f["integracion"] = "copia verificada"
            else:
                f["integracion"] = "original actualizado; versión previa archivada"
        elif f["disponible"] and not Path(f["ruta"]).exists() and any(
                Path(f["ruta"]).is_relative_to(Path(o["origen"])) for o in arboles.values()):
            f["integracion"] = "origen retirado con copia cotejada"
        if f.get("sha256"):
            hashes[f["sha256"]].append(k)
        if ident:
            crc[ident].append(k)

    agrupados = [v for v in hashes.values() if len(v) > 1]
    posibles = [v for v in crc.values() if len(v) > 1 and any("sha256" not in filas[k] for k in v)]
    estado = {"archivos": len(filas), "locales": sum("miembro" not in f for f in filas.values()),
              "miembros_zip": sum("miembro" in f for f in filas.values()), "web": len(web),
              "por_lectura": dict(Counter(f["lectura"] for f in filas.values())),
              "por_integracion": dict(Counter(f["integracion"] for f in filas.values())),
              "por_origen": dict(Counter(origen for f in filas.values() for origen in f["origenes"])),
              "con_tema_sugerido": sum(bool(f["temas_sugeridos"]) for f in filas.values()),
              "grupos_sha256": len(agrupados), "coincidencias_adicionales_sha256": sum(len(g) - 1 for g in agrupados),
              "grupos_crc_pendientes": len(posibles), "errores_lectura": len(problemas)}
    datos = {"schema": 1, "fecha": datetime.now().astimezone().isoformat(timespec="seconds"), "resumen": estado,
             "origenes": origenes, "fuentes_web": web, "errores": problemas,
             "duplicados_confirmados": agrupados, "candidatos_por_crc32": posibles, "archivos": list(filas.values())}
    guardar_json(SALIDA, datos)
    generar_informe(datos)
    return estado


def generar_informe(datos):
    r = datos["resumen"]
    lineas = ["Inventario de recursos de Opofuente", "Fecha " + datos["fecha"], "",
              f'{r["archivos"]} entradas de archivos, incluidas {r["miembros_zip"]} dentro de ZIP.',
              f'{r["web"]} registros web. {r["grupos_sha256"]} grupos con SHA-256 idéntico.',
              f'{r["grupos_crc_pendientes"]} grupos candidatos por CRC32 pendientes de verificar.',
              "", "Lectura"]
    lineas += [f"  {k}: {v}" for k, v in sorted(r["por_lectura"].items())]
    lineas += ["", "Uso y archivo"]
    lineas += [f"  {k}: {v}" for k, v in sorted(r["por_integracion"].items())]
    lineas += ["", "Por origen (una entrada puede proceder de más de uno)"]
    lineas += [f"  {k}: {v}" for k, v in sorted(r["por_origen"].items())]
    audit = leer(ROOT / "informes" / "cotejo-anki-todos-los-mazos.json", {})
    if audit:
        lineas += ["", f'Cotejo de Todos los mazos.txt ({audit["filas_parseadas"]} filas)']
        lineas += [f"  {k}: {v}" for k, v in sorted(audit["por_estado"].items())]
        if c := audit.get("coleccion"):
            lineas.append(f'  {c["equivalentes_al_txt"]}/{c["notas_totales"]} notas del .colpkg equivalentes al TXT')
    lineas += ["", "Fuentes principales y estado", "  Una fuente parcial sigue abierta a nuevos lotes."]
    for f in datos["fuentes_web"]:
        if f.get("fuente") != "Baquedano" or not f.get("version"):
            lineas.append(f'  {f["estado"]} · {f["url"]}' + (f' · {f["version"]}' if f.get("version") else ""))
    lineas += ["", "Recursos incorporados o archivados"]
    for f in datos["archivos"]:
        if f["usos"] or f.get("archivo"):
            usos = ", ".join(dict.fromkeys(e["destino"] for e in f["usos"]))
            archivo = f' · {f["archivo"]["evidencia"]} · copia {f["archivo"]["copia"]}' if f.get("archivo") else ""
            lineas.append(f'  {f["ruta"]} · {usos}{archivo}')
    destino = INFORME
    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destino.parent, delete=False, mode="w", encoding="utf-8") as tmp:
        tmp.write("\n".join(lineas) + "\n")
    os.replace(tmp.name, destino)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sin-abrir-zip-nuevos", action="store_true")
    args = ap.parse_args()
    print(json.dumps(escanear(not args.sin_abrir_zip_nuevos), ensure_ascii=False, indent=2))
