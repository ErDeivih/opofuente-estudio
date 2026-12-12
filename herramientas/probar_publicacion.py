# -*- coding: utf-8 -*-
"""Comprueba la publicación de estudio: índice, fragmentos, exámenes, figuras y claves."""
import json, os, re, sys, glob, collections
import pymupdf

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "app", "estudio-datos")
INDEX = os.path.join(OUT, "indice.json")
problems = []
warnings = []

def fail(where, detail):
    problems.append([where, detail])

index = json.load(open(INDEX, encoding="utf-8"))
blocks = {b["id"]: b for b in index["blocks"]}
rows = {}
for bid, block in blocks.items():
    path = os.path.join(OUT, block["file"])
    if not os.path.exists(path):
        fail("indice", "falta el fragmento " + block["file"])
        continue
    rows[bid] = json.load(open(path, encoding="utf-8"))

# 1. Unicidad de identificadores
ids = collections.Counter(q["id"] for qs in rows.values() for q in qs)
dupes = [k for k, v in ids.items() if v > 1]
if dupes:
    fail("ids", "duplicados: %s" % dupes[:5])

# 2. Estructura de cada pregunta publicada
for bid, qs in rows.items():
    for q in qs:
        if not isinstance(q.get("e"), str) or not q["e"].strip():
            fail(bid, "enunciado vacío en %s" % q.get("id"))
        if not isinstance(q.get("o"), list) or len(q["o"]) not in (3, 4):
            fail(bid, "opciones inválidas en %s" % q.get("id"))
        if "c" in q and not (isinstance(q["c"], int) and 0 <= q["c"] <= 3):
            fail(bid, "clave fuera de rango en %s" % q.get("id"))
        elif "c" in q and isinstance(q.get("o"), list) and q["c"] >= len(q["o"]):
            fail(bid, "clave sin opción en %s" % q.get("id"))
        if re.fullmatch(r"adams-cuestionarios-b[1-4]-t\d{1,2}-\d+", q["id"]) and q.get("t"):
            if bid != q["t"].split("-", 1)[0] or q.get("b") != bid:
                fail("bloques ADAMS", f"{q['id']} debe estar disponible en TAI por su tema")

historical = {q["id"]: q for qs in rows.values() for q in qs if q["id"] in {
    "c1-00116", "c1-00252", "c1-00319", "c1-00328", "c1-00333", "c1-00349"
}}
for qid, correct, topic in (("c1-00116", "AGP", "b2-t02"),
                            ("c1-00252", "De las disposiciones sancionadoras no favorables", "b1-t01"),
                            ("c1-00319", "IANA", "b4-t07"),
                            ("c1-00349", "Escribe en el flujo outfileptr el carácter del campo c1 del elemento i", "b3-t02")):
    row = historical.get(qid, {})
    if not row or row.get("t") != topic or not row.get("x") or row.get("keyState") != "cotejada_fuente" \
            or row["o"][row["c"]] != correct:
        fail("cotejo histórico", f"{qid} debe publicar la opción y el tema cotejados")
if {"c1-00328", "c1-00333"} & historical.keys():
    fail("cotejo histórico", "los ítems con clave incompatible no deben puntuar")

# Biblioteca oficial y acceso directo a los repasos
pdf_topics = index.get("pdfTopics") or []
pdf_programs = collections.Counter(t["program"] for t in pdf_topics)
if pdf_programs != {"tai-2026": 34, "cyl-soporte-2026": 32}:
    fail("biblioteca", f"cobertura de programas inesperada: {pdf_programs}")
for topic in pdf_topics:
    file = topic["pdf"]
    if not re.fullmatch(r"pdf/(?:tai-2026|cyl-soporte-2026)/[a-z0-9-]+\.pdf", file):
        fail("biblioteca", f"ruta de PDF inválida: {file}")
    elif not os.path.isfile(os.path.join(BASE, "biblioteca", file)):
        fail("biblioteca", f"falta el PDF: {file}")
    if not 1 <= (topic.get("quickPage") or 0) <= topic["pages"]:
        fail("biblioteca", f"página de repaso inválida: {file}")
    if not 1 <= (topic.get("overviewPage") or 0) <= topic["pages"]:
        fail("biblioteca", f"falta el marcador del esquema: {file}")
    review = topic.get("review") or {}
    if any(not isinstance(review.get(field), str) or not review[field].strip()
           for field in ("summary", "example", "exercise", "answer")):
        fail("biblioteca", f"ficha de repaso incompleta: {file}")
    sections = topic.get("sections", [])
    for section in sections:
        if not 1 <= section["page"] <= topic["pages"] or not 0 <= section["offset"] <= 1:
            fail("apartados PDF", f"referencia fuera del documento: {file} / {section['heading']}")
    priority = topic.get("priority") or {}
    if not priority.get("concepts") or any(not isinstance(priority.get(group), dict)
                                           for group in ("own", "recent", "extra")):
        fail("prioridades", f"falta evidencia publicada para {topic['id']}")
    elif any(priority["recent"][n] > priority["own"][n] for n in ("series", "preguntas")):
        fail("prioridades", f"recuentos incompatibles en {topic['id']}")
if not any(q.get("t") == "b2-t06" and q.get("x") for q in rows.get("b2", [])):
    fail("TAI 2026", "el tema de IA y BI no tiene práctica publicada")
for code, heading in (
    ("b1-t04", "Permisos por nacimiento y por duelo"),
    ("b1-t04", "Transparencia, cuentas y Agenda 2030"),
    ("b1-t07", "Reglamento europeo de inteligencia artificial"),
    ("b1-t08", "Guías CCN-STIC y aplicación del ENS"),
    ("b2-t01", "Familias de equipos y calidad de datos"),
    ("b2-t01", "Canales y ampliación de memoria"),
    ("b2-t02", "Elementos de videoconferencia"),
    ("b2-t02", "Periféricos y conexiones de examen"),
    ("b2-t03", "Recorridos que distinguen dos árboles"),
    ("b3-t01", "Diseño relacional con claves"),
    ("b3-t01", "Dependencias y formas normales"),
    ("b3-t02", "Operadores y control de flujo con ejemplos"),
    ("b3-t03", "Vaciar tablas según el motor"),
    ("b3-t03", "Qué cuenta un informe SQL"),
    ("b3-t04", "Clases, objetos y contratos"),
    ("b3-t04", "Relaciones UML y patrones GoF"),
    ("b3-t05", "Jakarta EE y .NET por capas"),
    ("b3-t06", "Capas, escalado y servicios"),
    ("b3-t07", "HTML, CSS y XML que se confunden en test"),
    ("b3-t08", "Pautas y comprobaciones de accesibilidad"),
    ("b3-t08", "Identidad y seguridad de aplicaciones"),
    ("b3-t09", "Metodologías e integración continua"),
    ("b3-t09", "Repositorios, forjas y clases de prueba"),
    ("b4-t02", "RAID 5 con disco de reserva"),
    ("b4-t03", "Qué contratas y quién lo opera en la nube"),
    ("b4-t04", "Segmentos Ethernet y dominios de difusión"),
    ("b4-t07", "Direcciones IPv4 y alcance"),
    ("cyl-e11", "Distribuir versiones en un sistema cliente-servidor"),
    ("cyl-e12", "Software base y aplicaciones del puesto"),
):
    topic = next((t for t in pdf_topics if t["id"] == code), {})
    if not any(section["heading"] == heading for section in topic.get("sections", [])):
        fail("TAI 2026", f"falta el apartado PDF {code} / {heading}")
    if not any(q.get("t") == (topic.get("studyTopic") or code) and q.get("pdfSection") == heading and q.get("x")
               for bid in (code.split("-")[0], "c1") for q in rows.get(bid, [])):
        fail("TAI 2026", f"falta práctica enlazada a {heading}")
for code, heading in (("b3-t03", "Consultas de grafos con GQL"), ("b4-t04", "Concepto y Estándar IEEE 802.1Q")):
    topic = next((t for t in pdf_topics if t["id"] == code), {})
    if not any(s["heading"] == heading for s in topic.get("sections", [])):
        fail("apartados PDF", f"no se encontró {heading} en {code}")

# La plantilla de LaTeX guarda los destinos en coordenadas PDF (origen inferior).
for code, heading, page, height in (
    ("b3-t02", "Recursividad", 13, .0741),
    ("b3-t02", "Filtrar, ordenar y extraer en Python", 6, .0741),
):
    topic = next(t for t in pdf_topics if t["id"] == code)
    section = next((s for s in topic.get("sections", []) if s["heading"] == heading), None)
    if not section or section["page"] != page or abs(section["offset"] - height) > .02:
        fail("apartados PDF", f"destino incorrecto para {code} / {heading}: {section}")

# Los ejemplos de repaso pueden mover el contenido antes de este apartado.
wifi = next(t for t in pdf_topics if t["id"] == "b4-t10")
heading = "Métodos de Acceso al Medio (Subnivel MAC)"
section = next((s for s in wifi["sections"] if s["heading"] == heading), None)
with pymupdf.open(os.path.join(BASE, "biblioteca", wifi["pdf"])) as doc:
    actual = [(i, box.y0 / page.rect.height) for i, page in enumerate(doc, 1) if i > 4
              for box in page.search_for(heading)]
    if not section or not any(i == section["page"] and abs(y - section["offset"]) < .03 for i, y in actual):
        fail("apartados PDF", f"el destino no señala el encabezado {heading}: {section}")

# 2 bis. Sin pies de página en las opciones
footer_pattern = re.compile(r"P[áa]gina\s+\d+\s+de\s+\d+", re.I)
for bid, qs in rows.items():
    for q in qs:
        for option in q.get("o") or []:
            if isinstance(option, str) and footer_pattern.search(option):
                fail("opciones", "pie de página en %s: %s" % (q.get("id"), option[-40:]))
                break

# 3. Exámenes de Castilla y León
exams = {e["id"]: e for e in index["exams"]}
expected = {"oficial-cyl-soporte-2026-06-06": (80, "definitiva"),
            "web:TSI_ejer_1_libre_jcyl_2016": (51, "fuente"),
            "web:TSI_ejer_1_promo_jcyl_2016": (53, "fuente"),
            "diputacion-leon-tai-2026-ej1": (50, "definitiva"),
            "zaragoza-ayto-tai-2026-ej2": (24, "definitiva"),
            "uah-tai-2026": (90, "definitiva")}
for exam_id, (count, state) in expected.items():
    exam = exams.get(exam_id)
    if not exam:
        fail("exámenes", "falta " + exam_id)
        continue
    if exam["count"] != count:
        fail("exámenes", "%s tiene %s preguntas y se esperaban %s" % (exam_id, exam["count"], count))
    if exam.get("keyStatus") != state:
        fail("exámenes", "%s sin estado de plantilla %s" % (exam_id, state))
if "web:C_ejer_1_libre_jcyl_2026" in exams:
    fail("exámenes", "el examen de 2026 sigue duplicado con la etiqueta antigua")
if exams.get("oficial-cyl-soporte-2026-06-06", {}).get("minutes") != 97:
    fail("exámenes", "faltan los minutos del examen de Soporte 2026")
if exams.get("oficial-cyl-soporte-2026-06-06", {}).get("denom") != 4:
    fail("exámenes", "falta la penalización de 1/4")
alcala = exams.get("uah-tai-2026", {})
if (alcala.get("minutes"), alcala.get("denom"), alcala.get("annulled")) != (110, 4, [50]):
    fail("Alcalá", "la selección debe conservar el tiempo, la penalización y la anulación")
alcala_rows = {q["examOrder"]: q for q in rows.get("c1", []) if q.get("exam") == "uah-tai-2026"}
alcala_excluded = {3, 9, 19, 21, 25, 27, 35, 50, 51, 57, 105}
if set(alcala_rows) != (set(range(1, 62)) | set(range(67, 107))) - alcala_excluded:
    fail("Alcalá", "la selección debe conservar las posiciones originales y activar solo la reserva 61")
if alcala_rows.get(61, {}).get("c") != 2 or any(not q.get("x") for q in alcala_rows.values()):
    fail("Alcalá", "faltan explicaciones o se ha movido la clave C de la reserva 61")
pdf_codes = {code for topic in pdf_topics for code in (topic["id"], topic.get("studyTopic")) if code}
if any(q.get("t") not in pdf_codes and q.get("theory") not in pdf_codes for q in alcala_rows.values()):
    fail("Alcalá", "cada pregunta adaptada debe abrir un tema de la biblioteca")

zaragoza_uni_id = "web:C_ejer_1_libre_UZA_2024"
zaragoza_uni = [q for q in rows.get("c1", []) if q.get("exam") == zaragoza_uni_id]
if len(zaragoza_uni) != 73 or {q.get("examOrder") for q in zaragoza_uni} != set(range(1, 76)) - {44, 57}:
    fail("Universidad de Zaragoza", "falta conservar las 73 posiciones cotejadas del cuadernillo")
if any(not q.get("x") or q.get("keyState") != "cotejada_fuente" for q in zaragoza_uni):
    fail("Universidad de Zaragoza", "faltan explicaciones o el estado de la clave firmada")
if not any(q.get("examOrder") == 56 and q.get("c") == 2 and q.get("t") == "b4-t04"
           and q.get("pdfSection") == "VLAN, árbol de expansión y agregación" for q in zaragoza_uni):
    fail("Universidad de Zaragoza", "falta la pregunta recuperada de VLAN con su apartado PDF")

cartagena = exams.get("cartagena-c1-2026-ej3", {})
cartagena_items = sorted((q for q in rows.get("c1", []) if q.get("exam") == "cartagena-c1-2026-ej3"),
                         key=lambda q: q["examOrder"])
if (cartagena.get("count"), cartagena.get("minutes"), cartagena.get("denom")) != (25, 60, 2):
    fail("Cartagena", "el tercer ejercicio debe conservar 25 preguntas, 60 minutos y −1/2 por fallo")
if [q["examOrder"] for q in cartagena_items] != list(range(1, 26)) or \
        "".join(chr(65 + q["c"]) for q in cartagena_items) != "BBADCACBDADABDADCCBCBACDC":
    fail("Cartagena", "las claves deben coincidir con la página 5 del anexo firmado")

for exercise, excluded_order, last_order, option_count, expected_key in (
    (1, 69, 71, 3, "ACBAB BCCCC BCACC BBCAC BCBAA CACCC ACBAC BACBB ABCCA CCBCA CCCBC ACACC BACCC ABCAA A"),
    (2, 58, 70, 4, "AAACA BBAAC BDBBA ABCAB DBDDC DCBBA DDBAD DDACB ACBDD BCCCB BBDBB BABAC CCCBD DCDDA"),
):
    exam_id = f"cartagena-c1-2026-ej{exercise}"
    exam = exams.get(exam_id, {})
    published = sorted((q for q in rows.get("c1", []) if q.get("exam") == exam_id),
                       key=lambda q: q["examOrder"])
    expected_orders = sorted(set(range(1, last_order + 1)) - {excluded_order})
    key_by_order = dict(enumerate(expected_key.replace(" ", ""), 1))
    if (exam.get("count"), exam.get("minutes"), exam.get("denom")) != (len(expected_orders), 90, 3):
        fail("Cartagena", f"ejercicio {exercise}: duración, penalización o número de preguntas incorrecto")
    if [q.get("examOrder") for q in published] != expected_orders:
        fail("Cartagena", f"ejercicio {exercise}: no conserva la numeración ni las exclusiones")
    if any(len(q["o"]) != option_count or key_by_order.get(q["examOrder"]) != chr(65 + q.get("c", -1))
           or not q.get("x") for q in published):
        fail("Cartagena", f"ejercicio {exercise}: falta cotejo de clave, alternativas o explicación")
    for q in published:
        if q.get("pdfSection") and not any(q.get("t") == t.get("studyTopic") and
                                           any(q["pdfSection"] == s["heading"] for s in t["sections"])
                                           for t in pdf_topics):
            fail("Cartagena", f"destino del PDF inválido en {q['id']}")

alicante_id = "ua-c11-25-2026-ej1"
alicante_test = exams.get(alicante_id, {})
alicante_items = {q["examOrder"]: q for q in rows.get("c1", []) if q.get("exam") == alicante_id}
alicante_order = set(range(1, 81)) - {29, 42}
if (alicante_test.get("count"), alicante_test.get("minutes"), alicante_test.get("denom")) != (78, 90, 3) or \
        set(alicante_items) != alicante_order:
    fail("Alicante", "el ejercicio C11/25 no conserva la selección, tiempo o penalización")
alicante_key = "ABBCD DACBA CDCBA BBBCC DDBBD BCBBA CBDBA DBCBC BABCA DDABC DBBCD CCDBB ADCAC ACBAD CBAAB DAACD"
if any(q.get("c") != "ABCD".index(alicante_key.replace(" ", "")[n - 1]) or
       not q.get("x") or len(q["o"]) != 4 or q.get("keyState") != "cotejada_fuente"
       for n, q in alicante_items.items()):
    fail("Alicante", "faltan explicaciones o no coinciden las marcas de la plantilla C11/25")
if {n for n, q in alicante_items.items() if q.get("outsideProgram")} != {2, 6, 8, 9, 10, 11, 12, 41}:
    fail("Alicante", "la selección general incluye preguntas del programa universitario")

# Una importación antigua del modelo A incluía anuladas y reservas mezcladas con los supuestos.
for legacy in ("web:TAI_A_ejer_1_libre_jcyl_2026", "web:TAI_B_ejer_1_libre_jcyl_2026"):
    if legacy in exams:
        fail("TAI", "el cuadernillo ordinario sigue duplicado con su etiqueta antigua")
for exam_id, orders_in_exam in (
    ("tai-age-2025-modelo-a", set(range(1, 82)) - {20}),
    ("tai-age-2025-modelo-b", set(range(1, 82)) - {17}),
    ("acid-tai-li-2025-ext", set(range(1, 81))),
):
    items = [q for qs in rows.values() for q in qs if q.get("exam") == exam_id]
    if len(items) != 80 or {q["examOrder"] for q in items} != orders_in_exam:
        fail("TAI", f"{exam_id} no conserva el orden puntuable de la definitiva")
    if any(not q.get("x") or q.get("keyStatus") != "definitiva" for q in items):
        fail("TAI", f"{exam_id} contiene una pregunta sin explicación o sin plantilla definitiva")
if exams.get("sacyl-informatica-2025", {}).get("denom") != 0:
    fail("Sacyl", "su selección debe conservar la corrección sin penalización")

for model, annulled in (("a", {22, 51, 70}), ("b", {21, 51, 71})):
    exam_id = f"tai-li-2024-modelo-{model}"
    published = {q["examOrder"]: q for qs in rows.values() for q in qs if q.get("exam") == exam_id}
    if set(published) != set(range(1, 84)) - annulled:
        fail("TAI 2024", f"{exam_id}: falta numeración o se publicó una pregunta anulada")
    if any(q["keyState"] != "definitiva" or not q.get("x") for q in published.values()):
        fail("TAI 2024", f"{exam_id}: faltan explicaciones o claves definitivas")
    if [published.get(n, {}).get("c") for n in (81, 82, 83)] != [2, 0, 0]:
        fail("TAI 2024", f"{exam_id}: claves de reserva desplazadas")

# 4. Preguntas de Soporte 2026 con explicación y tema
cyl = {q["id"]: q for q in rows.get("cyl", [])}
soporte = [q for q in cyl.values() if q.get("exam") == "oficial-cyl-soporte-2026-06-06"]
if len(soporte) != 80:
    fail("cyl", "preguntas del examen de 2026: %s" % len(soporte))
sin_explicacion = [q["id"] for q in soporte if not q.get("x")]
if sin_explicacion:
    fail("cyl", "sin explicación: %s" % sin_explicacion[:5])
sin_tema = [q["id"] for q in soporte if not q.get("t")]
if sin_tema:
    fail("cyl", "sin tema: %s" % sin_tema[:5])
if not all(q.get("keyStatus") == "definitiva" for q in soporte):
    fail("cyl", "las preguntas no llevan keyStatus definitiva")
orders = sorted(q.get("examOrder") for q in soporte)
if orders != [n for n in range(1, 82) if n != 8]:
    fail("cyl", "orden de examen inesperado: %s" % orders[:5])
annulled = [q for q in soporte if q.get("id") == "cyl-soporte-2026-1-008"]
if annulled:
    fail("cyl", "la pregunta 8 anulada sigue publicada")

# 5. Pregunta ISO/IEC 39075 con GQL, GraphQL y SQL/PGQ
gql = [q for qs in rows.values() for q in qs if "39075" in q.get("e", "")]
if len(gql) != 1:
    fail("gql", "preguntas con 39075: %s" % len(gql))
else:
    text = gql[0].get("x") or ""
    for token in ("GQL", "GraphQL", "PGQ"):
        if token not in text:
            fail("gql", "la explicación no menciona " + token)

# 6. Conceptos compatibles en Servicios web
eligible_for_study = sum("c" in q and q.get("keyState") != "sin_verificar" and not q.get("outsideProgram")
                         for qs in rows.values() for q in qs)
if sum(row[5] for row in index["studyIndex"]) != eligible_for_study:
    fail("tests", "el índice debe excluir las claves sin verificar y el material fuera del programa")
pdf_by_id = {key: t for t in pdf_topics for key in (t["id"], t["studyTopic"])}
for bank_rows in rows.values():
    for q in bank_rows:
        hint = q.get("pdfHint")
        if not hint:
            continue
        topic = next((pdf_by_id[key] for key in (q.get("pdfTopic"), q.get("t"), q.get("theory")) if key in pdf_by_id), None)
        if not topic or topic["id"] != hint["topic"] or not 1 <= hint["page"] <= topic["pages"]:
            fail("PDF", f"página sugerida inválida para {q['id']}")
tag_ids = set()
for row in index["studyIndex"]:
    if row[1] == "b3-t06":
        tag_ids.update(row[2])
allow = {"rest", "soap", "uddi", "graphql", "power-apps"}
if "b3-t06" not in {t["id"] for t in index["topics"]}:
    fail("temas", "falta el tema Servicios web")
tag_topics = index.get("tagTopics") or {}
offered = set()
for tag in tag_ids:
    assigned = tag_topics.get(tag, "")
    if not assigned or assigned == "b3-t06":
        offered.add(tag)
incompatible = sorted(t for t in offered if t not in allow)
if incompatible:
    fail("temas", "conceptos incompatibles ofrecidos en Servicios web: %s" % incompatible)
cross = sorted(t for t in tag_ids if t not in offered)
if cross:
    warnings.append(["temas", "conceptos de otros temas presentes en b3-t06 (el filtro de la app los excluye): %s" % cross])

# 7. Figuras publicadas
figures = index.get("figureFiles") or []
if not figures:
    fail("figuras", "el índice no declara figuras")
for name in figures:
    path = os.path.join(OUT, "figuras", name)
    if not os.path.exists(path) or os.path.getsize(path) < 1000:
        fail("figuras", "figura ausente o vacía: " + name)
counts = index.get("materialCounts") or {}
if not any(v.get("figures") for v in counts.values()):
    fail("figuras", "ningún tema declara figuras")

# 8. Material del tema y casos
for key in ("theoryFile", "caseFile"):
    path = os.path.join(OUT, index[key])
    if not os.path.exists(path):
        fail("índice", "falta %s" % key)
case12 = next((case for case in index.get("cases") or [] if case["id"] == "sup4-supuesto-12"), None)
if not case12:
    fail("casos", "falta el supuesto 12 de Sistemas")
elif case12["count"] < 30 or case12["count"] != case12["gradable"]:
    fail("casos", "el supuesto 12 tiene %s preguntas y %s corregibles" % (case12["count"], case12["gradable"]))
else:
    case_rows = json.load(open(os.path.join(OUT, index["caseFile"]), encoding="utf-8"))
    sup12 = next((case for case in case_rows if case["id"] == "sup4-supuesto-12"), None)
    if not sup12 or len(sup12["context"]) < 300:
        fail("casos", "el supuesto 12 no publica su contexto")
    elif any(not (q.get("x") or "").strip() for q in sup12["questions"]):
        fail("casos", "el supuesto 12 tiene preguntas sin explicación")
    if any(case["id"] == "sup-foto-12" for case in index.get("cases") or []):
        fail("casos", "sup-foto-12 debe quedar sustituido por el supuesto completo sup4-supuesto-12")

if len(index.get("cases") or []) < 5:
    fail("casos", "se esperaban al menos cinco supuestos publicados")

case_path = os.path.join(OUT, index["caseFile"])
if os.path.isfile(case_path):
    with open(case_path, encoding="utf-8") as source:
        practice_cases = json.load(source)
    zaragoza = [q for q in rows.get("c1", []) if q.get("exam") == "zaragoza-ayto-tai-2026-ej2"]
    if sorted(q["examOrder"] for q in zaragoza) != [n for n in range(1, 26) if n != 19]:
        fail("Zaragoza", "el práctico debe respetar la anulación de la pregunta 19")
    if (sum(c["id"].startswith("zaragoza-ayto-tai-2026-ej2-") for c in practice_cases) != 5
            or any(q.get("c") is not None and not q.get("x") for c in practice_cases for q in c["questions"])):
        fail("casos", "faltan guías o explicaciones en los casos corregibles")
    direct_topics = {q.get("t") for group in rows.values() for q in group if "c" in q and q.get("x")}
    direct_topics |= {q.get("t") for case in practice_cases for q in case["questions"]
                      if q.get("b") == "casos" and "c" in q and q.get("x")}
    for topic in pdf_topics:
        if not {topic["id"], topic["studyTopic"]} & direct_topics:
            fail("biblioteca", f"tema sin práctica explicada: {topic['id']}")

# 9. Recuentos coherentes
glossary = index.get("glossary") or []
if not glossary or any(not isinstance(item, list) or len(item) < 3
                       or not all(isinstance(value, str) and value.strip() for value in item[:3])
                       for item in glossary):
    fail("glosario", "faltan definiciones completas en el índice de estudio")
open_path = os.path.join(OUT, index.get("openFile") or "")
if os.path.isfile(open_path):
    with open(open_path, encoding="utf-8") as source:
        open_cases = json.load(source)
    cyl_case = next((c for c in open_cases if c["id"] == "abierto-soporte-2026-ej2"), None)
    if not cyl_case or len(cyl_case["questions"]) != 10 or any(not q.get("solution") for q in cyl_case["questions"]):
        fail("práctica escrita", "los diez ejercicios de Soporte CyL 2026 deben tener solución orientativa")
    for case in open_cases:
        if case["id"] not in {"abierto-ua-infra-seguridad-c11-25-ej2", "abierto-ua-infra-seguridad-c11-25-ej3"}:
            continue
        for row in case["questions"]:
            topic = next((t for t in pdf_topics if t["id"] == row["topic"]), {})
            if not any(s["heading"] == row.get("pdfSection") for s in topic.get("sections", [])):
                fail("Alicante", f"falta el apartado PDF de {case['id']}, pregunta {row['number']}")
        if case["id"].endswith("ej2") and "192.168.10.224/30" not in case["questions"][0]["solution"]:
            fail("Alicante", "falta la dirección de red corregida en el apartado VLSM")
else:
    fail("práctica escrita", "falta el material en la publicación")

counts = index["counts"]
total = sum(len(qs) for qs in rows.values())
if total != counts["estructura_valida"]:
    fail("recuentos", "suma de fragmentos %s != %s" % (total, counts["estructura_valida"]))
with_key = sum(1 for qs in rows.values() for q in qs if "c" in q)
if with_key != counts["con_clave"]:
    fail("recuentos", "con clave %s != %s" % (with_key, counts["con_clave"]))

# 10. Temario cotejado: figuras por tema, pendientes y fuentes sin rutas locales
for topic, expected in (("b3-t01", 2), ("b4-t01", 3), ("b4-t07", 2)):
    block = topic.split("-")[0]
    file_name = (index.get("materialFiles") or {}).get(block)
    if not file_name:
        fail("temario", "sin material para el bloque " + block)
        continue
    raw = open(os.path.join(OUT, file_name), encoding="utf-8").read()
    materials = json.loads(raw)
    entry = materials.get(topic) or {}
    figures_of_topic = entry.get("figures") or []
    if len(figures_of_topic) != expected:
        fail("temario", "%s publica %s figuras (esperadas %s)" % (topic, len(figures_of_topic), expected))
    for figure in figures_of_topic:
        if figure.get("src") and not os.path.exists(os.path.join(OUT, figure["src"])):
            fail("temario", "%s: falta la figura %s" % (topic, figure["src"]))
        if not figure.get("src") and not (figure.get("text") or "").strip():
            fail("temario", "%s: figura de texto vacía" % topic)
        if not (figure.get("pie") or "").strip():
            fail("temario", "%s: figura sin pie" % topic)
    if topic == "b4-t07" and not any(figure.get("text") for figure in figures_of_topic):
        fail("temario", "b4-t07 no publica la tabla OSI como figura de texto")
    if topic == "b4-t01" and not any(figure.get("text") for figure in figures_of_topic):
        fail("temario", "b4-t01 no publica su tabla de funciones como figura de texto")
    if "pending" not in entry:
        fail("temario", "%s no publica el campo pendientes" % topic)
    elif not entry.get("pending"):
        warnings.append(["temario", "%s ya no tiene pendientes en esta instantánea" % topic])
    if len(entry.get("sourcesDetail") or []) < 3:
        fail("temario", "%s no publica sus fuentes" % topic)
    if re.search(r"(?:[A-Za-z]:[\/](?:Armadanzas|Users|escaneo))", raw):
        fail("temario", "%s publica rutas locales de origen" % topic)

# 11. Temario candidato: texto en revisión, caso práctico y páginas dudosas
import glob as _glob
ficha_topics = []
for _path in _glob.glob(os.path.join(BASE, "datos", "fondo", "aportes", "temario", "*.json")):
    _row = json.load(open(_path, encoding="utf-8"))
    if _row.get("topic"):
        ficha_topics.append(_row["topic"])
_materials = {}
for _block in ("b1", "b2", "b3", "b4"):
    _name = (index.get("materialFiles") or {}).get(_block)
    if _name:
        _materials[_block] = json.load(open(os.path.join(OUT, _name), encoding="utf-8"))
missing = [topic for topic in ficha_topics if not ((_materials.get(topic.split("-")[0]) or {}).get(topic) or {}).get("long")]
if missing:
    fail("temario", "fichas sin texto publicado: %s" % missing[:5])
_candidates = [(topic, entry) for material in _materials.values() for topic, entry in material.items()
              if isinstance(entry, dict) and entry.get("reviewed") is False]
if _candidates:
    _topic, _candidate = next(((topic, entry) for topic, entry in _candidates if entry.get("hasCase")), _candidates[0])
    if (_candidate.get("long") or {}).get("review") is not True:
        fail("temario", "%s no se publica como texto en revisión" % _topic)
    if not _candidate.get("hasCase"):
        warnings.append(["temario", "la candidata %s no trae caso práctico" % _topic])
    if ((_candidate.get("suspectPages") or {}).get("count") or 0) < 1:
        warnings.append(["temario", "%s no publica páginas dudosas" % _topic])
else:
    warnings.append(["temario", "no hay fichas candidatas en esta instantánea"])

# 12. Convocatorias de tres opciones (promoción interna CyL 2025 y TAI AGE modelo B)
for exam_id, expected, options_expected in (("cyl-soporte-2025-promo-ej1", 60, 3),
                                          ("cyl-soporte-2025-promo-ej2", 30, 3),
                                          ("tai-age-2025-modelo-b", 80, 4),
                                          ("tai-age-2025-modelo-b-supuestos", 40, 4),
                                          ("cyl-soporte-2022-02-05", 80, 4),
                                          ("vit-te8-2022", 50, 4),
                                          ("vit-te9-2022", 50, 4),
                                          ("diputacion-leon-tai-2026-ej1", 50, 4),
                                          ("xunta-c1-2009-promo", 58, 4),
                                          ("diputacion-guadalajara-tai-2024", 47, 4),  # sin la 28, retirada por el tercer voto
                                          ("aragon-ejecutivos-informatica-2018-ej1", 63, 4),
                                          ("cyl-soporte-2007-solucionario", 14, 4),
                                          ("cyl-soporte-2009-solucionario", 14, 4),
                                          ("xunta-c1-2009-libre-2", 32, 4),
                                          ("diputacion-zaragoza-tai-2026", 60, 4),
                                          ("murcia-te-informatica-2026", 95, 4),
                                          ("cyl-gestion-informatica-2022-02-26", 90, 4),
                                          ("navarra-oficial-sistemas-2025", 21, 4),
                                          ("sescam-tecnologias-informacion-2026", 26, 4),
                                          ("universidad-sevilla-informatica-c1-2025", 36, 4),
                                          ("ayuntamiento-burriana-tai-2024-ej1", 29, 4),
                                          ("cyl-soporte-2022-02-22", 34, 4),
                                          ("preparador-tai-cabeceras-ipv4", 9, 4),
                                          ("parlamento-andalucia-ati-2026", 115, 4),
                                          ("zaragoza-ayto-tai-2026-ej1", 48, 3),
                                          ("astrocuestion-tecnicas-2", 5, 4)):
    exam = exams.get(exam_id)
    if not exam:
        fail("examenes", "falta la convocatoria " + exam_id)
        continue
    if exam["count"] != expected:
        fail("examenes", "%s tiene %s preguntas y se esperaban %s" % (exam_id, exam["count"], expected))
    block = (exam.get("blocks") or ["cyl"])[0]
    rows_of_block = json.load(open(os.path.join(OUT, (index.get("materialFiles") and block) and
                                                next(b["file"] for b in index["blocks"] if b["id"] == block)),
                                  encoding="utf-8")) if False else None
    published = [q for qs in rows.values() for q in qs if q.get("exam") == exam_id]
    if not published:
        fail("examenes", "%s no tiene preguntas publicadas" % exam_id)
    if any(len(q["o"]) != options_expected for q in published):
        fail("examenes", "%s mezcla opciones: se esperaban %s" % (exam_id, options_expected))
    if exam_id == "preparador-tai-cabeceras-ipv4" and (exam.get("keyOrigin") != "editorial" or
            any(q.get("t") != "b4-t07" or not q.get("context", "").startswith("![") for q in published)):
        fail("figuras", "cada pregunta de la cabecera IPv4 debe publicar su lámina y tema con clave editorial")
    if exam_id == "parlamento-andalucia-ati-2026":
        if exam.get("annulled") != [153] or exam.get("denom") != 3 or exam.get("minutes") != 180:
            fail("examenes", "Parlamento de Andalucía debe conservar la anulación y las condiciones de sus bases")
        if any(q["examOrder"] >= 151 or q["keyState"] != "definitiva" for q in published):
            fail("examenes", "el examen debe puntuar únicamente posiciones ordinarias con clave definitiva")
        if any(q.get("t") or q.get("theory") for q in published if q.get("outsideProgram")):
            fail("temas", "la normativa específica de otra oposición no debe enlazar a un PDF ajeno")
        hierarchy = next((q for q in published if q["examOrder"] == 54), {})
        if hierarchy.get("c") != 1 or not hierarchy.get("context", "").startswith("!["):
            fail("figuras", "la pregunta sobre la jerarquía debe conservar la figura y la clave B")
    if exam_id == "xunta-c1-2009-promo":
        clave = {q["examOrder"]: q["c"] for q in published}
        if any(clave.get(position) != choice for position, choice in ((2, 1), (6, 2), (9, 3), (67, 2))) or any(position in clave for position in (20, 81, 82, 83)):
            fail("Xunta", "la selección debe aplicar la plantilla de promoción y retirar las reservas")
        if "xunta-c1-2009-libre" in exams or not all(q.get("x") and q.get("t") for q in published):
            fail("Xunta", "la pareja incorrecta no puede seguir disponible y cada adaptación debe tener explicación y tema")
    if exam_id == "xunta-c1-2009-libre-2":
        clave = {q["examOrder"]: q for q in published}
        if {1, 22, 36, 38, 41, 42, 43} & clave.keys():
            fail("Xunta", "el segundo ejercicio conserva ítems apartados o reservas sin activar")
        if any(not clave.get(n, {}).get("x") for n in (37, 39, 40)):
            fail("Xunta", "faltan las explicaciones de los ejercicios prácticos de código")
        hotel = {2, 3, 4, 5, 6, 7, 8, 9, 10}
        if (clave.get(5, {}).get("c") != 2 or any("CASCADE" not in clave.get(n, {}).get("context", "")
                                                or not clave[n].get("x") for n in hotel)
                or any(not clave[n].get("code") for n in (4, 8))):
            fail("Xunta", "falta el modelo relacional o la explicación cotejada de las preguntas del hotel")
    if exam_id == "cyl-soporte-2022-02-05":
        excluded = {26, 29, 35, 51, 62, 68, 71, 83}
        if {q["examOrder"] for q in published} != set(range(1, 89)) - excluded or exam.get("excluded") != len(excluded):
            fail("cyl", "el examen de febrero de 2022 debe conservar las posiciones de los ítems cotejados")
        if any(not q.get("x") or not (q.get("t") or "").startswith("cyl-soporte-2026-") for q in published):
            fail("cyl", "quedan preguntas del examen de febrero de 2022 sin explicación o tema vigente")
    if exam_id == "murcia-te-informatica-2026":
        by_number = {q["examOrder"]: q for q in published}
        if {14, 61} & by_number.keys() or exam.get("excluded") != 2:
            fail("Murcia", "no se puntúan la 14, ambigua, ni la 61, que pregunta un dato local")
        for order, topic in ((26, "b4-t02"), (87, "cyl-soporte-2026-especifico-t02")):
            row = by_number.get(order, {})
            if row.get("t") != topic or not row.get("x") or not row.get("reference"):
                fail("Murcia", f"falta el tema, la explicación o la referencia de la pregunta {order}")
        if "87 Marque" in by_number.get(86, {}).get("o", [""])[-1]:
            fail("Murcia", "la última alternativa de la 86 incluye el enunciado siguiente")
    if exam_id in ("cyl-soporte-2007-solucionario", "cyl-soporte-2009-solucionario"):
        number, expected_answer = (48, "capa física") if "2007" in exam_id else (40, "RAID 5")
        restored = next((q for q in published if q["examOrder"] == number), None)
        if not restored or not restored.get("x") or expected_answer not in restored["o"][restored["c"]]:
            fail("CyL", f"el solucionario {exam_id} conserva una opción desplazada en la pregunta {number}")
        if any(not q.get("x") or not q.get("t") for q in published):
            fail("CyL", f"el lote {exam_id} debe tener tema y explicación en todos los ítems activos")
    if exam_id == "zaragoza-ayto-tai-2026-ej1":
        by_number = {q["examOrder"]: q for q in published}
        if set(by_number) != set(range(1, 51)) - {15, 16} or any(not q.get("x") for q in published):
            fail("Zaragoza", "el primer ejercicio debe tener 48 preguntas ordinarias explicadas")
        expected = {40: "NCP", 41: "Polimorfismo", 42: "Secuencia", 43: "Correctivo",
                    45: "plantilla", 46: "GET", 48: "HyperText", 50: "git push"}
        for order, keyword in expected.items():
            row = by_number.get(order)
            if not row or keyword.casefold() not in row["o"][row["c"]].casefold():
                fail("Zaragoza", f"la clave y el enunciado de la pregunta {order} deben coincidir")
    if exam_id.endswith("-supuestos") and any(not (q.get("context") or "").strip() for q in published):
        fail("examenes", "%s publica supuestos sin contexto" % exam_id)
    if exam.get("keyOrigin") == "editorial" and any(q.get("proof") == "oficial" for q in published):
        fail("procedencia", f"{exam_id} incluye claves editoriales en el grupo de claves oficiales")
    if exam_id == "adams-cuestionarios-b4-t3":
        mail = next((q for q in published if q.get("examOrder") == 12), {})
        if (len(published) != 24 or mail.get("c") != 2 or
                mail.get("pdfSection") != "El recorrido de un correo" or mail.get("proof") != "fuente"):
            fail("ADAMS", "la pregunta sobre el agente de envío debe conservar la clave C y su apartado")
    if exam_id == "adams-cuestionarios-b4-t8":
        by_number = {q["examOrder"]: q for q in published}
        if (set(by_number) != set(range(1, 26)) - {7, 19, 23} or by_number.get(2, {}).get("c") != 1 or
                by_number.get(16, {}).get("pdfSection") != "DNS y servicios"):
            fail("ADAMS", "el test de Internet debe conservar las adaptaciones y exclusiones cotejadas")
    if exam_id == "adams-cuestionarios-b4-t9":
        by_number = {q["examOrder"]: q for q in published}
        if (set(by_number) != set(range(1, 26)) - {7, 22} or by_number.get(4, {}).get("c") != 2 or
                by_number.get(25, {}).get("c") != 2):
            fail("ADAMS", "el test perimetral debe distinguir el puerto de PPTP y el perfil CCMP-128")
    if exam_id == "adams-cuestionarios-b4-parcial":
        by_number = {q["examOrder"]: q for q in published}
        if (set(by_number) != set(range(1, 51)) - {17, 29, 43, 46} or by_number.get(35, {}).get("c") != 2 or
                by_number.get(36, {}).get("c") != 1):
            fail("ADAMS", "el parcial debe conservar 46 posiciones y las claves de multidifusión y difusión dirigida")
    if exam_id.startswith("telegram-tai-2026-"):
        kind = "supuestos" if "-caso-" in exam_id else "test"
        if exam.get("keyOrigin") != "editorial" or any(
                not q.get("x") or q.get("proof") != "fuente" or
                q.get("collectionRef", {}).get("kind") != kind for q in published):
            fail("Telegram", f"{exam_id} debe conservar sus explicaciones y folios de la fuente editorial")
    if exam_id == "uva-equipos-2023":
        numbers = {q["examOrder"] for q in published}
        if (numbers != set(range(7, 67)) - {33, 46, 49, 57} or exam.get("keyStatus") != "provisional" or
                any(not q.get("x") for q in published)):
            fail("Universidad de Valladolid", "la selección de 2023 debe conservar sus posiciones y la clave provisional")
    if exam_id == "uva-operador-2026":
        by_number = {q["examOrder"]: q for q in published}
        if (len(published) != 27 or 31 in by_number or by_number.get(81, {}).get("c") != 2 or
                exam.get("keyStatus") != "definitiva" or exam.get("denom") != 3 or not exam.get("decisionUrl") or
                any(not q.get("x") for q in published)):
            fail("Universidad de Valladolid", "la selección de 2026 debe aplicar la anulación de la 31 y su reserva")

photo_cases = [case for case in index["cases"] if case["id"].startswith("sup-foto-")]
published_cases = json.load(open(os.path.join(OUT, index["caseFile"]), encoding="utf-8"))
# Un supuesto fotografiado suelto solo sobrevive mientras su equivalente completo de ADAMS no esté integrado.
for case in photo_cases:
    row = next((item for item in published_cases if item["id"] == case["id"]), None)
    if not row or not row.get("context"):
        fail("casos", "%s no publica contexto" % case["id"])
        continue
    if any(not (q.get("x") or "").strip() for q in row["questions"]):
        fail("casos", "%s tiene preguntas sin explicación" % case["id"])
    if case["count"] != case["gradable"]:
        fail("casos", "%s tiene preguntas sin clave" % case["id"])

# Los 40 supuestos de ADAMS (20 de Desarrollo y 20 de Sistemas) traen sus 40 preguntas numeradas: las jugables
# se publican con clave y explicación y las demás se cuentan como apartadas, nunca desaparecen en silencio.
for prefix, label in (("sup3-supuesto-", "Desarrollo"), ("sup4-supuesto-", "Sistemas")):
    for number in range(1, 21):
        case_id = "%s%02d" % (prefix, number)
        summary = next((case for case in index["cases"] if case["id"] == case_id), None)
        row = next((item for item in published_cases if item["id"] == case_id), None)
        if not summary or not row:
            fail("ADAMS", "falta el supuesto %s de %s (%s)" % (number, label, case_id))
            continue
        if not row.get("context"):
            fail("ADAMS", "%s no publica contexto" % case_id)
        if any(not (q.get("x") or "").strip() for q in row["questions"]):
            fail("ADAMS", "%s tiene preguntas sin explicación" % case_id)
        if summary["count"] != summary["gradable"]:
            fail("ADAMS", "%s tiene preguntas publicadas sin clave" % case_id)
        if not summary.get("partial") and summary["count"] + (summary.get("excluded") or 0) < 38:
            fail("ADAMS", "%s publica %s preguntas y %s apartadas de 40" % (
                case_id, summary["count"], summary.get("excluded") or 0))

short_cases = [(case["id"], case["count"]) for case in index["cases"] if 0 < case["count"] < 20]
if short_cases:
    fail("casos", "todos los supuestos deben traer al menos 20 preguntas: %s" % short_cases[:8])
for case in published_cases:
    for q in case["questions"]:
        if q.get("proof") == "ampliacion" and (not q.get("ampliacion") or q.get("keyState") != "ampliacion"
                                              or "no oficial" not in q.get("f", "") or type(q.get("c")) is not int
                                              or not (q.get("x") or "").strip()):
            fail("casos", "%s: una ampliación no está marcada como no oficial o carece de clave o explicación" % q["id"])
            break

exam_index_file = index.get("examenesFile")
if not exam_index_file or not os.path.exists(os.path.join(OUT, exam_index_file)):
    fail("exámenes en el temario", "falta el índice de preguntas de examen por página")
else:
    exam_index = json.load(open(os.path.join(OUT, exam_index_file), encoding="utf-8"))
    topic_pages = {topic["id"]: topic["pages"] for topic in pdf_topics}
    if sum(len(entries) for entries in exam_index.values()) < 400:
        fail("exámenes en el temario", "hay menos de 400 preguntas de examen vinculadas a una página")
    for topic_id, entries in exam_index.items():
        if topic_id not in topic_pages or any(len(entry) != 5 or not 1 <= entry[0] <= topic_pages[topic_id]
                                              or not entry[2] or not entry[3] for entry in entries):
            fail("exámenes en el temario", "%s: entradas fuera del PDF o sin enunciado o respuesta" % topic_id)
    pack = next((item for item in index["downloads"] if item["id"] == "tema-b4-t07"), None)
    if not pack or "estudio-datos/" + exam_index_file not in pack["files"]:
        fail("exámenes en el temario", "la descarga del tema no incluye el índice de preguntas de examen")

# El service worker rechaza («Archivo de descarga inválido») todo fichero de un paquete cuyo nombre no
# cumpla CHUNK o FIGURE; se leen sus patrones para que una publicación no pueda romper las descargas.
worker_source = open(os.path.join(BASE, "app", "estudio-sw.mjs"), encoding="utf-8").read()
worker_patterns = [re.compile(re.search(r"const %s = /(.+)/;" % name, worker_source).group(1)) for name in ("CHUNK", "FIGURE")]
for item in index["downloads"]:
    rejected = [path for path in item["files"] if not any(pattern.match(path) for pattern in worker_patterns)]
    if rejected:
        fail("descargas", "%s incluye ficheros que el service worker rechaza: %s" % (item["id"], rejected[:2]))
        break

cases_by_id = {entry["id"]: entry for entry in published_cases}
collection = index.get("pdfCollection")
if collection:
    if (len(collection["topics"]) != 34 or len(collection["cases"]) != 15 or
            sum(len(topic["summary"]) for topic in collection["topics"].values()) != 68):
        fail("Telegram", "la colección debe conservar los índices de los 34 temas, 68 fichas y 15 supuestos")
    if sum(case_id.startswith("telegram-tai-2026-") for case_id in cases_by_id) != 15:
        fail("Telegram", "los 15 supuestos de la colección deben abrirse también en el modo interactivo")
    for n, position, code_fragment in ((1, 13, "NOT IN"), (4, 3, "ordenados"), (6, 14, "<xsl:sort"),
                                      (7, 5, "$elemMatch"), (13, 4, "border-box")):
        case_id = f"telegram-tai-2026-caso-{n:02}-enunciado"
        case = cases_by_id.get(case_id, {})
        questions = case.get("questions", [])
        question = next((q for q in questions if q.get("examOrder") == position), {})
        if (case.get("track") != "II + III" or not case.get("guide") or len(questions) != 20 or
                code_fragment not in question.get("code", "")):
            fail("Telegram", f"{case_id} debe mostrar la guía y el código con los datos del ejercicio")
for case_id, track in (("practica-2026-ii-iii-inventario", "II + III"),
                       ("practica-2026-ii-iv-sede", "II + IV"), ("tai-pi-2024-p2-s1", "IV"),
                       ("tai-age-2025-modelo-a-supuesto-1-caso", "III"),
                       ("tai-age-2025-modelo-a-supuesto-2-caso", "IV")):
    case = cases_by_id.get(case_id, {})
    if case.get("track") != track or not case.get("guide") or not case.get("questions"):
        fail("casos", f"{case_id} debe publicar su guía y conservar el bloque {track}")
    if case_id.startswith("tai-age-2025-modelo-a-") and (
            len(case.get("questions", [])) != 20 or any(
                not q.get("x") or q.get("keyStatus") != "definitiva" for q in case.get("questions", []))):
        fail("casos", f"{case_id} debe publicar 20 explicaciones y la procedencia de su plantilla")
madrid = cases_by_id.get("madrid-aux-tic-2026-practico-incidencias", {})
madrid_rows = madrid.get("questions", [])
if [q.get("examOrder") for q in madrid_rows] != list(range(1, 31)) or any(not q.get("x") for q in madrid_rows):
    fail("Madrid", "el práctico debe publicar las 30 preguntas explicadas")
elif madrid_rows[12]["c"] != 1 or "Kanban" not in madrid_rows[12]["o"][1]:
    fail("Madrid", "la plantilla definitiva corrige la pregunta 13 a Kanban")
open_practice = {c["id"]: c for c in index["openCases"]}
for case_id, expected in (("abierto-vit-2022-s1", 9), ("abierto-vit-2022-s2", 10),
                          ("abierto-soporte-2022-audiovisual", 5), ("abierto-soporte-2022-redes", 5),
                          ("abierto-sql-puestos-y-columnas", 3), ("abierto-ens-servicio-nube", 3),
                          ("abierto-sql-solicitudes-y-notificaciones", 4),
                          ("abierto-canales-avisos-y-uml", 4),
                          ("abierto-migracion-sede-jakarta", 4),
                          ("abierto-solicitudes-escaneadas-web", 4),
                          ("abierto-jaca-2026-oficina", 5), ("abierto-jaca-2026-centro-datos", 4),
                          ("abierto-jaca-2026-incidente", 4), ("abierto-sql-informes-municipales", 5),
                          ("abierto-ua-infra-seguridad-c11-25-ej2", 10), ("abierto-ua-infra-seguridad-c11-25-ej3", 16),
                          ("abierto-adams-desarrollo-01-c-jsp", 7),
                          ("abierto-adams-desarrollo-02-c-cpp", 6),
                          ("abierto-adams-desarrollo-03-relacional", 6),
                          ("abierto-adams-desarrollo-04-codigo-formularios", 7)):
    case = open_practice.get(case_id, {})
    if case.get("count") != expected or case.get("solutionCount") != expected:
        fail("casos escritos", f"{case_id} debe publicar {expected} soluciones orientativas")

for case_id, track, count in (
    # Los supuestos con menos de 20 preguntas se completan hasta 20 (ver completar_supuestos.py).
    ("uah-tai-2026-operacion", "IV", 20),
    ("uah-tai-2026-redes", "IV", 20),
    ("uah-tai-2026-desarrollo", "III", 20),
    ("cartagena-c1-2026-ej3-oficina", "II + IV", 25),
    ("sup4-supuesto-04", "IV", 36),
    ("sup4-supuesto-05", "IV", 38),
    ("sup4-supuesto-09", "IV", 40),
    ("sup4-supuesto-15", "IV", 36),
    ("sup4-supuesto-17", "IV", 32), ("sup4-supuesto-18", "IV", 39),
    ("pastilla-azul-practico-oficina", "IV", 20),
    ("pastilla-amarilla-practicos-desarrollo", "III", 20),
    ("pastilla-amarilla-practicos-sistemas", "IV", 20),
    ("pastilla-negra-practicos-aplicacion", "III", 20),
    ("pastilla-negra-practicos-infraestructura", "IV", 20),
    ("pastilla-violeta-practico-proyecto", "III", 20),
):
    case = cases_by_id.get(case_id, {})
    rows = case.get("questions", [])
    if case.get("track") != track or len(rows) != count or any(not row.get("x") for row in rows):
        fail("casos", f"{case_id} debe publicar {count} preguntas explicadas en el bloque {track}")
infra = {q["examOrder"]: q for q in cases_by_id.get("sup4-supuesto-04", {}).get("questions", [])}
library = cases_by_id.get("sup4-supuesto-03", {})
library_rows = {q["examOrder"]: q for q in library.get("questions", [])}
if (set(library_rows) != set(range(1, 41)) - {8, 22, 30, 33, 36} or not (library.get("guide") or {}).get("steps")
        or any(library_rows.get(n, {}).get("c") != choice for n, choice in ((5, 2), (12, 3), (16, 2), (26, 2)))):
    fail("ADAMS", "el caso de la biblioteca debe conservar la guía, las cinco exclusiones y las claves cotejadas")
infra_summary = next((case for case in index["cases"] if case["id"] == "sup4-supuesto-04"), {})
if (set(infra) != set(range(1, 41)) - {4, 14, 29, 36} or infra.get(26, {}).get("c") != 0 or
        infra_summary.get("excluded") != 4 or infra_summary.get("partial")):
    fail("ADAMS", "el supuesto de infraestructura debe conservar las cuatro exclusiones y la clave de RAID")
wireless = {q["examOrder"]: q for q in cases_by_id.get("sup4-supuesto-15", {}).get("questions", [])}
if set(wireless) != set(range(1, 41)) - {3, 9, 18, 23}:
    fail("ADAMS", "la selección del supuesto 15 debe conservar las posiciones cotejadas")
for order, image_name in ((25, "adams-sup15-red-a"), (28, "adams-sup15-red-b")):
    if image_name not in wireless.get(order, {}).get("context", ""):
        fail("figuras", f"falta la figura en la pregunta {order} del supuesto de redes inalámbricas")
for case_id in ("csic-ciencia-datos-2026-portal", "csic-ciencia-datos-2026-buque"):
    case = open_practice.get(case_id, {})
    if case.get("count") != 5 or case.get("solutionCount") != 5:
        fail("CSIC", f"{case_id} debe publicar sus cinco soluciones orientativas")

# Lectura guiada: los IDs referencian preguntas y apartados de la misma descarga.
packs_by_id = {pack["id"]: pack for pack in index.get("downloads", [])}
for topic in pdf_topics:
    tid = topic["id"]
    pack = packs_by_id.get("tema-" + tid)
    if not pack:
        fail("recorrido", f"falta el paquete de {tid}")
        continue
    with open(os.path.join(OUT, pack["file"]), encoding="utf-8") as handle:
        payload = json.load(handle)
    guided = payload.get("guided")
    if not guided or not guided["sections"]:
        fail("recorrido", f"falta la lectura guiada de {tid}")
        continue
    sections = {s["id"]: s for s in guided["sections"]}
    bank = {q["id"]: q for q in [*guided["practical"], *guided["relatedQuestions"], *payload["rows"]]}
    links = guided["questionSections"]
    if len(sections) != len(guided["sections"]) or not set(links.values()) <= sections.keys():
        fail("recorrido", f"{tid} tiene apartados duplicados o destinos inválidos")
    if not (set(links) | set(guided["testIds"])) <= bank.keys():
        fail("recorrido", f"{tid} referencia preguntas ausentes")
    if topic["guided"]["sections"] != len(sections) or topic["guided"]["checkpoints"] != sum(
            bool(s["questionIds"]) for s in sections.values()):
        fail("recorrido", f"{tid} no coincide con los recuentos del índice")
    for section in sections.values():
        if not (1 <= section["page"] <= topic["pages"] and 0 <= section["offset"] <= 1 and section["text"]):
            fail("recorrido", f"{tid} tiene un apartado vacío o con página inválida")
        if any(links.get(qid) != section["id"] for qid in section["questionIds"]):
            fail("recorrido", f"{tid} tiene un control con preguntas de otro apartado")
        if not section["essential"] or len(section["examples"]) > 2:
            fail("recorrido", f"{tid} tiene un apartado sin esenciales o con demasiados ejemplos")
    examples = [*guided["examples"], *(ex for s in sections.values() for ex in s["examples"])]
    if not all((exam_id := bank.get(ex["id"], {}).get("exam")) and
               exams.get(exam_id, {}).get("keyOrigin") != "editorial" and ex["pattern"] for ex in examples):
        fail("recorrido", f"{tid} tiene un ejemplo sin procedencia de examen")
    if any(q["guidedCase"] not in guided["cases"] for q in guided["practical"]):
        fail("recorrido", f"{tid} tiene una pregunta sin ficha de supuesto")
    figure_links = [f for text in [*(q.get("context", "") for q in bank.values()),
                                  *(case.get("context", "") for case in guided["cases"].values())]
                    for f in re.findall(r"\]\(((?:figuras|assets)/[^)\s]+)\)", text or "")]
    if any(f"estudio-datos/{link}" not in pack["files"] for link in figure_links):
        fail("recorrido", f"{tid} tiene una figura fuera de su descarga")

print(json.dumps({"checks": 14, "problems": problems, "warnings": warnings,
                  "summary": {"blocks": len(blocks), "questions": total, "con_clave": with_key,
                              "exams": len(index["exams"]), "figures": len(figures),
                              "topics": len(index["topics"]), "cases": len(index.get("cases") or [])}},
                 ensure_ascii=True, indent=1))
sys.exit(1 if problems else 0)
