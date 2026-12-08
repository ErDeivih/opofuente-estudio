"""Incorpora los materiales MIT de Ismail Haddouche como colección de autor."""
from hashlib import sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from explicaciones_revision import aplicar_revision


AUTHOR = "Ismail Haddouche Rhali"
GITHUB = "https://github.com/ismailhaddouche/TAI_OEP_2026"
SNAPSHOT = Path("biblioteca/fuentes/github/ismailhaddouche__TAI_OEP_2026")
TEST = re.compile(r"^\*\*(\d+)\.\*\*\s*", re.M)
CASE = re.compile(r"^###\s+\d+\.\d+\.\s+Pregunta\s+(\d+)\s*$", re.M)
CHOICE = re.compile(r"^\s*[-*]\s+([a-dA-D])[.)]\s+(.+)$", re.M)
KEY = re.compile(r"\|\s*(\d+)\s*\|\s*([A-D])\s*(?=\|)")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
CODE = re.compile(r"^\s*```[^\n]*\n([\s\S]*?)^```\s*$", re.M)
FIGURE_TAGS = frozenset("svg g defs marker path text tspan line circle ellipse rect polygon polyline title desc style pattern linearGradient radialGradient stop clipPath mask symbol use".split())

GUIDES = (
    (("b3-t01", "b3-t03", "b2-t05"), "Separa diseño relacional, consultas y comportamiento transaccional.",
     "Anota las dependencias funcionales y calcula el cierre de una clave candidata.",
     "Calcula primero las filas que sobreviven a cada unión. Comprueba NULL, agrupación y motor SQL antes de comparar resultados."),
    (("b3-t05", "b3-t04"), "Distingue entidades, servicios, persistencia y frontera HTTP.",
     "Dibuja el recorrido desde una petición de préstamo hasta la escritura en la base de datos.",
     "Identifica qué código se ejecuta en una transacción y qué validaciones pertenecen al dominio."),
    (("b3-t05", "b3-t04"), "Separa modelo de dominio, acceso a datos y servicios en .NET.",
     "Marca dónde se construye, dónde se evalúa y dónde se materializa una consulta.",
     "Comprueba el ámbito de las dependencias y distingue el estado en memoria de los cambios persistidos."),
    (("b2-t06", "b3-t06"), "Separa el asistente documental de la explotación analítica de sus datos.",
     "Dibuja la ruta pregunta → recuperación → generación y otra ruta para los indicadores.",
     "Identifica el origen, el momento y los permisos de cada dato. Decide cómo medirías calidad y seguridad."),
    (("b3-t02", "b2-t03"), "Sigue el estado del programa y los invariantes de los datos.",
     "Prueba el algoritmo a mano con una entrada mínima y otra con valores repetidos.",
     "Separa el resultado del coste de producirlo. Distingue memoria, comparación y recorrido."),
    (("b3-t07", "b3-t06", "b3-t08"), "Relaciona el navegador, el servidor y los requisitos de accesibilidad.",
     "Dibuja el ciclo de un formulario desde el teclado hasta la validación del servidor.",
     "Indica para cada problema si pertenece al marcado, al comportamiento, a la red o a los permisos."),
    (("b3-t06", "b2-t05"), "Ubica responsabilidad, datos y comunicación de cada servicio.",
     "Separa los datos de usuario, incidencias y eventos. Decide quién es propietario de cada dato.",
     "Justifica qué operación requiere consistencia inmediata y qué operaciones admiten reintentos."),
    (("b3-t04", "b3-t09"), "Identifica responsabilidades y dependencias antes de nombrar un patrón.",
     "Dibuja quién recibe, valida, tramita y notifica el expediente.",
     "Busca qué relación tendría que variar sin modificar las demás. Usa ese cambio para comparar patrones."),
    (("b3-t09", "b3-t08", "b1-t08"), "Separa controles preventivos, pruebas y seguimiento de incidencias.",
     "Marca las fronteras de confianza entre navegador, portal y expedientes.",
     "Distingue las comprobaciones aplicadas al código, las dependencias, la configuración y los permisos."),
    (("b3-t09", "b3-t05", "b3-t06"), "Organiza el supuesto según dominio, componentes y ciclo de entrega.",
     "Enumera los actores de la plataforma, sus operaciones y los puntos donde se valida cada cambio.",
     "Relaciona cada pregunta con su capa y con un criterio de aceptación comprobable."),
    (("b3-t01", "b3-t03", "b3-t05"), "Separa datos persistentes de operaciones y estados del expediente.",
     "Traza el recorrido de un expediente, desde el alta hasta el cambio de estado.",
     "Identifica cada regla que debe mantenerse incluso cuando dos personas acceden a la vez."),
    (("b3-t06", "b3-t08"), "Separa metadatos, contenido y mecanismos de integración.",
     "Enumera qué datos intercambian la plataforma, el gestor documental y los clientes.",
     "Comprueba el contrato de cada operación, sus fallos posibles y qué debe ocurrir al repetirla."),
    (("b3-t07", "b3-t06"), "Examina el flujo de reserva como usuario y sigue su representación en la web.",
     "Recorre un formulario de cita usando solo teclado y enumera errores recuperables.",
     "Considera semántica HTML, adaptación a pantallas y validación de disponibilidad por separado."),
    (("b3-t02", "b2-t03"), "Elige la estructura adecuada observando las operaciones que dominan el problema.",
     "Simula la cola con una solicitud nueva, una repetida y una caducada.",
     "Anota el estado tras cada iteración y compara el coste según el tamaño de entrada."),
    (("b3-t09", "b3-t04"), "Identifica qué decisión se toma en cada fase del ciclo de vida.",
     "Relaciona un requisito con su diseño, su prueba y el criterio de aceptación.",
     "Distingue la gestión del cambio, el control de versiones y la validación del comportamiento."),
)

REVIEWED = {
    "b2-t06": {
        1: "NIST AI RMF organiza la gestión del riesgo en cuatro funciones. Govern define las responsabilidades, Map describe el contexto, Measure evalúa los riesgos y Manage prioriza y trata los hallazgos. No confundas estas funciones con el ciclo de ciberseguridad de NIST.",
        2: "El texto aporta sus propias etiquetas. En la predicción del siguiente token, la secuencia suministra tanto la entrada como el token objetivo. Por eso se habla de aprendizaje autosupervisado.",
        3: "Las solicitudes ya tienen categorías conocidas. Aprender a asignar una categoría discreta a una solicitud nueva es clasificación supervisada. La regresión estimaría un valor numérico.",
        4: "Fine-tuning significa ajustar un modelo mediante entrenamiento adicional. Cambia parámetros entrenables, que pueden ser solo los de un adaptador. Añadir un documento al prompt modifica el contexto de la inferencia.",
        5: "Entrenamiento sirve para ajustar parámetros, validación para elegir hiperparámetros y prueba para estimar la generalización final. Reutilizar la prueba para seleccionar el modelo sesga la estimación.",
    },
    "caso-01": {
        1: "El optimizador estima el coste de órdenes de unión y accesos alternativos. El catálogo aporta estadísticas y el gestor de búferes ayuda a acceder a páginas, pero el optimizador selecciona el plan.",
        2: "OLTP significa procesamiento de transacciones en línea. Las altas individuales y las actualizaciones breves de stock encajan en OLTP. Una consulta que consolida varios años de ventas para descubrir tendencias encajaría en OLAP.",
        3: "Flyway registra qué migraciones de esquema se han aplicado y permite ejecutar las pendientes en orden. Una consola SQL permite ejecutar instrucciones, pero no sustituye ese historial de migraciones.",
        4: "Con pedido_id se obtiene la unidad y su nombre. Con producto_id se obtienen el nombre y el precio del producto. Solo al juntar pedido_id y producto_id se determina la cantidad. La pareja cierra todos los atributos y ninguno sobra.",
        5: "Una relación en primera forma normal incumple la segunda si un atributo no primo depende de parte de una clave candidata compuesta. Aquí producto_nombre y precio dependen solo de producto_id.",
    },
    "caso-02": {
        18: "En R1, si servicio.buscar(id) devuelve null, se ejecuta la rama Response.Status.NOT_FOUND y se construye una respuesta HTTP 404. La respuesta 200 solo se construye cuando el préstamo existe y se puede convertir en un DTO (objeto de transferencia de datos).",
        19: "La anotación @RolesAllowed(\"GESTOR\") exige que el llamante tenga ese rol. La identidad está autenticada, pero CONSULTA no satisface la autorización, así que el contenedor deniega la invocación antes de que confirmar ejecute el cuerpo.",
    },
    "caso-06": {
        12: "El espacio de nombres por defecto de X1 se aplica a los elementos tramites y tramite. En XPath 1.0, los nombres sin prefijo de una expresión buscan elementos sin espacio de nombres. Para obtener los tres trámites hay que asociar un prefijo a urn:ejemplo:tramites y usarlo en ambos pasos.",
        14: "X3 aplica una ordenación numérica ascendente con xsl:sort. Los valores de prioridad son 10 para R1, 2 para R2 y 5 para R3, de modo que el orden es R2, R3 y R1. Una ordenación textual trataría 10 como una cadena que empieza por 1 y daría otro resultado.",
    },
    "caso-12": {
        12: "La ruta /catalogo/documento/version selecciona las dos versiones del primer documento y la versión del segundo. count() cuenta los elementos seleccionados: 2 + 1 = 3. No cuenta documentos ni suma el atributo numero.",
        14: "X2 crea un elemento titulos y recorre /catalogo/documento en el orden de X1. En cada iteración añade un titulo con el texto del hijo titulo. El resultado contiene dos elementos, con Manual primero e Informe anual después.",
    },
    "caso-13": {
        2: "Un formulario GET envía los controles por su atributo name. El campo de búsqueda tiene name=q y el select tiene name=modalidad. La etiqueta visible Online corresponde al valor online, por lo que se envían q=red y modalidad=online.",
        4: "Con content-box, width solo representa el contenido. A 240 px se suman 10 px de relleno y 2 px de borde en cada lado: 240 + 2 × (10 + 2) = 264 px. El margen exterior de 8 px por lado se excluye expresamente.",
    },
}


def import_collection(root, out, chunk, atomic_write, signature, normalize, questions, existing_cases, revisions=None):
    source = root / SNAPSHOT
    if not (source / "REVISION.txt").is_file():
        return {}, [], [], {}
    revision = (source / "REVISION.txt").read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Identificador de revisión inválido para los materiales de Haddouche.")
    license_text = (source / "LICENSE").read_text(encoding="utf-8")
    links = f"{GITHUB}/blob/{revision}"
    figures = set()
    reviewed_path = root / "datos/fondo/aportes/haddouche-explicaciones.json"
    editorial = json.loads(reviewed_path.read_text(encoding="utf-8")) if reviewed_path.is_file() else {}
    seen = {}
    for block in questions.values():
        for row in block:
            key = signature(row)
            previous = seen.get(key)
            if not previous or (type(row.get("c")) is int and type(previous.get("c")) is not int) or \
                    (row.get("proof") == "oficial" and previous.get("proof") != "oficial"):
                seen[key] = row
    report = {"revision": revision, "repo": GITHUB, "temas": {}, "supuestos": {},
              "ficheros_originales": sum(p.is_file() for p in source.rglob("*")), "duplicadas": [],
              "discrepancias": [], "claves_de_autor_recuperadas": []}

    def diagram(match, origin):
        label, relative = match.groups()
        asset = (origin.parent / relative).resolve()
        if not asset.is_relative_to(source.resolve()) or not asset.is_file() or asset.suffix not in (".svg", ".webp"):
            return ""
        data = asset.read_bytes()
        if asset.suffix == ".svg":
            parsed = ET.fromstring(data)
            local_name = lambda tag: tag.rpartition("}")[2]
            for node in parsed.iter():
                if local_name(node.tag) not in FIGURE_TAGS:
                    return ""
                if local_name(node.tag) == "style" and re.search(r"@import|url\(\s*[^#]", node.text or "", re.I):
                    return ""
                for attr, value in node.attrib.items():
                    key = local_name(attr).lower()
                    if key.startswith("on") or (key in ("href", "src") and not value.startswith("#")):
                        return ""
                    if re.search(r"javascript:|url\(\s*[^#]", value, re.I):
                        return ""
        key = f"haddouche-{sha256(data).hexdigest()[:16]}{asset.suffix}"
        atomic_write(out / "figuras" / key, data)
        figures.add(key)
        return f"![{label or 'Diagrama del material'}](figuras/{key})"

    def material(text, origin):
        return IMAGE.sub(lambda match: diagram(match, origin), text)

    def parse(text, marker, keys, id, topic, origin, solution):
        matches = list(marker.finditer(text))
        correct = {int(number): "ABCD".index(letter) for number, letter in KEY.findall(keys)}
        if not matches or list(map(lambda match: int(match[1]), matches)) != sorted(correct):
            raise ValueError(f"No coinciden preguntas y solucionario en {origin.name}")
        result = []
        for i, match in enumerate(matches):
            number = int(match[1])
            body = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
            options = list(CHOICE.finditer(body))
            if [option[1].lower() for option in options] != list("abcd"):
                raise ValueError(f"Opciones mal formadas en {origin.name}, pregunta {number}")
            question = body[:options[0].start()].strip()
            code = CODE.findall(question)
            question = CODE.sub("", question)
            img = IMAGE.findall(question)
            picture = "\n\n".join(diagram(image, origin) for image in IMAGE.finditer(question))
            item = {"id": f"haddouche-{id}-{number:03d}", "e": IMAGE.sub("", question).strip(),
                    "o": [option[2].strip() for option in options], "c": correct[number],
                    "b": topic.split("-")[0], "t": topic, "theory": topic, "f": AUTHOR,
                    "sourceUrl": f"{links}/{origin.relative_to(source).as_posix()}",
                    "keyUrl": solution, "keyState": "fuente", "proof": "fuente", "collectionAuthor": "haddouche"}
            if marker is CASE:
                item["examOrder"] = number
            stored = editorial.get(item["id"]) or {}
            evidence = sha256(json.dumps([item["e"], item["o"], item["c"]], ensure_ascii=False).encode()).hexdigest()
            explanation = REVIEWED.get(id, {}).get(number) or (stored.get("x") if stored.get("evidence") == evidence else None)
            if explanation:
                item["x"] = explanation
            if code:
                item["code"] = "\n\n".join(code).strip()
            if img and picture:
                item["context"] = picture
            result.append(item)
        return result

    topics = {}
    for notes in sorted((source / "apuntes").glob("bloque-*/tema-*.md")):
        block = int(notes.parent.name.split("-")[1])
        theme = int(notes.stem.split("-")[1])
        code = f"b{block}-t{theme:02d}"
        test = source / f"apuntes/tests/bloque-{block:02d}-tema-{theme:02d}.md"
        title, _, rest = notes.read_text(encoding="utf-8").partition("\n")
        solution = f"{links}/{test.relative_to(source).as_posix()}#2-solucionario"
        stem, sep, keys = test.read_text(encoding="utf-8").partition("## 2. Solucionario")
        items = parse(stem, TEST, keys, code, code, test, solution)
        fresh = []
        for question in items:
            key = signature(question)
            previous = seen.get(key)
            if previous:
                if type(previous.get("c")) is int:
                    same = normalize(question["o"][question["c"]]) == normalize(previous["o"][previous["c"]])
                    report["duplicadas" if same else "discrepancias"].append([question["id"], previous["id"]])
                    continue
                report["claves_de_autor_recuperadas"].append([question["id"], previous["id"]])
            seen[key] = question
            aplicar_revision(question, revisions or {})
            fresh.append(question)
        summary = source / f"apuntes/resumenes/bloque-{block:02d}/tema-{theme:02d}.json"
        cards = json.loads(summary.read_text(encoding="utf-8"))["pages"]
        payload = {"title": title.removeprefix("# "), "notes": material(rest.lstrip(), notes), "cards": cards, "rows": fresh,
                   "source": f"{links}/{notes.relative_to(source).as_posix()}", "author": AUTHOR, "license": license_text}
        name = chunk(f"haddouche-{code}", payload)
        topics[code] = {"file": name, "count": len(fresh)}
        questions[f"b{block}"].extend(fresh)
        report["temas"][code] = {"test": len(items), "publicadas": len(fresh),
                               "explicadas": sum(bool(row.get("x")) for row in fresh), "fichas": len(cards), "archivo": name}

    cases = []
    originals = {case["id"]: case for case in existing_cases}
    for path in sorted((source / "apuntes/practico").glob("supuesto-*-enunciado.md")):
        number = int(path.name.split("-")[1])
        subject, objective, first_step, second_step = GUIDES[number - 1]
        doc = path.read_text(encoding="utf-8")
        title = re.sub(r"^# Supuesto \d+\.\s*", "", doc.splitlines()[0])
        context, _, test = doc.split("## 1. Enunciado", 1)[1].partition("## 2. Cuestionario")
        key_path = path.with_name(path.name.replace("-enunciado", "-solucion"))
        key_url = f"{links}/{key_path.relative_to(source).as_posix()}"
        rows = parse(test, CASE, key_path.read_text(encoding="utf-8"), f"caso-{number:02d}", subject[0], path, key_url)
        snippets = [row.get("code") for row in rows]
        for row in rows:
            refs = {int(n) for n in re.findall(r"\bpregunta\s+(\d+)\b", row["e"], re.I)}
            related = [snippets[n - 1] for n in sorted(refs) if 0 < n <= len(rows) and snippets[n - 1]]
            if related:
                row["code"] = "\n\n".join(dict.fromkeys(filter(None, (*related, row.get("code")))))
        case_id = f"haddouche-caso-{number:02d}"
        edition = {"id": case_id, "title": title, "category": "TAI 2026",
                      "track": "II + III", "caseSource": f"Práctica de autor · {AUTHOR}", "context": material(context.strip(), path),
                      "guide": {"objective": objective, "steps": [first_step], "task": second_step, "topics": subject},
                      "questions": rows, "links": [{"label": "Enunciado de autor", "url": rows[0]["sourceUrl"]},
                                                   {"label": "Clave del autor", "url": key_url}]}
        base = originals.get(f"telegram-tai-2026-caso-{number:02d}-enunciado")
        if base:
            existing = {signature(row): row for row in base["questions"]}
            for row in rows:
                previous = existing.get(signature(row))
                if previous and type(previous.get("c")) is int and \
                        normalize(previous["o"][previous["c"]]) == normalize(row["o"][row["c"]]):
                    if not row.get("x") and previous.get("x"):
                        row["x"] = previous["x"]
                    for field in ("t", "theory", "pdfSection", "reference"):
                        if previous.get(field):
                            row[field] = previous[field]
                    by_text = {normalize(option): option for option in row["o"]}
                    previous_order = [normalize(option) for option in previous["o"]]
                    if len(by_text) == len(row["o"]) and len(set(previous_order)) == len(previous_order):
                        row["previousChoices"] = [previous_order.index(normalize(option)) for option in row["o"]]
                        row["o"] = [by_text[key] for key in previous_order]
                        row["c"] = previous["c"]
                    row["previousId"] = row["id"]
                    row["id"] = previous["id"]
            base.update({key: edition[key] for key in ("title", "context", "guide", "questions")}, previousCaseId=case_id)
            base["links"] = [*base.get("links", ()), *edition["links"]]
        else:
            cases.append(edition)
        for row in rows:
            aplicar_revision(row, revisions or {}, edition["context"])
        report["supuestos"][case_id] = {"preguntas": len(rows), "explicadas": sum(bool(row.get("x")) for row in rows),
                                        "caso_existente": base["id"] if base else None}
    report["figuras_publicadas"] = len(figures)
    return {"topics": topics, "author": AUTHOR, "url": GITHUB, "license": license_text}, cases, sorted(figures), report
