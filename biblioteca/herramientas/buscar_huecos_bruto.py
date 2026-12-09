"""Busca en el material en bruto pasajes de teoría que cada tema aún no recoge.

Recorre las lecturas extraídas de los documentos clasificados como temario o resumen,
asigna cada pasaje al tema más afín entre los que ya sugería `recursos/por-tema`,
y conserva los que aportan términos que el PDF vigente del tema no contiene.
Solo selecciona: no redacta nada ni toca el temario.

Uso: python -B -X utf8 biblioteca/herramientas/buscar_huecos_bruto.py [--tema b3-t07] [--maximo 30]
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess
import unicodedata
import zipfile

import numpy as np
import pymupdf
from sklearn.feature_extraction.text import TfidfVectorizer

from archivo_fuentes import BIB, guardar_json

ROOT = BIB.parent
FONDO = ROOT / "datos" / "fondo"
SALIDA = ROOT / "informes" / "huecos-bruto.json"
BRUTO = FONDO / "originales-locales" / "bruto"
CACHE = FONDO / "extracciones-teoria"
LIMITE_BYTES = 60_000_000
ROLES = {"temario", "resumen o esquema"}
PAGINAS_NO_TEORIA = ("test de práctica", "preguntas del banco")
SOLO_LETRAS = re.compile(r"[a-zñ]{5,}")
PALABRA = re.compile(r"[a-zñ0-9]{3,}")
PARRAFO_TEST = re.compile(r"(?m)^\s*(?:[a-dA-D][\)\.]\s|\d{1,3}[\.\)-]\s*(?:¿|[A-ZÁÉÍÓÚ]))")
PARO = set("""para como pero esta este estos estas ellos ellas cuando donde desde entre sobre sino todo todos todas
cada otro otra otros otras puede pueden deben debe sera seran tiene tienen hasta mismo misma mismos mismas tambien
cual cuales quien quienes segun mediante dentro fuera ambos ademas asi solo solamente parte partes cuyo cuya
tema temas apartado apartados punto puntos figura tabla ejemplo ejemplos siguiente siguientes pagina paginas
articulo articulos capitulo capitulos titulo titulos""".split())


def quitar_acentos(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def palabras(texto):
    return PALABRA.findall(quitar_acentos(texto))


def terminos(texto):
    return {w for w in SOLO_LETRAS.findall(quitar_acentos(texto)) if w not in PARO}


def cargar(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def textos_de_temas():
    """Texto de teoría vigente de cada tema, sin el banco de preguntas."""
    indice = cargar(BIB / "pdf" / "indice.json")["temas"]
    for entry in indice.values():
        with pymupdf.open(BIB / entry["pdf"]) as doc:
            tablas = doc.get_toc()
            corte = next((p for _, t, p in tablas if t.casefold().startswith(PAGINAS_NO_TEORIA)), len(doc) + 1)
            texto = "\n".join(pagina.get_text() for numero, pagina in enumerate(doc, 1) if numero < corte)
        yield entry["id"], entry, texto


def paginas_de_lectura(sha):
    """Texto ya extraído por la lectura general cuando la extracción propia quedó vacía."""
    fichero = FONDO / "originales-locales" / "lectura" / f"{sha}.json"
    if not sha or not fichero.is_file():
        return []
    partes = re.split(r"--- Página (\d+) ---\n", cargar(fichero).get("texto", ""))
    return [(int(numero), texto) for numero, texto in zip(partes[1::2], partes[2::2]) if texto.strip()]


def contenido_original(fila):
    """Bytes del original: miembro de un ZIP de la descarga o fichero suelto del archivo en bruto."""
    ruta = fila["path"].replace("\\", "/")
    if fila["origin"] == "drive":
        archivo = BRUTO / Path(ruta).name
        if archivo.is_file():
            with zipfile.ZipFile(archivo) as zip_:
                return zip_.read(fila["name"])
    elif fila["origin"].startswith("telegram") and "/bruto/" in ruta:
        archivo = BRUTO / ruta.split("/bruto/", 1)[1]
        if archivo.is_file():
            return archivo.read_bytes()
    return None


def paginas_de_original(identidad, filas):
    """Texto de un PDF, Word o texto plano leído del original; se guarda en caché para repetir la búsqueda."""
    cache = CACHE / f"{identidad}.json"
    if cache.is_file():
        return [tuple(par) for par in cargar(cache)]
    for fila in filas:
        if fila["size"] > LIMITE_BYTES:
            continue
        try:
            datos = contenido_original(fila)
        except (OSError, KeyError, zipfile.BadZipFile):
            continue
        if not datos:
            continue
        sufijo = Path(fila["name"]).suffix.lower()
        paginas = []
        try:
            if sufijo == ".pdf":
                with pymupdf.open(stream=datos, filetype="pdf") as doc:
                    paginas = [(n, pagina.get_text()) for n, pagina in enumerate(doc, 1)]
            elif sufijo == ".docx":
                ejecucion = subprocess.run(["pandoc", "-f", "docx", "-t", "plain", "--wrap=none"], input=datos,
                                           capture_output=True, timeout=180)
                paginas = [(None, ejecucion.stdout.decode("utf-8", "replace"))]
            elif sufijo in (".txt", ".md"):
                paginas = [(None, datos.decode("utf-8", "replace"))]
        except (RuntimeError, ValueError, subprocess.SubprocessError):
            continue
        paginas = [(n, t) for n, t in paginas if t.strip()]
        if sum(len(t) for _, t in paginas) > 2000:
            guardar_json(cache, paginas)
            return paginas
    return []


def documentos_candidatos():
    """Documentos de teoría sugeridos por tema, con su texto extraído o leído del original."""
    por_identidad = defaultdict(list)
    for fila in cargar(FONDO / "catalogo.json"):
        por_identidad[fila["identity"]].append(fila)
    sugeridos = defaultdict(dict)
    for carpeta in (BIB / "recursos" / "por-tema").iterdir():
        for fichero in carpeta.glob("*.json"):
            for fuente in cargar(fichero).get("fuentes_locales", []):
                sugeridos[fuente["identidad_crc32"]][fichero.stem] = fuente["afinidad"]
    vistos = set()
    for identidad, temas in sugeridos.items():
        filas = por_identidad.get(identidad)
        if not filas or filas[0]["role_hint"] not in ROLES:
            continue
        paginas, huella = [], None
        lectura = FONDO / "extracciones" / f"{identidad}.json"
        if lectura.is_file():
            datos = cargar(lectura)
            huella = datos.get("sha256")
            paginas = [(p["page"], p["text"]) for p in datos.get("pages", []) if p.get("text", "").strip()]
            paginas = paginas or paginas_de_lectura(huella)
        paginas = paginas or paginas_de_original(identidad, filas)
        if not paginas:
            continue
        huella = huella or identidad
        if huella in vistos:
            continue
        vistos.add(huella)
        yield identidad, filas[0]["name"], temas, paginas


def trozos(paginas, objetivo=900, minimo=350):
    """Divide en párrafos de longitud útil conservando la página de origen."""
    actual, longitud, primera = [], 0, None
    for numero, texto in paginas:
        for parrafo in re.split(r"\n\s*\n", texto):
            limpio = re.sub(r"\s+", " ", parrafo).strip()
            if len(limpio) < 40:
                continue
            if primera is None:
                primera = numero
            actual.append(limpio)
            longitud += len(limpio)
            if longitud >= objetivo:
                yield primera, " ".join(actual)
                actual, longitud, primera = [], 0, None
    if longitud >= minimo:
        yield primera, " ".join(actual)


def parece_teoria(texto):
    letras = sum(c.isalpha() for c in texto)
    if letras / max(len(texto), 1) < 0.72 or len(PARRAFO_TEST.findall(texto)) >= 2:
        return False
    return len(set(palabras(texto))) >= 40


def principal():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--tema")
    argumentos.add_argument("--maximo", type=int, default=30)
    argumentos.add_argument("--afinidad", type=float, default=0.09)
    argumentos.add_argument("--novedad", type=float, default=0.35)
    opciones = argumentos.parse_args()

    temas = {tid: (entry, texto) for tid, entry, texto in textos_de_temas()}
    orden = list(temas)
    vocabulario = {tid: terminos(texto) for tid, (_, texto) in temas.items()}
    vectorizador = TfidfVectorizer(tokenizer=palabras, lowercase=False, token_pattern=None, sublinear_tf=True,
                                   min_df=1, max_df=0.5, strip_accents=None)
    perfiles = vectorizador.fit_transform(
        f'{entry["titulo"]} {entry["titulo"]} {entry["epigrafe"]} {texto}' for entry, texto in temas.values())

    candidatos = defaultdict(list)
    for identidad, nombre, sugeridos, paginas in documentos_candidatos():
        posibles = [orden.index(t) for t in sugeridos if t in temas and (not opciones.tema or t == opciones.tema)]
        if not posibles:
            continue
        for pagina, texto in trozos(paginas):
            if not parece_teoria(texto):
                continue
            vector = vectorizador.transform([texto])
            afinidades = (perfiles[posibles] @ vector.T).toarray().ravel()
            mejor = int(np.argmax(afinidades))
            tid, afinidad = orden[posibles[mejor]], float(afinidades[mejor])
            if afinidad < opciones.afinidad:
                continue
            propios = terminos(texto)
            nuevos = sorted(propios - vocabulario[tid])
            if len(nuevos) < 6 or len(nuevos) / max(len(propios), 1) < opciones.novedad:
                continue
            candidatos[tid].append({"documento": nombre, "identidad": identidad, "pagina": pagina,
                                    "afinidad": round(afinidad, 3), "nuevos": nuevos, "texto": texto})

    salida = {}
    for tid, filas in candidatos.items():
        filas.sort(key=lambda f: f["afinidad"] * len(f["nuevos"]) ** 0.5, reverse=True)
        elegidos = []
        for fila in filas:
            conjunto = set(fila["nuevos"])
            if any(len(conjunto & set(otro["nuevos"])) / len(conjunto | set(otro["nuevos"])) > 0.5 for otro in elegidos):
                continue
            elegidos.append(fila)
            if len(elegidos) == opciones.maximo:
                break
        salida[tid] = {"titulo": temas[tid][0]["titulo"], "epigrafe": temas[tid][0]["epigrafe"],
                       "candidatos_totales": len(filas), "pasajes": elegidos}
    guardar_json(SALIDA, salida)
    for tid in orden:
        if tid in salida:
            print(f'{tid:12} {salida[tid]["candidatos_totales"]:5} candidatos, {len(salida[tid]["pasajes"]):3} conservados')
    print(f"Escrito {SALIDA}")


if __name__ == "__main__":
    principal()
