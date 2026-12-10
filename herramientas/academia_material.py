"""Publica los catálogos de lectura y de supuestos que consume la academia."""
from collections import defaultdict
import re
import unicodedata

# Supuestos de los dos tomos ADAMS: Desarrollo de sistemas (III) y Sistemas y comunicaciones (IV).
PREFIJOS_ADAMS = ("sup3-supuesto-", "sup4-supuesto-")


def texto_normalizado(texto):
    texto = texto.translate(str.maketrans({"﴾": "(", "﴿": ")"}))
    plano = "".join(ch for ch in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(ch))
    return " ".join(plano.casefold().split())


def encabezado_normalizado(texto):
    return re.sub(r"^\d+(?:\.\d+)*\.\s*", "", texto_normalizado(texto))


def localizar_apartados(pdf, reglas):
    """Resuelve encabezados contra el PDF actual y conserva sus coordenadas."""
    if not reglas:
        return []
    try:
        import pymupdf
    except ImportError:
        return []

    buscados = [encabezado_normalizado(r["heading"]) for r in reglas]
    hallados = {}
    with pymupdf.open(pdf) as doc:
        agrupados = defaultdict(list)
        tabla = doc.get_toc(simple=False)
        # El contenido empieza en la primera página con marcador: portada e índice quedan antes.
        minimo = max(2, tabla[0][2] - 1) if tabla else 3
        for _, titulo, _, info in tabla:
            agrupados[texto_normalizado(titulo)].append(info)
        marcadores = {titulo: opciones[0] for titulo, opciones in agrupados.items() if len(opciones) == 1}
        limites = []
        for regla in reglas:
            previo = marcadores.get(texto_normalizado(regla["after"]), {}) if regla.get("after") else {}
            siguiente = marcadores.get(texto_normalizado(regla["before"]), {}) if regla.get("before") else {}
            limites.append((max(minimo, previo.get("page", minimo)), siguiente.get("page", len(doc))))
        for i, regla in enumerate(reglas):
            nombre = regla.get("bookmark")
            if not nombre and not any(regla.get(k) for k in ("after", "before", "last")):
                nombre = regla["heading"]
            if nombre and (info := marcadores.get(texto_normalizado(nombre))):
                numero, punto = info.get("page", -1), info.get("to")
                inicio, fin = limites[i]
                if punto is not None and inicio <= numero < fin:
                    pagina = doc[numero]
                    destino = punto * pagina.transformation_matrix
                    hallados[i] = (float("inf"), numero + 1, round(destino.y / pagina.rect.height, 4))
        for pagina in doc if len(hallados) != len(reglas) else ():
            if pagina.number < minimo:
                continue
            bloques = pagina.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
            for bloque in bloques:
                for linea in bloque.get("lines", []):
                    tramos = linea["spans"]
                    literal = encabezado_normalizado("".join(t["text"] for t in tramos))
                    if len(literal) > 145:
                        continue
                    for i, encabezado in enumerate(buscados):
                        inicio, fin = limites[i]
                        if not inicio <= pagina.number < fin or reglas[i].get("bookmark") or not literal.startswith(encabezado):
                            continue
                        tamanho = max(t["size"] for t in tramos)
                        previo = hallados[i][0] if i in hallados else 0
                        if tamanho > previo + .05 or (reglas[i].get("last") and abs(tamanho - previo) < .05):
                            hallados[i] = (tamanho, pagina.number + 1, round(linea["bbox"][1] / pagina.rect.height, 4))
    return [{**reglas[i], "page": pagina, "offset": offset}
            for i, (_, pagina, offset) in sorted(hallados.items())]


def temas_pdf(root, load):
    biblioteca = root / "biblioteca"
    catalogo = biblioteca / "pdf" / "indice.json"
    if not catalogo.is_file():
        return []
    mapa = load(biblioteca / "programas" / "fuentes-por-tema.json").get("cyl-soporte-2026", {})
    repaso = biblioteca / "programas" / "repaso-por-tema.json"
    fichas = load(repaso) if repaso.is_file() else {}
    enlaces = biblioteca / "programas" / "enlaces-temario.json"
    apartados = load(enlaces) if enlaces.is_file() else {}
    recurrencia = biblioteca / "recursos" / "recurrencia.json"
    prioridades = load(recurrencia).get("panel", {}) if recurrencia.is_file() else {}
    indice_lectura = biblioteca / "pdf" / "lecturas" / "indice.json"
    lecturas = load(indice_lectura) if indice_lectura.is_file() else {}
    temas = []
    for tema in load(catalogo)["temas"].values():
        ruta = tema.get("pdf") or ""
        if not re.fullmatch(r"pdf/(?:tai-2026|cyl-soporte-2026)/[a-z0-9-]+\.pdf", ruta) or not (biblioteca / ruta).is_file():
            continue
        codigo = tema["id"]
        lectura = lecturas.get(codigo, {})
        pdf_lectura = lectura.get("pdf", "")
        if pdf_lectura and re.fullmatch(r"pdf/lecturas/[a-z0-9-]+\.pdf", pdf_lectura) and (biblioteca / pdf_lectura).is_file():
            lectura = {key: lectura[key] for key in ("pdf", "pages", "version")}
        else:
            lectura = None
        publicado = codigo
        if tema["programa"] == "cyl-soporte-2026":
            tipo = "comun" if codigo[4] == "c" else "especifico"
            publicado = f"cyl-soporte-2026-{tipo}-t{codigo[5:]}"
        temas.append({
            "id": codigo, "program": tema["programa"], "title": tema["titulo"],
            "scope": tema["epigrafe"], "block": tema["bloque"], "label": tema["etiqueta"],
            "pdf": ruta, "pages": tema["paginas"], "version": tema["huella"],
            "studyTopic": publicado, "related": mapa.get(codigo, {}).get("tai", []),
            "directed": bool(mapa.get(codigo, {}).get("lectura_dirigida")),
            "quickPage": tema.get("pagina_repaso"), "overviewPage": tema.get("pagina_esquema"),
            "reading": lectura,
            "review": fichas.get(codigo), "priority": prioridades.get(codigo),
            "sections": localizar_apartados(biblioteca / ruta, apartados.get(codigo)),
        })
    return sorted(temas, key=lambda t: (t["program"], t["id"]))


def coleccion_pdf(root, load):
    biblioteca = root / "biblioteca"
    catalogo = biblioteca / "pdf/colecciones/telegram-tai-2026/indice.json"
    if not catalogo.is_file():
        return None
    collection = load(catalogo)
    for doc in collection["documents"].values():
        path = doc["pdf"]
        if (not re.fullmatch(r"pdf/colecciones/telegram-tai-2026/[A-Za-z0-9-]+\.pdf", path)
                or not (biblioteca / path).is_file()):
            raise ValueError(f"PDF de la colección no disponible: {path}")
    return collection


def incorporar_practica_por_tema(preguntas, temas, raiz, load, options_valid, key_valid):
    archivo = raiz / "datos" / "estudio-preguntas-propias.json"
    if not archivo.is_file():
        return []
    catalogo = {t["id"]: t for t in temas}
    incorporadas = []
    for tid, lote in load(archivo).items():
        tema = catalogo[tid]
        bloque = "cyl" if tema["program"] == "cyl-soporte-2026" else tid.split("-")[0]
        for numero, pregunta in enumerate(lote, 1):
            if not options_valid(pregunta) or not key_valid(pregunta.get("c")) or not pregunta.get("x"):
                raise ValueError(f"Pregunta de práctica inválida en {tid}, número {numero}")
            q = {**pregunta, "id": f"practica-{tid}-{numero:02}", "f": "Práctica original del programa",
                 "b": bloque, "t": tema["studyTopic"], "theory": tema["studyTopic"], "proof": "practica",
                 "keyState": "practica"}
            preguntas[bloque].append(q)
            incorporadas.append((tema, q))
    return incorporadas


def completar_casos(casos, root, load, options_valid, key_valid):
    """Añade a cada supuesto las reservas oficiales y las ampliaciones de `completar_supuestos.py`."""
    archivo = root / "datos" / "estudio-supuestos-completados.json"
    if not archivo.is_file():
        return 0
    por_id = {caso["id"]: caso for caso in casos}
    total = 0
    for identificador, filas in load(archivo).items():
        caso = por_id.get(identificador)
        if not caso or caso.get("complete"):
            # Un supuesto cotejado con sus 40 posiciones no necesita ampliaciones redactadas.
            continue
        presentes = {q["id"] for q in caso["questions"]}
        for fila in filas:
            if fila["id"] in presentes:
                continue
            if not options_valid(fila) or not key_valid(fila.get("c")) or not fila.get("x"):
                raise ValueError(f"Pregunta completada inválida: {fila.get('id')}")
            caso["questions"].append(fila)
            total += 1
    return total


def ampliar_casos(casos, preguntas, root, load, options_valid, key_valid):
    indice = defaultdict(list)
    fuentes = root / "datos" / "fondo" / "aportes" / "examenes"
    agrupados = {}
    recursos = root / "biblioteca" / "preguntas"
    historicos = {c["id"]: c for c in load(recursos / "supuestos-oficiales.json")
                  if re.fullmatch(r"tai-(?:li|pi)-20(?:18|19|21|23|24|25)(?:-ext)?-p2-s[12]", c["id"])}
    for ruta in fuentes.glob("*.json"):
        registro = load(ruta)
        if (registro.get("app") or {}).get("study_cases") or registro["id"] in historicos:
            agrupados[registro["id"]] = registro
    for preguntas_bloque in preguntas.values():
        for q in preguntas_bloque:
            examen = q.get("exam", "")
            if (examen in agrupados or examen.startswith(PREFIJOS_ADAMS)) and q.get("context") and key_valid(q.get("c")):
                indice[examen].append(q)
    for identificador, items in sorted(indice.items()):
        if identificador in agrupados:
            record = agrupados[identificador]
            if identificador in historicos:
                original = historicos[identificador]
                if record.get("status") != "cotejado" or not all(q.get("x") for q in items):
                    continue
                contexto = items[0]["context"]
                if len(contexto) < 160 or not all(q["context"] == contexto for q in items):
                    continue
                bloque = original["bloque"]
                turno = "Libre" if "-li-" in identificador else "Promoción"
                extra = " · Extraordinario" if "-ext-" in identificador else ""
                oficial = record.get("key_status") == "definitiva"
                enlaces = [("Cuadernillo", (record.get("source") or {}).get("url")),
                           ("Plantilla definitiva", (record.get("answer_key") or {}).get("url"))] if oficial else [
                           ("Cuadernillos anotados y licencia", "https://github.com/AcidClawX41/OpoTAI-Entrenador-Oposicion-TAI")]
                casos.append({"id": identificador, "title": f"TAI {original['anio']} · {turno}{extra} · Bloque {bloque}",
                              "context": contexto, "category": "TAI · Exámenes anteriores", "route": bloque,
                              "caseSource": "Clave definitiva del tribunal." if oficial else
                              "Cuadernillo histórico con explicación y clave de la edición cotejada.",
                              "links": [{"label": etiqueta, "url": enlace} for etiqueta, enlace in enlaces if enlace],
                              "questions": [{k: v for k, v in q.items() if k != "context"}
                                            for q in sorted(items, key=lambda q: q["examOrder"])]})
                continue
            for bloque in record["app"]["study_cases"]:
                contexto = record["contexts"][bloque["context"]]
                filas = [q for q in items if q["context"] == contexto]
                if filas:
                    fuentes_caso = [("Cuadernillo", (record.get("source") or {}).get("url")),
                                    ("Plantilla", (record.get("answer_key") or {}).get("url"))]
                    casos.append({"id": f"{identificador}-{bloque['context']}", "title": bloque["title"],
                                  "context": contexto, "category": record["exercise"]["administration"],
                                  "route": bloque.get("route"), "guide": bloque.get("guide"),
                                  "caseSource": bloque.get("provenance"),
                                  "links": [{"label": label, "url": url} for label, url in fuentes_caso
                                            if url and url.startswith("https://")],
                                  "questions": [{k: v for k, v in q.items() if k != "context"}
                                                for q in sorted(filas, key=lambda q: q["examOrder"])]})
            continue
        record = load(fuentes / f"{identificador}.json")
        titulo = record["app"]["title"]
        contexto = items[0]["context"]
        numeradas = {q["number"] for q in record.get("questions", [])
                     if q.get("number") and (key_valid(q.get("c")) or (q.get("evidence") or {}).get("hold_reason"))}
        cotejado_completo = numeradas == set(range(1, 41))
        excluidas = sum(bool((q.get("evidence") or {}).get("hold_reason")) for q in record.get("questions", []))
        desarrollo = identificador.startswith("sup3-supuesto-")
        casos.append({
            "id": identificador, "title": titulo, "context": contexto,
            "category": "ADAMS · Desarrollo de sistemas" if desarrollo else "ADAMS · Sistemas y comunicaciones",
            **({"route": "III"} if desarrollo else {}),
            "complete": cotejado_completo,
            "partial": len(items) < 39 and not cotejado_completo,
            **({"excluded": excluidas} if cotejado_completo and excluidas else {}),
            "questions": [
                {k: v for k, v in q.items() if k != "context" or v != contexto}
                for q in sorted(items, key=lambda q: q["examOrder"])
            ],
        })
    for fichero, categoria, etiqueta in (
        ("practica-tai-2026.json", "TAI 2026", "Práctica del programa TAI 2026"),
        ("supuesto-cyl-licencias.json", "Soporte CyL", "Práctica de Soporte CyL"),
        ("practica-procesador-raid.json", "Fundamentos compartidos", "Práctica original de fundamentos"),
    ):
        fuente = recursos / fichero
        if not fuente.is_file():
            continue
        for c in load(fuente):
            items = []
            for pregunta in c["preguntas"]:
                if not options_valid(pregunta) or not key_valid(pregunta.get("c")):
                    continue
                q = {k: pregunta[k] for k in ("id", "e", "o", "c", "x", "t", "reference") if k in pregunta}
                q.update(b="casos", f=etiqueta, keyState="practica")
                items.append(q)
            if items:
                casos.append({"id": c["id"], "title": c["titulo"], "context": c["contexto"],
                              "category": categoria, "route": c["bloque"], "questions": items,
                              "links": [{"label": label, "url": url} for label, url in c.get("fuentes", [])
                                        if url.startswith("https://")]})
    archivo_guias = root / "datos" / "estudio-guia-casos.json"
    guias = load(archivo_guias) if archivo_guias.is_file() else {}
    for case in casos:
        if case["id"] in guias:
            case["guide"] = guias[case["id"]]
        route = case.get("route") or ""
        if route in {"II + III", "II + IV", "III", "IV"}:
            case["track"] = route
        elif str(case.get("category", "")).startswith("ADAMS") or case["id"].startswith("ipv4-"):
            case["track"] = "IV"
        elif route in {"Bases de datos", "Programación", "Web y servicios"}:
            case["track"] = "III"
        elif route in {"Sistemas", "Redes"} or case["id"] == "practica-raid-recuperacion":
            case["track"] = "IV"
