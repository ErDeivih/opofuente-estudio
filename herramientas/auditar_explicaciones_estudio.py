"""Prioriza la revisión editorial de lo publicado en test y supuestos."""

import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "estudio-datos"
REPORT = ROOT / "informes"
EXAMPLE = re.compile(r"\b(?:por ejemplo|imagina|supón|en este caso)\b", re.I)
TOKEN = re.compile(r"(?<![\w./])(?:[A-ZÁÉÍÓÚÑ]{3,}(?:[/-][A-Z\d]+)?|[A-Z]{2}\d[A-Z]?)(?![\w./])")
EXCLUDED = {
    "TODAS", "NINGUNA", "CORRECTA", "INCORRECTA", "FALSA", "VERDADERA", "ANULADA",
    "CON", "SIN", "UNA", "LOS", "LAS", "DEL", "QUE", "POR", "PARA", "SON", "TIENE",
    "NULL", "SELECT", "COUNT", "INSERT", "UPDATE", "DELETE", "COMMIT", "ROLLBACK",
    "GROUP", "WHERE", "DROP", "CREATE", "TABLE", "FROM", "JOIN", "LIKE", "HAVING",
    "CASE", "TRUE", "FALSE", "BEGIN", "CHAR", "VARCHAR", "INTEGER", "VALUES", "ORDER",
    "POST", "HEAD", "GET", "PUT", "PATCH", "DNI", "BOE", "BOE-A",
    "ALTER", "NOT", "SUM", "TRUNCATE", "REVOKE", "LEFT", "SET", "KEY", "PRIMARY", "INTO", "AND", "WITH", "ALL",
    "OPTIONS", "TRACE", "CONNECT", "MÉTRICA",
    "LUCIA", "CARMEN", "REYES", "III", "VII", "VIII", "XIII",
}
REASONS = {
    "sin_explicacion": "Sin explicación",
    "repite_clave": "Coincide con la opción correcta",
    "muy_breve": "Contiene como máximo 14 palabras",
    "termino_candidato": "Posible sigla sin entrada en el glosario",
    "sin_tema": "Sin enlace a un tema PDF",
    "otro_programa": "Materia específica de otro programa",
    "sin_guia": "Supuesto sin guía de resolución",
    "sin_enunciado": "Supuesto sin enunciado compartido",
    "sin_solucion": "Ejercicio escrito sin solución",
}


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def words(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(letter for letter in folded if not unicodedata.combining(letter))
    return re.findall(r"\w+", plain)


def topics_with_pdf(index):
    return {value for item in index["pdfTopics"] if item.get("pdf")
            for value in (item["id"], item.get("studyTopic")) if value}


def question_checks(q, glossary, pdf_topics):
    explanation = q.get("x") or ""
    candidates = (q.get("pdfTopic"), q.get("t"), q.get("theory"))
    topic = next((item for item in candidates if item in pdf_topics), None) or next(
        (item for item in candidates if item), ""
    )
    flags = []
    terms = set()
    if not explanation.strip():
        flags.append("sin_explicacion")
    else:
        text = words(explanation)
        if len(text) <= 14:
            flags.append("muy_breve")
        options = q.get("o") or []
        c = q["c"]
        if 0 <= c < len(options) and len(text) >= 2 and text == words(options[c]):
            flags.append("repite_clave")
        if not topic.startswith(("b1-", "cyl-c")):
            known = glossary.get("", set()) | glossary.get(topic, set())
            terms = set(TOKEN.findall(explanation)) - known - EXCLUDED
            if terms:
                flags.append("termino_candidato")
    if topic not in pdf_topics:
        flags.append("otro_programa" if q.get("outsideProgram") else "sin_tema")
    return flags, terms, topic


def eligible(q):
    return type(q.get("c")) is int and q.get("keyState") != "sin_verificar"


def number(value):
    return f"{value:,}".replace(",", ".")


def main():
    index = read("indice.json")
    glossary = defaultdict(set)
    for term, _, _, *scope in index["glossary"]:
        for topic in scope[0] if scope else [""]:
            glossary[topic].add(term.upper())
    pdf_topics = topics_with_pdf(index)
    totals = Counter()
    statuses = Counter()
    exact_sources = Counter()
    terms = Counter()
    review = []

    def record(scope, qid, topic, flags, candidates=()):
        if flags:
            review.append((scope, qid, topic, ", ".join(flags), ", ".join(sorted(candidates))))
            statuses.update((scope, flag) for flag in flags)

    def audit_questions(scope, rows):
        for q in rows:
            if not eligible(q):
                continue
            totals[scope] += 1
            flags, candidates, topic = question_checks(q, glossary, pdf_topics)
            terms.update(candidates)
            if "sin_explicacion" in flags:
                exact_sources[q.get("f") or scope] += 1
            record(scope, q["id"], topic, flags, candidates)

    for block in index["blocks"]:
        audit_questions("Test", read(block["file"]))

    interactive = read(index["caseFile"])
    for case in interactive:
        flags = []
        if not case.get("context"):
            flags.append("sin_enunciado")
        if not (case.get("guide") or {}).get("steps"):
            flags.append("sin_guia")
        record("Enunciado", case["id"], "", flags)
        audit_questions("Pregunta de supuesto", case["questions"])

    written = read(index["openFile"])
    for case in written:
        flags = []
        if not case.get("context"):
            flags.append("sin_enunciado")
        if not case.get("guide"):
            flags.append("sin_guia")
        topic = case.get("topic") or ""
        tasks = case["questions"]
        if tasks and topic not in pdf_topics and not all(task.get("topic") in pdf_topics for task in tasks):
            flags.append("sin_tema")
        record("Supuesto escrito", case["id"], topic, flags)
        for n, task in enumerate(tasks, start=1):
            totals["Ejercicio escrito"] += 1
            solution = task.get("solution") or ""
            if not solution.strip():
                record("Ejercicio escrito", f"{case['id']}/{task.get('number', n)}", topic, ["sin_solucion"])
            elif EXAMPLE.search(solution):
                totals["Solución con ejemplo explícito"] += 1

    queue = REPORT / "cola-explicaciones-estudio.tsv"
    priorities = ("sin_explicacion", "sin_solucion", "repite_clave", "sin_guia", "muy_breve", "sin_tema")

    def priority(row):
        return tuple(flag not in row[3] for flag in priorities) + row[:3]

    with queue.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(("Vista", "ID", "Tema", "Motivos", "Términos candidatos"))
        writer.writerows(sorted(review, key=priority))

    summary = [
        "# Revisión de las explicaciones publicadas", "",
        "El recuento lee el índice que usa la app. Una pregunta reutilizada en Test y Supuestos puede aparecer una vez en cada vista. "
        "Los criterios de longitud y siglas señalan candidatos para lectura editorial. No comprueban por sí solos la calidad ni la exactitud de una respuesta.",
        "", f"Se han comprobado **{number(totals['Test'])} preguntas puntuables de Test**, "
        f"**{number(totals['Pregunta de supuesto'])} preguntas de {len(interactive)} supuestos interactivos** y "
        f"**{totals['Ejercicio escrito']} ejercicios de {len(written)} supuestos escritos**.",
        "", "| Vista | Comprobación | Registros |", "| --- | --- | ---: |",
    ]
    for (scope, flag), count in sorted(statuses.items()):
        summary.append(f"| {scope} | {REASONS[flag]} | {count} |")
    if exact_sources:
        summary += ["", "Fuentes con más preguntas puntuables sin explicación", ""]
        summary.extend(f"- {source.replace(chr(10), ' ')} · {count}" for source, count in exact_sources.most_common(10))
    if not any(statuses[scope, flag] for scope, flag in (
        ("Test", "sin_explicacion"), ("Pregunta de supuesto", "sin_explicacion"), ("Ejercicio escrito", "sin_solucion")
    )):
        summary += ["", "Toda pregunta puntuable de estas vistas tiene explicación y cada ejercicio escrito tiene solución orientativa."]
    summary += ["", "Primeros términos candidatos por repetición", "",
                ", ".join(f"{term} ({n})" for term, n in terms.most_common(25)), "",
                "Para cada pregunta, explica qué significa el término, cuándo se usa, cómo resolver un caso concreto y dónde se desarrolla en los apuntes. "
                "Para cada supuesto, parte de los datos del enunciado, justifica la secuencia de decisión y comprueba la solución. "
                "La [cola por ID](cola-explicaciones-estudio.tsv) ordena primero las carencias verificables.", ""]
    (REPORT / "auditoria-explicaciones-estudio.md").write_text("\n".join(summary), encoding="utf-8")
    print(f"{totals['Test']} preguntas puntuables · {statuses['Test', 'sin_explicacion']} sin explicación")
    print(f"{len(interactive)} supuestos interactivos · {len(written)} escritos · {len(review)} marcas de revisión por vista")


if __name__ == "__main__":
    main()
