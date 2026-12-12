"""Construye el temario en LaTeX/PDF de Opofuente a partir de las fuentes de biblioteca/fuentes.

Uso:
  python -B biblioteca/herramientas/construir_temario.py            # todo lo que haya cambiado
  python -B biblioteca/herramientas/construir_temario.py b4-t07     # solo esos temas
  python -B biblioteca/herramientas/construir_temario.py --todo     # fuerza recompilar

Solo escribe dentro de biblioteca/ (cache, tex, pdf). Lee, sin modificarlos, los datos publicados
de la app (app/estudio-datos) para añadir a cada tema sus preguntas del banco con explicación.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from archivo_fuentes import guardar_json

BIB = Path(__file__).resolve().parents[1]
ROOT = BIB.parent
FUENTES = BIB / "fuentes"
CACHE = BIB / "cache"
TEX = BIB / "tex"
PDF = BIB / "pdf"
PLANTILLA = BIB / "plantilla"
PROPIO = BIB / "propio"
APPDATA = ROOT / "app" / "estudio-datos"
VERSION = "6"  # súbelo para invalidar la caché de conversiones

LEVELS = ["section", "subsection", "subsubsection", "paragraph", "subparagraph"]
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u26FF\u2700-\u27BF\uFE0F\u200D\u20E3\U000E0000-\U000E007F]")
SUSTITUCIONES = {"\u2705": "[sí]", "\u274C": "[no]", "\u2714": "[sí]", "\u2716": "[no]", "\u27A1": "→",
                 "\u2B50": "*", "\u26A0": "¡Atención!"}


def leer_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def huella(*partes) -> str:
    h = hashlib.sha1()
    for p in partes:
        h.update(str(p).encode("utf-8"))
    return h.hexdigest()[:16]


def huella_fichero(p: Path) -> str:
    st = p.stat()
    return huella(p.as_posix(), st.st_size, int(st.st_mtime), VERSION)


def tex_escape(s: str) -> str:
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
           "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(rep.get(c, c) for c in s)


def limpiar_unicode(t: str) -> str:
    for a, b in SUSTITUCIONES.items():
        t = t.replace(a, b)
    return EMOJI.sub("", t)


def pandoc(args, entrada: str | None = None, cwd=None) -> str:
    r = subprocess.run(["pandoc", *args], input=entrada, capture_output=True, text=True,
                       encoding="utf-8", cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-2000:])
    return r.stdout


def nivel_minimo(tex: str) -> int | None:
    for i, l in enumerate(LEVELS):
        if re.search(r"\\" + l + r"\*?\{", tex):
            return i
    return None


def arreglar_imagenes(tex: str, base: Path, media: Path) -> str:
    """Resuelve rutas, convierte formatos que XeLaTeX no admite y quita las que faltan."""
    from PIL import Image

    def sustituir(m):
        opts, ruta = m.group(1) or "", m.group(2)
        p = Path(ruta)
        if not p.is_absolute():
            p = (base / ruta)
        if not p.exists():
            return r"\textit{[imagen no disponible]}"
        ext = p.suffix.lower()
        if ext in (".gif", ".bmp", ".tif", ".tiff", ".webp"):
            media.mkdir(parents=True, exist_ok=True)
            dest = media / (huella(p.as_posix()) + ".png")
            if not dest.exists():
                try:
                    Image.open(p).convert("RGB").save(dest)
                except Exception:
                    return r"\textit{[imagen no convertible]}"
            p = dest
        elif ext not in (".png", ".jpg", ".jpeg", ".pdf"):
            return r"\textit{[imagen en formato " + tex_escape(ext) + "]}"
        return r"\includegraphics" + opts + "{" + p.resolve().as_posix() + "}"

    return re.sub(r"\\includegraphics(\[[^\]]*\])?\{([^}]*)\}", sustituir, tex)


def convertir(fuente: Path, nivel_destino: int = 1) -> str:
    """Convierte DOCX/MD/TEX a un fragmento LaTeX cuyo nivel superior es LEVELS[nivel_destino]."""
    if fuente.suffix.lower() == ".txt" and fuente.parent == FUENTES / "bandeja" and "__web-" in fuente.name:
        lineas = fuente.read_text(encoding="utf-8").splitlines()
        return "\n\n".join(tex_escape(l) for l in lineas if l.strip())
    clave = huella(huella_fichero(fuente), nivel_destino)
    dcache = CACHE / clave
    frag = dcache / "fragmento.tex"
    if frag.exists():
        return frag.read_text(encoding="utf-8")
    dcache.mkdir(parents=True, exist_ok=True)
    ext = fuente.suffix.lower()
    if ext == ".tex":
        tex = fuente.read_text(encoding="utf-8")
    else:
        comunes = ["-t", "latex", "--wrap=preserve", "--syntax-highlighting=none"]
        if ext == ".docx":
            base_args = ["-f", "docx", str(fuente), "--extract-media", str(dcache)]
            base = dcache
            entrada = None
        else:
            texto = fuente.read_text(encoding="utf-8", errors="replace")
            texto = re.sub(r"\A---\n.*?\n---\n", "", texto, flags=re.S)  # cabecera YAML
            texto = limpiar_unicode(texto)
            base_args = ["-f", "markdown-yaml_metadata_block+lists_without_preceding_blankline"]
            base = fuente.parent
            entrada = texto
        tex = pandoc(base_args + comunes, entrada, cwd=str(base))
        mn = nivel_minimo(tex)
        if mn is not None and mn != nivel_destino:
            tex = pandoc(base_args + comunes + [f"--shift-heading-level-by={nivel_destino - mn}"], entrada,
                         cwd=str(base))
        tex = arreglar_imagenes(tex, base, dcache / "conv")
    if ext == ".docx":
        # los DOCX traen portada e índice manual (\hyperref) antes del primer apartado: fuera
        parrafos = re.split(r"(\n\s*\n)", tex)
        i = 0
        while i < len(parrafos):
            p = parrafos[i].strip()
            if not p or "\\hyperref[" in p or (len(p) < 120 and p == p.upper() and "\\" not in p):
                i += 1
                continue
            break
        if any("\\hyperref[" in x for x in parrafos[:i]):
            tex = "".join(parrafos[i:])
    tex = limpiar_unicode(tex)
    frag.write_text(tex, encoding="utf-8")
    return tex


def imagen_mapa(p: Path) -> Path:
    from PIL import Image
    dest = CACHE / "mapas" / (huella(huella_fichero(p)) + ".jpg")
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(p).convert("RGB")
        im.thumbnail((2400, 3400))
        im.save(dest, "JPEG", quality=82, optimize=True)
    return dest


def titulos(tex: str, nivel: str) -> list[str]:
    out = []
    for m in re.finditer(r"\\" + nivel + r"\*?\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", tex):
        t = m.group(1)
        t = re.sub(r"\\texorpdfstring\{((?:[^{}]|\{[^{}]*\})*)\}\{[^{}]*\}", r"\1", t)
        t = re.sub(r"\\label\{[^}]*\}", "", t)
        t = re.sub(r"\\(textbf|emph|hl|textit|ul)\{([^{}]*)\}", r"\2", t)
        t = re.sub(r"\s+", " ", t).strip()
        if t and len(t) < 140:
            out.append(t)
    return out


def esquema(tex_fuentes: list[str]) -> str:
    """Esquema del tema: cada apartado principal con sus subapartados, en cajas."""
    bloques = []
    for tex in tex_fuentes:
        partes = re.split(r"(?=\\subsection\*?\{)", tex)
        for p in partes:
            ts = titulos(p, "subsection")
            if not ts:
                continue
            hijos = titulos(p, "subsubsection")[:9]
            bloques.append((ts[0], hijos))
    if not bloques:
        return ""
    vistos, unicos = set(), []
    for t, h in bloques:
        k = re.sub(r"\W", "", t.lower())
        if k not in vistos:
            vistos.add(k)
            unicos.append((t, h))
    unicos = unicos[:24]
    cajas = []
    for t, hijos in unicos:
        if not hijos:  # sin subapartados: una ficha sencilla, sin barra de título vacía debajo
            cajas.append(r"\begin{tcolorbox}[opobase,colback=opoazulclaro!45,colframe=opoazul,fontupper=\sffamily\footnotesize\bfseries\color{opoazul}]"
                         + t + r"\end{tcolorbox}")
            continue
        cuerpo = r"\begin{itemize}[leftmargin=*,nosep,label={\color{opoazul}\textbullet}]" + "".join(
            r"\item " + h for h in hijos) + r"\end{itemize}"
        cajas.append(r"\begin{tcolorbox}[opobase,colback=opoazulclaro!45,colframe=opoazul,title={" + t +
                     r"},halign title=flush left,fontupper=\sffamily\footnotesize]" + cuerpo + r"\end{tcolorbox}")
    return (r"\begin{tcbraster}[raster columns=2,raster equal height=rows,raster column skip=4mm,raster row skip=3mm]"
            + "\n".join(cajas) + r"\end{tcbraster}")


# ---------------- Preguntas del banco publicado (solo lectura) ----------------
_BANCO = None


def banco() -> dict:
    global _BANCO
    if _BANCO is None:
        _BANCO = {}
        try:
            ind = leer_json(APPDATA / "indice.json")
            for b in ind["blocks"]:
                for q in leer_json(APPDATA / b["file"]):
                    tema = q.get("t") or ""
                    # Se excluye la numeración histórica de B1. Telegram sigue el anexo V de 2026.
                    coincide_b1 = not re.fullmatch(r"b1-t\d+", tema) or q["id"].startswith("telegram-tai-2026-b1-")
                    if (tema and coincide_b1 and q.get("x")
                            and isinstance(q.get("c"), int) and q.get("keyState") != "sin_verificar"):
                        _BANCO.setdefault(tema, []).append(q)
        except Exception as e:  # la app puede no estar publicada
            print("Aviso: sin banco de la app:", e, file=sys.stderr)
        # bancos importados en biblioteca/preguntas: exámenes oficiales con notas por opción
        sustituidas = set()
        for f in sorted((BIB / "preguntas").glob("*.json")):
            if f.name == "indice.json":
                continue
            for q in leer_json(f):
                if q.get("practica") and q.get("preguntas"):
                    for pregunta in q["preguntas"]:
                        _BANCO.setdefault(pregunta["t"], []).append(pregunta)
                    continue
                if q.get("t") and q.get("x") and not q.get("anulada") and not q.get("contexto"):
                    q.setdefault("proof", "oficial")
                    _BANCO.setdefault(q["t"], []).append(q)
                    if q.get("enApp"):
                        sustituidas.add(q["enApp"])
        for t, lista in _BANCO.items():
            _BANCO[t] = [q for q in lista if q["id"] not in sustituidas]
    return _BANCO


def md_a_tex(t: str) -> str:
    """Markdown mínimo de enunciados y explicaciones (enlaces, negrita, cursiva) a LaTeX seguro."""
    t = limpiar_unicode(str(t).strip())
    trozos, pos = [], 0
    for m in re.finditer(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", t):
        trozos.append(tex_escape(t[pos:m.start()]))
        url = m.group(2).replace("\\", "/").replace("%", r"\%").replace("#", r"\#")
        trozos.append(r"\href{" + url + "}{" + tex_escape(m.group(1)) + "}")
        pos = m.end()
    trozos.append(tex_escape(t[pos:]))
    s = "".join(trozos)
    s = re.sub(r"\*\*(.+?)\*\*", lambda m: r"\textbf{" + m.group(1) + "}", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", lambda m: r"\emph{" + m.group(1) + "}", s)
    return s


def preguntas_tex(tid: str, maximo: int = 80) -> str:
    qs = banco().get(tid, [])
    orden = {"oficial": 0, "fuente": 1}
    qs = sorted(qs, key=lambda q: (not any(q.get("notas") or []), bool(q.get("obsoleta")),
                                   orden.get(q.get("proof"), 2), q.get("examen", ""), q["id"]))[:maximo]
    if not qs:
        return ""
    L = [r"\begin{enumerate}[label=\textbf{\arabic*.},leftmargin=*,itemsep=7pt]"]
    for q in qs:
        L.append(r"\item " + md_a_tex(q["e"]) + r"\par\nopagebreak\begin{enumerate}[label=\alph*),nosep,leftmargin=1.8em]"
                 + "".join(r"\item " + md_a_tex(o) for o in q["o"]) + r"\end{enumerate}")
    L.append(r"\end{enumerate}")
    L.append(r"\section{Soluciones explicadas}")
    L.append(r"\begin{enumerate}[label=\textbf{\arabic*.},leftmargin=*,itemsep=5pt]")
    for q in qs:
        letra = "abcdefgh"[q["c"]] if 0 <= q["c"] < 8 else str(q["c"])
        meta = ", ".join(x for x in [q.get("f") or "", "clave " + (q.get("keyState") or q.get("proof") or "")] if x.strip())
        extra = ""
        notas = [(j, n) for j, n in enumerate(q.get("notas") or []) if n and j != q["c"]]
        if notas:
            extra = (r"\begin{itemize}[nosep,leftmargin=1.4em,label={\color{oporojo}\textbf{×}}]\small" +
                     "".join(r"\item \textbf{" + "abcdefgh"[j] + ")} " + md_a_tex(n) for j, n in notas) + r"\end{itemize}")
        if q.get("obsoleta"):
            extra += r"{\color{oporojo}\footnotesize\textbf{Ojo: norma cambiada desde el examen.} " + md_a_tex(q.get("nota_obsoleta") or "") + "}"
        L.append(r"\item \textbf{\color{opoverde}" + letra + r")} " + md_a_tex(q["x"]) +
                 r" {\color{opogris}\footnotesize(" + tex_escape(meta) + ")}" + extra)
    L.append(r"\end{enumerate}")
    return "\n".join(L)


@lru_cache(maxsize=1)
def correcciones_fuentes():
    path = BIB / "programas" / "correcciones-fuentes.json"
    return leer_json(path) if path.is_file() else {}


def incluir(rel: str, nivel: int) -> str:
    """Cualquier fuente como LaTeX: DOCX/MD/TXT/TEX se convierten; PDF se inserta tal cual; imágenes como figura."""
    p = FUENTES / rel
    ext = p.suffix.lower()
    if not p.exists():
        return r"\begin{nota}[Fuente no encontrada]" + tex_escape(rel) + r"\end{nota}"
    if ext == ".pdf":
        return r"\includepdf[pages=-,pagecommand={\thispagestyle{fancy}},width=0.92\paperwidth]{" + p.resolve().as_posix() + "}"
    if ext in (".png", ".jpg", ".jpeg"):
        return r"\begin{center}\includegraphics[width=\linewidth,height=0.8\textheight,keepaspectratio]{" + p.resolve().as_posix() + r"}\end{center}"
    if ext in (".gif", ".webp"):
        return r"\begin{center}\includegraphics[width=\linewidth,height=0.8\textheight,keepaspectratio]{" + imagen_mapa(p).as_posix() + r"}\end{center}"
    if ext in (".docx", ".md", ".tex", ".txt", ".markdown"):
        texto = convertir(p, nivel)
        for ajuste in correcciones_fuentes().get(rel, []):
            anterior = ajuste["antes"]
            if texto.count(anterior) != 1:
                raise ValueError(f"No se localiza una sola coincidencia para {ajuste['id']} en {rel}")
            texto = texto.replace(anterior, ajuste["despues"], 1)
        return texto
    return r"\begin{nota}[Formato sin conversor]" + tex_escape(rel) + r"\end{nota}"


def fusionar(base: dict, extra: dict) -> dict:
    for prog, temas in extra.items():
        for tid, roles in temas.items():
            destino = base.setdefault(prog, {}).setdefault(tid, {})
            for rol, lista in roles.items():
                actual = destino.setdefault(rol, [])
                actual.extend(x for x in lista if x not in actual)
    return base


# ---------------- Composición ----------------

def bloque_fuentes(desc: list[tuple[str, str]]) -> str:
    filas = "".join(r"\item \textbf{" + tex_escape(a) + "}: " + tex_escape(b) for a, b in desc)
    return r"\begin{itemize}[nosep,leftmargin=*]" + filas + r"\end{itemize}"


DESCRIPCION = {
    "alfon": "apuntes de Alfon (resumen con lo más preguntado en color)",
    "gabrilov": "github.com/gabrilov/tai, licencia MIT, redactado con ayuda de IA: contrastar",
    "propio": "desarrollo con referencias y ejemplos de estudio",
    "oep26": "apuntes de Sergio (Zoro TAI) para la OEP 2026; lo más preguntado, en rojo; solo uso privado de estudio",
    "bruto": "fichas redactadas a partir de otros apuntes del archivo, con cita literal comprobada y revisión cruzada; solo uso privado de estudio",
}


def ampliaciones(tid: str, cuerpo: list, fuentes_desc: list, info: dict | None = None) -> None:
    """Añade las fichas aceptadas de `buscar_huecos_bruto` + `ampliar_temarios_modelos`."""
    fichero = FUENTES / "ampliaciones-bruto" / tid / "ampliaciones.tex"
    if not fichero.is_file():
        return
    cuerpo.append(r"\opoparte{Ampliaciones de material complementario}"
                  r"{Datos y matices de otros apuntes que el tema no recogía; cada ficha cita su fuente. "
                  r"Si el dato depende de una norma, contrástalo con la versión vigente.}")
    cuerpo.append(fichero.read_text(encoding="utf-8"))
    fuentes_desc.append(("Ampliaciones", DESCRIPCION["bruto"]))
    if info is not None:
        info["partes"].append("ampliaciones")


def nombre_fuente(rel: str) -> str:
    p = Path(rel)
    n = re.sub(r"^\d+(,\d+)*\s*", "", p.stem).replace("_", " ").strip()
    if re.fullmatch(r"b\d+ \d+", n.lower()):
        return "Texto de desarrollo"
    if n.isupper():
        n = n[:1].upper() + n[1:].lower()
        n = re.sub(r"\b(ue|lopd|lopdgdd|ce|boe|ens|eni|iso|iec|tic|rgpd|ia|dns|ip|tcp|html|xml|sql)\b",
                   lambda m: m.group(0).upper(), n)
    return n


@lru_cache(maxsize=1)
def recurrencia() -> dict:
    ruta = BIB / "recursos" / "recurrencia.json"
    return leer_json(ruta) if ruta.is_file() else {}


def recurrencia_tex(tid: str) -> list[str]:
    datos = recurrencia()
    conceptos = datos.get("temas", {}).get(tid, [])
    if not conceptos:
        return []
    grupos = datos["grupos"]
    linea = [r"\section{Prioridades de repaso}", r"\begin{itemize}[nosep]"]
    for concepto in conceptos:
        fuentes = concepto["por_fuente"]
        cifras = ", ".join(f"{grupos[k]} {v['preguntas']}" for k, v in fuentes.items())
        detalle = cifras or "Epígrafe de estudio sin coincidencias en la muestra"
        linea.append(r"\item \textbf{" + tex_escape(concepto["nombre"]) + "} " +
                     r"\par\small " + tex_escape(detalle) + r"\normalsize")
    linea.extend([
        r"\end{itemize}",
        r"\begin{nota}[Cómo leer los recuentos]Cada cifra cuenta enunciados distintos localizados en ese grupo. "
        r"Una pregunta puede tocar varios conceptos. En temas nuevos o reformados, utiliza el programa vigente para orientar el estudio."
        r"\end{nota}",
    ])
    return linea


@lru_cache(maxsize=1)
def fichas_repaso():
    return leer_json(BIB / "programas" / "repaso-por-tema.json")


@lru_cache(maxsize=1)
def aportes_repaso():
    path = PROPIO / "aportes-apuntes-2026.json"
    return leer_json(path) if path.is_file() else {}


def figura_apunte(name):
    import pymupdf

    directory = (FUENTES / "github/ismailhaddouche__TAI_OEP_2026/recursos").resolve()
    origin = (directory / name).resolve()
    if not origin.is_relative_to(directory) or origin.suffix != ".svg":
        raise ValueError(f"Figura de repaso inválida: {name}")
    data = origin.read_bytes()
    destination = CACHE / "figuras-repaso" / f"{origin.stem}-{hashlib.sha256(data).hexdigest()[:12]}.pdf"
    if not destination.exists():
        destination.parent.mkdir(exist_ok=True, parents=True)
        with pymupdf.open(stream=data, filetype="svg") as image:
            destination.write_bytes(image.convert_to_pdf())
    return destination.as_posix()


def anteponer_repaso(tema, cuerpo, info):
    tid = tema["id"]
    ficha = fichas_repaso()[tid]
    resumen = [
        r"\opoparte{Repaso de un vistazo}{}",
        r"\noindent\textbf{" + tex_escape(f"{tema['etiqueta']} · {tema['titulo_corto']}") + r"}\par\smallskip",
        r"\opoidea{" + tex_escape(ficha["summary"]) + r"}",
        r"\begin{ejemplo}[Ejemplo]" + tex_escape(ficha["example"]) + r"\end{ejemplo}",
        r"\opopregunta{" + tex_escape(ficha["exercise"]) + r"}{" + tex_escape(ficha["answer"]) + r"}",
    ]
    if ficha.get("caveat"):
        resumen.append(r"\noindent\textbf{Matiz de examen.} " + tex_escape(ficha["caveat"]))
    if addition := aportes_repaso().get(tid):
        resumen.extend([r"\medskip\noindent\textbf{" + tex_escape(addition["titulo"]) + r"}\par",
                        tex_escape(addition["texto"]),
                        r"\smallskip\noindent\textit{Ejemplo.} " + tex_escape(addition["ejemplo"])])
        if reference := addition.get("referencia"):
            resumen.append(r"\quad\href{" + reference + r"}{Referencia}")
        if name := addition.get("figura"):
            resumen.extend([r"\begin{center}\includegraphics[width=.90\linewidth,height=.24\textheight,keepaspectratio]{" + figura_apunte(name) + "}",
                            r"\par\small " + tex_escape(addition["pie"]) + r"\end{center}"])
    ficha = PROPIO / f"{tid}-repaso.tex"
    if ficha.is_file():
        resumen += [r"\opoparte{Ejemplos y errores frecuentes}{Reglas de decisión y una aplicación breve.}",
                    ficha.read_text(encoding="utf-8")]
    cuerpo[:0] = resumen
    info["partes"].insert(0, "repaso")


def componer_tai(prog: dict, tema: dict, mapa: dict, cyl_de: list[str]) -> tuple[str, dict]:
    tid = tema["id"]
    info = {"fuentes": [], "partes": []}
    cuerpo = []
    fuentes_desc = []
    resumen_tex, desarrollo_tex = [], []

    for rel in mapa.get("resumen", []):
        resumen_tex.append((rel, incluir(rel, 2 if len(mapa.get("resumen", [])) > 1 else 1)))
    desarrollos = mapa.get("desarrollo", []) + mapa.get("extra", [])
    # Los .tex (apuntes OEP26) ya traen sus niveles: solo varias fuentes Markdown/Word compiten por el nivel de apartado.
    convertibles = [rel for rel in desarrollos if not rel.endswith(".tex")]
    for rel in desarrollos:
        desarrollo_tex.append((rel, incluir(rel, 2 if len(convertibles) > 1 else 1)))

    propio = PROPIO / f"{tid}.tex"
    texto_propio = propio.read_text(encoding="utf-8") if propio.exists() else ""
    claves = PROPIO / f"{tid}-claves.tex"
    if claves.exists():
        cuerpo.append(r"\opoparteinline{Esquema y claves}{}")
        cuerpo.append(claves.read_text(encoding="utf-8"))
        fuentes_desc.append(("Esquema y claves", DESCRIPCION["propio"]))
    mas_preguntado = FUENTES / "apuntes-oep26" / tid / "lo-mas-preguntado.tex"
    if mas_preguntado.exists():
        cuerpo.append(r"\opoparteinline{Lo más preguntado (apuntes OEP26)}{}")
        cuerpo.append(mas_preguntado.read_text(encoding="utf-8"))
        info["partes"].append("mas-preguntado")
    encabezados = titulos(texto_propio, "section")
    if encabezados:
        esq = (r"\begin{enumerate}[leftmargin=*]" + "".join(r"\item " + titulo for titulo in encabezados)
               + r"\end{enumerate}")
    else:
        ref = [texto_propio] if texto_propio else [t for _, t in desarrollo_tex] or [t for _, t in resumen_tex]
        esq = esquema(ref)
    if esq:
        cuerpo.append(r"\opoparteinline{Esquema del tema}{}")
        cuerpo.append(esq)
        info["partes"].append("esquema")
    for i, rel in enumerate(mapa.get("mapa", [])):
        p = FUENTES / rel
        if p.exists():
            if i == 0:
                cuerpo.append(r"\opoparte{Mapas mentales}{}")
            img = imagen_mapa(p).as_posix()
            if i:
                cuerpo.append(r"\clearpage")
            cuerpo.append(r"\begin{center}\includegraphics[width=\linewidth,height=0.8\textheight,keepaspectratio]{" + img + r"}\end{center}")
            info["partes"].append("mapa")
    if texto_propio:
        cuerpo.append(r"\opoparte{Desarrollo del tema}{}")
        cuerpo.append(texto_propio)
        info["partes"].append("propio")
        fuentes_desc.append(("Desarrollo del tema", DESCRIPCION["propio"]))
    if resumen_tex:
        cuerpo.append(r"\opoparte{Resumen esencial}{}")
        for rel, t in resumen_tex:
            if len(resumen_tex) > 1:
                cuerpo.append(r"\section{" + tex_escape(nombre_fuente(rel)) + "}")
            cuerpo.append(t)
        info["partes"].append("resumen")
        fuentes_desc.append(("Resumen esencial", DESCRIPCION["alfon"]))
    if desarrollo_tex:
        cuerpo.append(r"\opoparte{Desarrollo completo}{}")
        for rel, t in desarrollo_tex:
            if len(convertibles) > 1 or rel.startswith("apuntes-oep26/"):
                cuerpo.append(r"\section{" + tex_escape(nombre_fuente(rel)) + "}")
            cuerpo.append(t)
        info["partes"].append("desarrollo")
        fuentes_desc.append(("Desarrollo completo", DESCRIPCION["gabrilov"]))
        if any(r.startswith("apuntes-oep26/") for r in mapa.get("extra", [])):
            fuentes_desc.append(("Apuntes OEP26", DESCRIPCION["oep26"]))
    ampliaciones(tid, cuerpo, fuentes_desc, info)
    for rel in mapa.get("test", []):
        cuerpo.append(r"\opoparte{Test de práctica}{}")
        cuerpo.append(incluir(rel, 1))
        info["partes"].append("test")
    anexos = mapa.get("anexo", [])
    if anexos:
        cuerpo.append(r"\opoparte{Material añadido}{Recursos subidos a la bandeja y asignados a este tema, tal como llegaron.}")
        for rel in anexos:
            cuerpo.append(r"\section{" + tex_escape(nombre_fuente(rel.split("__", 1)[-1])) + "}")
            cuerpo.append(incluir(rel, 2))
        info["partes"].append("anexo")
        fuentes_desc.append(("Material añadido", f"{len(anexos)} recurso(s) de la bandeja"))
    pq = preguntas_tex(tid)
    if pq:
        cuerpo.append(r"\opoparte{Preguntas del banco con explicación}{}")
        cuerpo.append(pq)
        info["partes"].append("banco")
        info["preguntas"] = len(banco().get(tid, []))
    if not cuerpo:
        cuerpo.append(r"\begin{nota}[Tema pendiente]Todavía no hay fuentes asignadas a este tema. Añádelas en \texttt{programas/fuentes-por-tema.json} o súbelas a la bandeja.\end{nota}")
    prioridades = recurrencia_tex(tid)
    if prioridades:
        cuerpo.extend([r"\clearpage", *prioridades])
        info["partes"].append("recurrencia")
    anteponer_repaso(tema, cuerpo, info)
    if cyl_de:
        fuentes_desc.append(("También sirve para Soporte CyL", ", ".join(cyl_de)))
    info["fuentes"] = mapa.get("resumen", []) + mapa.get("desarrollo", []) + mapa.get("test", []) + mapa.get("mapa", [])
    if tid in aportes_repaso():
        fuentes_desc.append(("Aplicaciones de repaso", "Fichas contrastadas de Ismail Haddouche Rhali, licencia MIT"))
    info["creditos"] = fuentes_desc
    portada = (r"\opoportada{" + tex_escape(prog["corto"]) + "}{" + tex_escape(tema["etiqueta"]) + "}{" + tex_escape(tema["titulo_corto"]) + "}{"
               + tex_escape(tema["epigrafe"]) + novedad(tema) + "}{" + tex_escape(tema["bloque_nombre"]) + "}{}")
    return documento(tema["etiqueta"], tema["titulo_corto"], portada, cuerpo), info


def novedad(tema: dict) -> str:
    n = tema.get("novedad_2026")
    if not n:
        return ""
    return r"\par\medskip{\color{opoambar}\sffamily\bfseries Novedad del programa de 2026:} " + tex_escape(n)


def ajustar_lineas_largas(tex):
    for literal in ("application/vnd.oasis.opendocument.spreadsheet", "application/x-www-form-urlencoded",
                    "@BasicAuthenticationMechanismDefinition", "Microsoft.Extensions.DependencyInjection",
                    "docker-distribution-registry"):
        tex = tex.replace(r"\texttt{" + literal + "}", r"\nolinkurl{" + literal + "}")
    return (tex.replace(r"\subsection{Respuestas}\label{respuestas}" + "\n\n" + r"\begin{enumerate}",
                        r"\subsection{Respuestas}\label{respuestas}" + "\n\n" + r"\begin{enumerate}[nosep]")
            .replace("http://administracionelectronica.gob.es/ENI/XSD/v1.0/documento-e",
                        r"\nolinkurl{http://administracionelectronica.gob.es/ENI/XSD/v1.0/documento-e}")
            .replace(r"{[}R1..R4{]}+R5+R6+R7+R8+R9",
                     r"{[}R1..R4{]}+\allowbreak{}R5+\allowbreak{}R6+\allowbreak{}R7+\allowbreak{}R8+\allowbreak{}R9")
            .replace(r"\texttt{v=DKIM1;\ k=rsa;\ p=\textless{}clave\_pública\_en\_base64\textgreater{}}",
                     r"\texttt{v=DKIM1; k=rsa;} \nolinkurl{p=<clave_pública_en_base64>}")
            .replace(r"\$ scp paco@almendro.admin.org:/etc/hosts paco@abedul.admin.org:/etc/hosts",
                     r"\par\texttt{\$ scp} \nolinkurl{paco@almendro.admin.org:/etc/hosts} "
                     r"\nolinkurl{paco@abedul.admin.org:/etc/hosts}"))


def cabecera_tema(tid: str, corto: str, maximo: int = 62) -> str:
    """Texto de la cabecera de página: etiqueta del tema y su título recortado para que quepa en una línea."""
    t = corto if len(corto) <= maximo else corto[:maximo - 1].rsplit(" ", 1)[0] + "…"
    return f"{tid} – {t}"


def documento(tid, corto, portada, cuerpo):
    return "\n".join([
        r"\documentclass[11pt,a4paper]{article}",
        r"\usepackage{opo}",
        r"\hypersetup{pdftitle={" + tex_escape(tid + " " + corto) + "}}",
        r"\begin{document}", r"\opotemacabecera{" + tex_escape(cabecera_tema(tid, corto)) + "}", portada,
        ajustar_lineas_largas("\n".join(cuerpo)), r"\end{document}", ""])


def titulo_corto(ep: str) -> str:
    t = re.split(r"(?<=[a-záéíóú)])\. ", ep)[0].rstrip(".")
    return t if len(t) <= 130 else t[:127].rsplit(" ", 1)[0] + "…"


def compilar(dirt: Path, nombre: str) -> tuple[bool, str]:
    env = dict(os.environ)
    env["TEXINPUTS"] = str(PLANTILLA) + os.pathsep + env.get("TEXINPUTS", "")
    ok, log = True, ""
    for _ in range(2):
        r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"{nombre}.tex"],
                           cwd=dirt, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        if r.returncode != 0:
            ok = False
            lg = (dirt / f"{nombre}.log").read_text(encoding="utf-8", errors="replace") if (dirt / f"{nombre}.log").exists() else r.stdout
            i = lg.find("\n! ")
            log = lg[i:i + 1500] if i >= 0 else lg[-1500:]
            break
    return ok, log


def datos_pdf(pdf: Path) -> dict:
    try:
        import pymupdf
        with pymupdf.open(pdf) as d:
            resultado = {"paginas": len(d)}
            marcadores = d.get_toc()
            repaso = next((p for _, titulo, p in marcadores if titulo == "Repaso de un vistazo"), None)
            if repaso:
                resultado["pagina_repaso"] = repaso
            esquema = next((p for _, titulo, p in marcadores
                            if titulo.startswith(("Esquema", "Resumen"))), repaso)
            if esquema:
                resultado["pagina_esquema"] = esquema
            return resultado
    except Exception:
        return {"paginas": 0}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("temas", nargs="*")
    ap.add_argument("--todo", action="store_true")
    ap.add_argument("--hilos", type=int, default=4)
    args = ap.parse_args()

    mapa = leer_json(BIB / "programas" / "fuentes-por-tema.json")
    extra = BIB / "programas" / "fuentes-extra.json"
    if extra.exists():
        fusionar(mapa, leer_json(extra))
    tai = leer_json(BIB / "programas" / "tai-2026.json")
    cyl = leer_json(BIB / "programas" / "cyl-soporte-2026.json")
    tai["corto"] = "TAI · AGE 2026"
    cyl["corto"] = "Soporte Informático · Junta de CyL"
    cyl_por_tai = {}
    for cid, m in mapa["cyl-soporte-2026"].items():
        if cid.startswith("_"):
            continue
        for t in m.get("tai", []):
            cyl_por_tai.setdefault(t, []).append(cid)

    trabajos = []
    for t in tai["temas"]:
        t["etiqueta"] = f"B{t['bloque']} · T{t['n']}"
        t["bloque_nombre"] = f"Bloque {t['bloque']}: {tai['bloques'][str(t['bloque'])]}"
        t["titulo_corto"] = titulo_corto(t["epigrafe"])
        trabajos.append(("tai-2026", t))
    for t in cyl["temas"]:
        t["etiqueta"] = ("Común " if t["grupo"] == "comun" else "Específico ") + str(t["n"])
        t["bloque_nombre"] = t["bloque"] or "Parte común"
        t["titulo_corto"] = titulo_corto(t["epigrafe"])
        trabajos.append(("cyl-soporte-2026", t))
    if args.temas:
        trabajos = [w for w in trabajos if w[1]["id"] in args.temas]

    indice_p = PDF / "indice.json"
    indice = leer_json(indice_p) if indice_p.exists() else {"temas": {}}
    tai_por_id = {t["id"]: t for t in tai["temas"]}

    def hacer(trabajo):
        pid, tema = trabajo
        tid = tema["id"]
        try:
            if pid == "tai-2026":
                tex, info = componer_tai(tai, tema, mapa["tai-2026"].get(tid, {}), cyl_por_tai.get(tid, []))
            else:
                tex, info = componer_cyl(cyl, tema, mapa["cyl-soporte-2026"].get(tid, {}), tai_por_id, mapa["tai-2026"])
        except Exception as e:
            return pid, tid, {"estado": "error", "error": f"composición: {e}"[:1500]}
        dirt = TEX / pid / tid
        dirt.mkdir(parents=True, exist_ok=True)
        h = huella(tex, (PLANTILLA / "opo.sty").read_text(encoding="utf-8"))
        destino = PDF / pid / f"{tid}.pdf"
        previo = indice["temas"].get(f"{pid}/{tid}", {})
        if (dirt / "tema.editado").exists() and destino.exists():
            # Revisión cruzada del 12-12-2026: el tema.tex se editó a mano; no se regenera.
            return pid, tid, previo
        if not args.todo and previo.get("huella") == h and destino.exists():
            return pid, tid, previo
        (dirt / "tema.tex").write_text(tex, encoding="utf-8")
        t0 = time.time()
        ok, log = compilar(dirt, "tema")
        res = {**info, "programa": pid, "id": tid, "titulo": tema["titulo_corto"], "etiqueta": tema["etiqueta"],
               "epigrafe": tema["epigrafe"], "bloque": tema["bloque_nombre"], "huella": h,
               "construido": time.strftime("%Y-%m-%d %H:%M"), "segundos": round(time.time() - t0)}
        if ok:
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dirt / "tema.pdf", destino)
            res.update(estado="ok", pdf=destino.relative_to(BIB).as_posix(),
                       kb=destino.stat().st_size // 1024, **datos_pdf(destino))
        else:
            res.update(estado="error", error=log)
        return pid, tid, res

    banco()  # Carga el índice completo antes de compartirlo con los hilos de compilación.
    fallos_compilacion = []
    with ThreadPoolExecutor(max_workers=args.hilos) as ex:
        for pid, tid, res in ex.map(hacer, trabajos):
            key = f"{pid}/{tid}"
            previo = indice["temas"].get(key, {})
            if res.get("estado") == "error":
                fallos_compilacion.append(key)
            if (res.get("estado") == "ok" or previo.get("estado") != "ok"
                    or not (BIB / previo["pdf"]).is_file()):
                indice["temas"][key] = res
            print(f"{res.get('estado'):5} {pid}/{tid} {res.get('paginas', '')} pág {res.get('error', '')[:300]}", flush=True)

    indice["programas"] = [
        {"id": "tai-2026", "titulo": tai["titulo"], "fuente": tai["fuente"], "url": tai["url"], "examen": tai["examen"],
         "bloques": tai["bloques"], "temas": [t["id"] for t in tai["temas"]]},
        {"id": "cyl-soporte-2026", "titulo": cyl["titulo"], "fuente": cyl["fuente"], "url": cyl["url"],
         "temas": [t["id"] for t in cyl["temas"]]}]
    indice["actualizado"] = time.strftime("%Y-%m-%d %H:%M")
    guardar_json(indice_p, indice, indent=1)
    (BIB / "lector" / "indice.js").write_text("window.OPO_INDICE = " + json.dumps(indice, ensure_ascii=False) + ";\n",
                                              encoding="utf-8")
    errores = [k for k, v in indice["temas"].items() if v.get("estado") != "ok"]
    print(f"Hecho. {len(indice['temas']) - len(errores)} temas en PDF, {len(errores)} con error: {errores}")
    if fallos_compilacion:
        raise SystemExit(f"Fallos de compilación en esta ejecución: {', '.join(fallos_compilacion)}")


def componer_cyl(prog, tema, m, tai_por_id, mapa_tai):
    cuerpo = []
    fuentes_desc = []
    preguntas = preguntas_tex(tema["id"])
    if m.get("hueco"):
        cuerpo.append(r"\begin{trampa}[Falta material propio de Castilla y León]" + tex_escape(m["hueco"]) +
                      r" Este hueco se cubrirá en cuanto entre una fuente (súbela a la bandeja).\end{trampa}")
    propio = PROPIO / f"{tema['id']}.tex"
    if propio.exists():
        cuerpo.append(r"\clearpage")
        cuerpo.append(propio.read_text(encoding="utf-8"))
        fuentes_desc.append(("Desarrollo del tema", DESCRIPCION["propio"]))
    nombres = {"resumen": "Resumen", "desarrollo": "Desarrollo", "extra": "Ampliación", "test": "Test", "anexo": "Material añadido"}
    for rol, titulo in nombres.items():
        if m.get(rol):
            cuerpo.append(r"\opoparte{" + titulo + r" (Castilla y León)}{Fuentes propias de este tema.}")
            for rel in m[rol]:
                cuerpo.append(r"\section{" + tex_escape(nombre_fuente(rel.split("__", 1)[-1])) + "}")
                cuerpo.append(incluir(rel, 2))
            fuentes_desc.append((titulo + " CyL", f"{len(m[rol])} fuente(s)"))
    for tid in m.get("tai", []):
        t = tai_por_id[tid]
        if m.get("lectura_dirigida"):
            fuentes_desc.append((f"Consulta TAI B{t['bloque']} T{t['n']}", t["titulo_corto"]))
            continue
        mt = mapa_tai.get(tid, {})
        cl = PROPIO / f"{tid}-claves.tex"
        cuerpo.append(r"\opoparte{Del temario TAI: " + tex_escape(f"B{t['bloque']} T{t['n']}") + "}{" + tex_escape(t["epigrafe"]) + "}")
        if cl.exists():
            cuerpo.append(r"\section{Esquema y claves}" + cl.read_text(encoding="utf-8"))
        pt = PROPIO / f"{tid}.tex"
        if pt.exists():
            cuerpo.append(pt.read_text(encoding="utf-8"))
        for rel in mt.get("resumen", []):
            cuerpo.append(r"\section{Resumen: " + tex_escape(nombre_fuente(rel)) + "}")
            cuerpo.append(incluir(rel, 2))
        for rel in mt.get("desarrollo", []):
            cuerpo.append(r"\section{Desarrollo: " + tex_escape(nombre_fuente(rel)) + "}")
            cuerpo.append(incluir(rel, 2))
        fuentes_desc.append((f"TAI B{t['bloque']} T{t['n']}", t["epigrafe"][:120]))
    ampliaciones(tema["id"], cuerpo, fuentes_desc)
    if preguntas:
        cuerpo.append(r"\opoparte{Preguntas del tema con explicación}{Practica las reglas del programa de Soporte CyL.}")
        cuerpo.append(preguntas)
    if not m.get("tai") and not propio.exists():
        cuerpo.append(r"\begin{nota}[Tema pendiente]No hay todavía desarrollo para este tema.\end{nota}")
    portada = (r"\opoportada{" + tex_escape(prog["corto"]) + "}{" + tex_escape(tema["etiqueta"]) + "}{" + tex_escape(tema["titulo_corto"]) + "}{"
               + tex_escape(tema["epigrafe"]) + "}{" + tex_escape(tema["bloque_nombre"]) + "}{}")
    partes = (["propio"] if propio.exists() else []) + (["tai"] if m.get("tai") else [])
    prioridades = recurrencia_tex(tema["id"])
    if prioridades:
        cuerpo.extend([r"\clearpage", *prioridades])
        partes.append("recurrencia")
    info = {"fuentes": m.get("tai", []), "hueco": m.get("hueco", ""), "partes": partes, "creditos": fuentes_desc}
    anteponer_repaso(tema, cuerpo, info)
    if preguntas:
        partes.append("banco")
        info["preguntas"] = len(banco().get(tema["id"], []))
    return documento(tema["etiqueta"], tema["titulo_corto"], portada, cuerpo), info


if __name__ == "__main__":
    main()
