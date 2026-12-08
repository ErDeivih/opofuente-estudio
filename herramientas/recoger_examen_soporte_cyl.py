"""Coteja el cuestionario de Soporte de junio de 2026 con la plantilla definitiva."""

from collections import Counter
from hashlib import sha256
import re

import pymupdf

from publicar_estudio import D, ROOT, atomic_json, encode, normalize, options_valid
from recoger_programas_cyl import CATEGORY

FOLDER = D / "fondo" / "cyl"
EXAM_URL = "https://empleopublico.jcyl.es/web/jcyl/binarios/639/557/Cuestionario%20ejercicio%201%20T%C3%A9cnico%20Soporte%20Inform%C3%A1tico%20Libre.pdf"
SOL_URL = "https://empleopublico.jcyl.es/web/jcyl/binarios/546/301/Anexo%20I%20Plantilla%20respuestas%201er%20ejercicio%20tras%20alegaciones%20T%C3%A9cnico%20Soporte%20Inform%C3%A1tico%20.pdf"
EXAM_SHA = "c1e6da35cdd449aae460f4dc6084f402c37e78b60c11e5a46bcc875988a106a5"
SOL_SHA = "ea5d3d43468e03c5854dd221520d31e3ae231ecd69cffd1bb376a9ca0ba6b41f"
NAME = "Técnico de Soporte Informático · Junta de Castilla y León · 6/6/2026"
ITEM = re.compile(r"^\s*(\d{1,2})\s*\)\s*(.*)")
OPTION = re.compile(r"^\s*([a-d])\s*\)\s*(.*)", re.I)
TOPICS = [
    (r"estatuto de autonomia", "comun", 2),
    (r"ley 3 2001|administracion de la comunidad de castilla", "comun", 3),
    (r"ley 7 2005|estatuto basico del empleado publico|empleados publicos", "comun", 4),
    (r"convenio colectivo", "comun", 5),
    (r"riesgos laborales|discapacidad|violencia de genero", "comun", 6),
    (r"constitucion espanola", "comun", 1),
]


def text_pages(path, expected):
    body = path.read_bytes()
    if sha256(body).hexdigest() != expected:
        raise ValueError(f"Verifica de nuevo el original {path.name}.")
    with pymupdf.open(stream=body, filetype="pdf") as document:
        return [page.get_text() for page in document]


def split_questions(pages):
    records = {}
    current = None
    for page, text in enumerate(pages[1:], 2):
        for line in text.splitlines():
            line = line.strip()
            if not line or re.fullmatch(r"\d+|P[áa]gina\s+\d+.*", line, re.I):
                continue
            if re.match(r"^preguntas\s+(?:de\s+)?reserva", line, re.I):
                current = None
                continue
            if match := ITEM.match(line):
                number = int(match[1])
                if number in records:
                    raise ValueError(f"Pregunta repetida al leer la página {page}: {number}.")
                current = {"number": number, "page": page, "e": match[2], "o": []}
                records[number] = current
            elif current and (match := OPTION.match(line)):
                if ord(match[1].lower()) - ord("a") != len(current["o"]):
                    current["inconsistent_order"] = True
                current["o"].append(match[2])
            elif current and current["o"]:
                current["o"][-1] += " " + line
            elif current:
                current["e"] += " " + line
    return records


def main():
    records = split_questions(text_pages(FOLDER / "cuestionario-soporte-jun2026.pdf", EXAM_SHA))
    solved = "\n".join(text_pages(FOLDER / "plantilla-definitiva-soporte-jun2026.pdf", SOL_SHA))
    keys = {int(i): c for i, c in re.findall(r"\b(\d{1,2})\s+(ANULADA|[ABCD])(?=\s|$)", solved)}
    if set(keys) != set(range(1, 89)) or keys.get(8) != "ANULADA" or keys.get(4) != "B":
        raise ValueError("La cuadrícula extraída no coincide con la plantilla definitiva.")
    if set(records) != set(keys):
        raise ValueError(f"Faltan preguntas al extraer el PDF: {sorted(set(keys) - set(records))}.")
    valid_numbers = [i for i in range(1, 81) if keys[i] != "ANULADA"] + [81]
    issues, selected = [], []
    for position, n in enumerate(valid_numbers, 1):
        q = records[n]
        q["e"] = q["e"].strip()
        q["o"] = [answer.strip() for answer in q["o"]]
        if q.get("inconsistent_order") or not q["e"] or not options_valid(q):
            issues.append(n)
            continue
        clue = normalize(q["e"])
        topic = next((f"cyl-soporte-2026-{group}-t{index:02d}" for regex, group, index in TOPICS
                      if re.search(regex, clue)), "")
        selected.append(q | {"c": ord(keys[n]) - ord("A"), "id": f"cyl-soporte-2026-1-{n:03d}",
                             "t": topic, "order": position, "source_url": f"{EXAM_URL}#page={q['page']}"})
    if issues:
        raise ValueError(f"Hay preguntas que requieren revisar su maquetación: {issues}.")
    labels = {category: [row["number"] for row in selected if re.search(regex, normalize(row["e"]))]
              for category, regex in CATEGORY.items()}
    result = {"id": "oficial-cyl-soporte-2026-06-06", "title": NAME, "duration": 97, "denom": 4, "year": 2026,
              "source": EXAM_URL, "answer_key": SOL_URL, "annulled": [8], "reserve_used": [81], "questions": selected}
    atomic_json(D / "fondo" / "cyl-soporte-examen-2026.json", encode(result))
    atomic_json(ROOT / "informes" / "cyl-examen-soporte-2026.json", encode({
        "exam": {key: value for key, value in result.items() if key != "questions"},
        "keyword_sample": labels,
        "regional_program_matches": dict(Counter(q["t"] for q in selected if q["t"])),
    }))
    print(f"{len(selected)} preguntas · 97 minutos · −1/4 · 8 anulada · 81 incorporada")


if __name__ == "__main__":
    main()
