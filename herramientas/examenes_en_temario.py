"""Relaciona las preguntas de las últimas siete convocatorias de TAI con la página del temario en PDF.

Cada pregunta se compara con el texto de las páginas de teoría del PDF de su tema (TF-IDF). Solo se
conserva la mejor página cuando la coincidencia es clara. El visor del temario enseña esas preguntas,
de forma escueta, en un lateral junto a la página que se está leyendo.

Convocatorias: 2018, 2019, 2021, 2023, 2024, 2025 (mayo de 2026) y el extraordinario de 2025 (julio de 2026),
en ingreso libre y promoción interna.
"""

from collections import defaultdict
import re

from sugerir_paginas import STOP, theory_pages

UMBRAL = 0.08
MARGEN = 1.08
MAXIMO_ENUNCIADO = 200
MAXIMO_RESPUESTA = 120

CONVOCATORIAS = ("2025", "2025-ext", "2024", "2023", "2021", "2019", "2018")
PATRON = re.compile(
    r"^(?:(?P<modelo>tai-age-2025-modelo-(?P<m>[ab]))"
    r"|(?:acid-)?(?P<ext>tai-li-2025-ext)"
    r"|(?:acid-)?tai-(?P<acceso>li|pi)-(?P<anio>2018|2019|2021|2023|2024|2025)(?:-modelo-(?P<m2>[ab]))?(?:-p2-s(?P<s>\d))?$)")


def convocatoria(identificador):
    """Devuelve (clave de convocatoria, etiqueta breve) o None si el examen no es de las siete últimas."""
    hallado = PATRON.match(identificador or "")
    if not hallado:
        return None
    if hallado["modelo"]:
        return "2025", f"TAI 2025 · mod. {hallado['m'].upper()}"
    if hallado["ext"]:
        return "2025-ext", "TAI 2025 · extraordinaria"
    acceso = "promoción" if hallado["acceso"] == "pi" else "libre"
    detalle = f" · mod. {hallado['m2'].upper()}" if hallado["m2"] else (f" · supuesto {hallado['s']}" if hallado["s"] else "")
    return hallado["anio"], f"TAI {hallado['anio']} · {acceso}{detalle}"


def recortar(texto, limite):
    texto = re.sub(r"\s+", " ", (texto or "").replace("`", "")).strip()
    if len(texto) <= limite:
        return texto
    corte = texto[:limite].rsplit(" ", 1)[0].rstrip(",;:. ")
    return corte + "…"


def examenes_en_temario(root, catalogo, filas, normalize):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except ImportError:
        return {}
    por_id = {clave: tema for tema in catalogo for clave in (tema["id"], tema["studyTopic"])}
    por_tema = defaultdict(list)
    vistas = set()
    for q in filas:
        datos = convocatoria(q.get("exam"))
        if not datos or q.get("outsideProgram") or type(q.get("c")) is not int or q.get("keyState") == "sin_verificar":
            continue
        tema = next((por_id[clave] for clave in (q.get("pdfTopic"), q.get("t"), q.get("theory")) if clave in por_id), None)
        if not tema or tema.get("directed"):
            continue
        firma = q.get("studyKey") or normalize(q["e"])[:90]
        if (tema["id"], firma) in vistas:
            continue
        vistas.add((tema["id"], firma))
        por_tema[tema["id"]].append((q, datos))
    resultado = {}
    for tema in catalogo:
        candidatas = por_tema.get(tema["id"])
        if not candidatas:
            continue
        paginas = list(theory_pages(root / "biblioteca" / tema["pdf"], normalize))
        if len(paginas) < 2:
            continue
        vectorizador = TfidfVectorizer(sublinear_tf=True, stop_words=STOP, ngram_range=(1, 2), min_df=1)
        matriz = vectorizador.fit_transform([texto for _, texto in paginas])
        textos = [normalize(q["e"] + " " + ((q["o"][q["c"]] if q["c"] < len(q["o"]) else "") + " ") * 2) for q, _ in candidatas]
        similitud = (vectorizador.transform(textos) @ matriz.T).toarray()
        filas_tema = []
        for (q, (convo, etiqueta)), fila in zip(candidatas, similitud):
            orden = fila.argsort()[::-1]
            mejor, segundo = fila[orden[0]], fila[orden[1]] if len(orden) > 1 else 0
            if mejor < UMBRAL or mejor < segundo * MARGEN:
                continue
            filas_tema.append([paginas[orden[0]][0], etiqueta, recortar(q["e"], MAXIMO_ENUNCIADO),
                               recortar(q["o"][q["c"]], MAXIMO_RESPUESTA), q["id"], CONVOCATORIAS.index(convo)])
        filas_tema.sort(key=lambda fila: (fila[0], fila[5], fila[4]))
        if filas_tema:
            resultado[tema["id"]] = [fila[:5] for fila in filas_tema]
    return resultado
