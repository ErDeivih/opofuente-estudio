"""Convierte los apuntes OEP26 (Word por bloque) en fuentes LaTeX por tema, conservando su resaltado.

El rojo de los apuntes marca lo más preguntado y el amarillo lo subrayado: se traducen a \\opoimp y \\hl.
Cada bloque se divide por tema según SECCIONES (el mismo mapa que usa cotejar_apuntes_nuevos.py), se
desplaza un nivel de título para colgarlo del tema y se registra en programas/fuentes-por-tema.json
como fuente "extra" (aparece en «Desarrollo completo»).

Uso:
  python -B -X utf8 biblioteca/herramientas/incorporar_apuntes_oep26.py <b1.docx> <b2.docx> <b3.docx> <b4.docx>
Es repetible: reescribe sus propios ficheros y no duplica entradas.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from cotejar_apuntes_nuevos import SECCIONES, coincide, norm
from construir_temario import FUENTES, arreglar_imagenes, limpiar_unicode

BIB = FUENTES.parent
DESTINO = FUENTES / "apuntes-oep26"
NOMBRE = "Apuntes OEP26 de Sergio (Zoro TAI)"
ROJOS = re.compile(r"^(?:FF0000|EE0000|E00000|C00000|C61B25|C0504D|D00000|FF3333)$", re.I)
AMARILLOS = {"FFD966", "FFC000", "FFFF00", "FFF2CC", "FFE699"}
# Centinelas (uso privado de Unicode): Pandoc los deja intactos y luego se cambian por la macro.
CENTINELAS = {"\ue000": "\\opoimp{", "\ue001": "}", "\ue002": "\\hl{", "\ue003": "}"}


def marcar_docx(origen: Path, destino: Path) -> dict:
    """Copia el DOCX envolviendo en centinelas el texto rojo (lo más preguntado) y el amarillo (subrayado)."""
    cuenta = {"rojo": 0, "marca": 0}

    def envolver(r: str, abre: str, cierra: str) -> str:
        return re.sub(r"(<w:t(?: [^>]*)?>)([^<]+)(</w:t>)", lambda m: m.group(1) + abre + m.group(2) + cierra + m.group(3), r)

    def run(m):
        r = m.group(0)
        color = re.search(r'<w:color w:val="(\w+)"', r)
        relleno = re.search(r'<w:shd [^>]*w:fill="(\w+)"', r)
        resalte = re.search(r'<w:highlight w:val="(yellow|green|cyan)"', r)
        if color and ROJOS.match(color.group(1)):
            cuenta["rojo"] += 1
            return envolver(r, "\ue000", "\ue001")
        if (relleno and relleno.group(1).upper() in AMARILLOS) or resalte:
            cuenta["marca"] += 1
            return envolver(r, "\ue002", "\ue003")
        return r

    def parrafo(m):
        p = m.group(0)
        if re.search(r'<w:pStyle w:val="(?:Heading|Ttulo|Titulo|TDC)', p):
            return p  # los títulos no llevan marcas: ensuciarían el índice y los marcadores del PDF
        return re.sub(r"<w:r[ >].*?</w:r>", run, p, flags=re.S)

    with zipfile.ZipFile(origen) as zin, zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            datos = zin.read(item.filename)
            if item.filename == "word/document.xml":
                datos = re.sub(r"<w:p[ >].*?</w:p>", parrafo, datos.decode("utf-8"), flags=re.S).encode("utf-8")
            zout.writestr(item, datos)
    return cuenta


def titulo_plano(linea: str) -> str:
    linea = re.sub(r"\s*\\label\{[^}]*\}\s*$", "", linea)  # el identificador no es parte del título
    corto = re.match(r"\\\w+\*?\[(.*?)\]\{", linea)
    if corto:
        return corto.group(1)
    m = re.search(r"\\texorpdfstring\{.*\}\{(.*)\}\}\s*(?:\\label.*)?$", linea)
    t = m.group(1) if m else re.sub(r"^\\\w+\*?\{", "", linea)
    return re.sub(r"\\[a-zA-Z]+\*?|[{}]", "", t).strip()


IMAGEN = re.compile(r"(?:\\protect)?\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}")


def sacar_imagenes(linea: str) -> tuple[str, list[str]]:
    """Las imágenes ancladas en un título (páginas escaneadas) pasan a figuras tras el título."""
    figuras = [r"\begin{center}\includegraphics[width=\linewidth,height=0.8\textheight,keepaspectratio]{" + ruta
               + r"}\end{center}" for ruta in IMAGEN.findall(linea)]
    return IMAGEN.sub("", linea), figuras


def desplazar(tex: str) -> str:
    """Baja un nivel los títulos para que cuelguen del tema."""
    orden = ["section", "subsection", "subsubsection", "paragraph", "subparagraph"]

    def sub(m):
        i = orden.index(m.group(1))
        return "\\" + orden[min(i + 1, 4)] + (m.group(2) or "") + (m.group(3) or "") + "{"
    return re.sub(r"\\(section|subsection|subsubsection|paragraph)(\*?)(\[[^\]]*\])?\{", sub, tex)


def convertir_bloque(bloque: str, docx: Path, trabajo: Path) -> dict[str, str]:
    marcado = trabajo / f"{bloque}-marcado.docx"
    cuenta = marcar_docx(docx, marcado)
    DESTINO.mkdir(parents=True, exist_ok=True)
    salida = subprocess.run(
        ["pandoc", "-f", "docx", "-t", "latex", "--wrap=preserve", f"--extract-media=media/{bloque}", str(marcado)],
        cwd=DESTINO, capture_output=True, text=True, encoding="utf-8")
    if salida.returncode:
        raise RuntimeError(salida.stderr[-1500:])
    tex = arreglar_imagenes(limpiar_unicode(salida.stdout), DESTINO, DESTINO / "conv")
    for centinela, macro in CENTINELAS.items():
        tex = tex.replace(centinela, macro)
    # los runs de Word no siempre llevan el espacio tras el punto: «2026.\opoimp{La» pasa a «2026. \opoimp{La»
    tex = re.sub(r"([.;:,])(\\(?:opoimp|hl)\{)(?=[A-ZÁÉÍÓÚÑ])", r"\1 \2", tex)
    partes: dict[str, list[str]] = {}
    actual = None
    buf: list[str] = []
    for linea in tex.splitlines():
        if re.match(r"\\(?:section|subsection)(?:\[[^\]]*\])?\{", linea):
            plano = norm(titulo_plano(linea))
            nuevo = actual
            for clave, tid in SECCIONES[bloque]:
                if coincide(clave, plano):
                    nuevo = tid
                    break
            if nuevo != actual and buf and actual:
                partes.setdefault(actual, []).append("\n".join(buf))
                buf = []
            actual = nuevo
            linea, figuras = sacar_imagenes(linea)
            if actual:
                buf.append(linea)
                buf.extend(figuras)
            continue
        if actual:
            buf.append(linea)
    if buf and actual:
        partes.setdefault(actual, []).append("\n".join(buf))
    print(f"{bloque}: rojo={cuenta['rojo']} marca={cuenta['marca']} temas={sorted(partes)}")
    return {tid: desplazar("\n".join(v)) for tid, v in partes.items()}


ESTRUCTURA = set("""articulo articulos art arts apartado apartados disposicion disposiciones adicional adicionales
transitoria transitorias derogatoria final capitulo capitulos titulo titulos seccion secciones tema temas punto puntos
letra letras numero numeros ley leyes organica real decreto rd este esta estos estas segun entre sobre desde hasta
para como pero cuando donde cada otro otra ademas tambien puede pueden""".split())


def aporta_contenido(plano: str) -> bool:
    """Un fragmento rojo sirve si dice algo más que «Artículo 66» o un título suelto."""
    contenido = [w for w in re.findall(r"[a-zñ]{4,}", plano) if w not in ESTRUCTURA]
    return len(contenido) >= 2 or (len(contenido) == 1 and bool(re.search(r"\d", plano)) and len(plano) >= 6)


def fusionar_rojos(linea: str) -> str:
    """Une rojos contiguos para no cortar palabras ni frases: opoimp{A} opoimp{rtículo} pasa a opoimp{Artículo}."""
    anterior = None
    while anterior != linea:
        anterior = linea
        linea = re.sub(r"(\\opoimp\{[^{}]*)\}\\opoimp\{", r"\1", linea)
    return linea


def fragmentos_rojos(tex: str) -> list[tuple[str, str]]:
    """(apartado, fragmento) de cada \\opoimp{...} del tema, con llaves equilibradas y sin repetir."""
    salida, vistos, apartado = [], set(), "Inicio"
    for linea in map(fusionar_rojos, tex.splitlines()):
        if re.match(r"\\(?:sub)*section(?:\[[^\]]*\])?\{", linea):
            apartado = titulo_plano(linea) or apartado
        i = 0
        while (i := linea.find("\\opoimp{", i)) >= 0:
            j, nivel = i + len("\\opoimp{"), 1
            while j < len(linea) and nivel:
                nivel += {"{": 1, "}": -1}.get(linea[j], 0) if linea[j - 1] != "\\" else 0
                j += 1
            bruto = linea[i + len("\\opoimp{"):j - 1]
            texto = bruto.strip()
            # el rojo a veces empieza a mitad de palabra («A» + «rtículo»): se recupera la parte anterior
            if (inicio := re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+$", linea[:i])) and texto[:1].isalpha():
                texto = inicio.group(0) + texto
            # y a veces termina a mitad de palabra («agruparl» + «os»): se recupera la parte posterior
            if bruto[-1:].isalpha() and (fin := re.match(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", linea[j:])):
                texto += fin.group(0)
            i = j
            plano = norm(re.sub(r"\\[a-zA-Z]+", "", texto))
            if aporta_contenido(plano) and plano not in vistos:
                vistos.add(plano)
                salida.append((apartado, texto))
    return salida


def lo_mas_preguntado(tex: str, maximo: int = 90) -> str:
    """Lista por apartado de lo que los apuntes marcan en rojo (lo más preguntado)."""
    por_apartado: dict[str, list[str]] = {}
    for apartado, texto in fragmentos_rojos(tex)[:maximo]:
        por_apartado.setdefault(apartado, []).append(texto)
    if sum(len(v) for v in por_apartado.values()) < 4:  # una lista de uno o dos datos no justifica una parte
        return ""
    out = [r"\begin{clave}[Lo marcado en rojo en los apuntes]Repasa esta lista antes de hacer tests: "
           r"son los datos que los apuntes señalan como más preguntados.\end{clave}"]
    for apartado, items in por_apartado.items():
        out.append(r"\noindent{\sffamily\bfseries\color{opomorado}" + apartado + r"}\par\nopagebreak")
        out.append(r"\begin{itemize}[nosep]" + "".join(r"\item \opoimp{" + x + "}" for x in items) + r"\end{itemize}")
    return "\n".join(out)


def regenerar_rojos():
    """Recalcula «Lo más preguntado» desde los .tex ya generados, sin volver a convertir los Word."""
    for carpeta in sorted(DESTINO.iterdir()):
        fuente = carpeta / f"{NOMBRE}.tex"
        if not fuente.is_file():
            continue
        rojo = lo_mas_preguntado(fuente.read_text(encoding="utf-8"))
        destino = carpeta / "lo-mas-preguntado.tex"
        if rojo:
            destino.write_text(rojo + "\n", encoding="utf-8")
        else:
            destino.unlink(missing_ok=True)
        print(f"{carpeta.name:8} {rojo.count(chr(92) + 'item') if rojo else 0} fragmentos")


def main():
    if sys.argv[1:] == ["--solo-rojos"]:
        return regenerar_rojos()
    docx = [Path(a) for a in sys.argv[1:5]]
    if len(docx) != 4 or not all(p.is_file() for p in docx):
        sys.exit(__doc__)
    por_tema = {}
    with tempfile.TemporaryDirectory() as t:
        for bloque, ruta in zip(("b1", "b2", "b3", "b4"), docx):
            por_tema.update(convertir_bloque(bloque, ruta, Path(t)))
    rels = {}
    for tid, tex in por_tema.items():
        carpeta = DESTINO / tid
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / f"{NOMBRE}.tex").write_text(tex + "\n", encoding="utf-8")
        rojo = lo_mas_preguntado(tex)
        destino_rojo = carpeta / "lo-mas-preguntado.tex"
        if rojo:
            destino_rojo.write_text(rojo + "\n", encoding="utf-8")
        elif destino_rojo.exists():
            destino_rojo.unlink()
        rels[tid] = f"apuntes-oep26/{tid}/{NOMBRE}.tex"
    mapa_path = BIB / "programas" / "fuentes-por-tema.json"
    mapa = json.loads(mapa_path.read_text(encoding="utf-8"))
    for tid, rel in rels.items():
        extra = mapa["tai-2026"].setdefault(tid, {}).setdefault("extra", [])
        extra[:] = [x for x in extra if not x.startswith("apuntes-oep26/")] + [rel]
    mapa_path.write_text(json.dumps(mapa, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rels)} temas con apuntes OEP26 registrados")


if __name__ == "__main__":
    main()
