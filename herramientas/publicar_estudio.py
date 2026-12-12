"""Publica una instantánea del banco de estudio sin modificar los datos de origen."""

import argparse
from collections import Counter, defaultdict
import shutil
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import unicodedata

from biblioteca_estudio import library_material
from academia_material import (PREFIJOS_ADAMS, ampliar_casos, coleccion_pdf, completar_casos,
                               incorporar_practica_por_tema, temas_pdf)
from cobertura_pdf import asignar_pdf
from explicaciones_revision import aplicar_opciones, aplicar_revision
from descargas_estudio import build_downloads
from importar_haddouche import import_collection
from sugerir_paginas import suggest_pages
from examenes_en_temario import examenes_en_temario

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "datos"
OUT = ROOT / "app" / "estudio-datos"
REPORT = ROOT / "informes" / "cobertura-estudio.json"
LIMITE_CONTEXTO_BANCO = 5000

BLOCKS = {
    "b1": "Bloque 1 · Organización y Administración",
    "b2": "Bloque 2 · Tecnología básica",
    "b3": "Bloque 3 · Desarrollo de sistemas",
    "b4": "Bloque 4 · Sistemas y comunicaciones",
    "c1": "Exámenes C1",
    "cyl": "Castilla y León",
    "sin": "Sin clasificar",
}

CONCEPTS = [
    ("ods", r"agenda\s*2030|objetivos? de desarrollo sostenible|\bods\b", "Agenda 2030 y ODS", "b1-t04"),
    ("sir", r"\bsir\b|\borve\b|\bgeiser\b|sistema de interconexi[oó]n de registros|soluci[oó]n integral de registro",
     "Servicios de registro (SIR, ORVE y GEISER)", "b1-t08"),
    ("ens", r"\bens\b|esquema nacional de seguridad|\b311\s*/\s*2022\b", "Esquema Nacional de Seguridad", "b4-t05"),
    ("eni", r"\beni\b|esquema nacional de interoperabilidad|\b4\s*/\s*2010\b|normas? t[eé]cnicas? de interoperabilidad", "Interoperabilidad (ENI y NTI)", "b1-t08"),
    ("procedimiento", r"\bley\s*39\s*/\s*2015\b|procedimiento administrativo com[uú]n", "Procedimiento administrativo", "b1-t08"),
    ("regimen", r"\bley\s*40\s*/\s*2015\b|r[eé]gimen jur[ií]dico del sector p[uú]blico", "Régimen jurídico del sector público", "b1-t08"),
    ("trebep", r"\btrebep\b|estatuto b[aá]sico del empleado p[uú]blico|\b5\s*/\s*2015\b", "Empleo público (TREBEP)", "b1-t04"),
    ("proteccion", r"\brgpd\b|\blopdgdd\b|\b(?:lo|ley org[aá]nica)\s*3\s*/\s*2018\b|\b2016\s*/\s*679\b", "Protección de datos", "b1-t07"),
    ("constitucion", r"constituci[oó]n espa[nñ]ola|\bconstituci[oó]n de 1978\b", "Constitución Española", "b1-t01"),
    ("clave", r"\bcl@ve\b", "Identificación electrónica (Cl@ve)", None),
    ("gql", r"\b(?:gql|39075)\b|graph query language", "Grafos de propiedades y GQL", "b3-t03"),
    ("sql", r"\bsql\b|\binner join\b|\bgroup by\b", "Consultas SQL", "b3-t03"),
    ("modelo-er", r"entidad[ -–]+relaci[oó]n|\b3fn\b|tercera forma normal", "Diseño de bases de datos", "b3-t01"),
    ("git", r"\bgit\b|\bgit (?:commit|branch|merge)\b", "Control de versiones con Git", "b3-t09"),
    ("linux", r"\blinux\b|\bchmod\b|\bsystemd\b", "Linux", "b2-t04"),
    ("osi", r"\b(?:modelo|capa\s+\w+\s+del modelo)\s+osi\b|\btcp/ip\b", "Modelo OSI y TCP/IP", "b4-t07"),
    ("http-query", r"\bhttp query\b|\brfc 10008\b", "Método HTTP QUERY", "b4-t08"),
    ("vlan", r"\bvlans?\b|\b802\.1q\b", "Redes locales virtuales", "b4-t10"),
    ("rest", r"\brest(?:ful)?\b|\bhttp status\b|\bopenapi\b", "REST y OpenAPI", "b3-t06"),
    ("soap", r"\bsoap\b|\bwsdl\b|\buddi\b", "SOAP, WSDL y UDDI", "b3-t06"),
    ("uddi", r"\buddi\b|descubrimiento de servicios web|publicar y localizar servicios en un registro|cat[aá]logo de negocios de internet", "UDDI y descubrimiento de servicios", "b3-t06"),
    ("graphql", r"\bgraphql\b", "GraphQL", "b3-t06"),
    ("power-apps", r"\bpower\s*apps\b|\bpower\s*platform\b", "Power Apps y Power Platform", "b3-t06"),
]

INDEX_LINE = re.compile(r"(?:\.\s*){3,}\d*\s*$|^\s*p\s*á?\s*g\s*i\s*n\s*a\b", re.I)
PAGE_LINE = re.compile(r"^\s*(?:carlos velilla|telegram\s+@)|^\s*\d+\s*\|\s*\d+\s*$", re.I)
LETTER = re.compile(r"\b(?:la\s+)?opci[oó]n\s+([a-d])(?:[)\s:,.]|$)", re.I)
NEGATIVE = re.compile(r"\b(?:incorrect[ao]|fals[ao]|excepto|no (?:es|son|se|corresponde))\b", re.I)

LEGACY_TAI_BLOCK_ONE = {"b1-t02", "b1-t03", "b1-t05", "b1-t06", "b1-t07", "b1-t08"}
TECHNICAL_EVIDENCE = {"gql", "sql", "modelo-er", "git", "linux", "osi", "vlan", "soap", "uddi", "graphql", "power-apps"}
BLOCK_ONE_EVIDENCE = (
    ("b1-t03", r"\bmoci[oó]n de censura\b|\bcuesti[oó]n de confianza\b|\binvestidura\b|\bgobierno en funciones\b|\bley\s*50\s*/\s*1997\b"),
    ("b1-t02", r"\bsenadores?\b|\bcortes generales\b|\bdefensor del pueblo\b|\btribunal constitucional\b|\breglamento del congreso\b"),
    ("b1-t04", r"\btrebep\b|\b5\s*/\s*2015\b|\bley\s*53\s*/\s*1984\b|\bley\s*19\s*/\s*2013\b|\bagenda 2030\b"),
    ("b1-t05", r"\b(?:lgtbi|violencia de g[eé]nero|rectificaci[oó]n registral|dependencia)\b|\bley org[aá]nica\s*[13]\s*/\s*200[47]\b|\bley\s*39\s*/\s*2006\b|\bley\s*4\s*/\s*2023\b"),
    ("b1-t06", r"\b(?:documento nacional de identidad|dni electr[oó]nico|midni|eidas|certificado de firma)\b|\bley\s*34\s*/\s*2002\b|\b255\s*/\s*2025\b"),
    ("b1-t07", r"\b(?:protecci[oó]n de datos|rgpd|lopdgdd)\b|\b2016\s*/\s*679\b|\b2024\s*/\s*1689\b"),
    ("b1-t09", r"\b(?:cl@ve|plataforma aut[eé]ntica|carpeta ciudadana|directorio com[uú]n|plataforma de intermediaci[oó]n)\b"),
    ("b1-t08", r"\bley\s*39\s*/\s*2015\b|\bley\s*40\s*/\s*2015\b|\b(?:esquema nacional de seguridad|esquema nacional de interoperabilidad)\b|\b311\s*/\s*2022\b"),
    ("b1-t01", r"\b(?:corona|regencia|refrendo|constituci[oó]n espa[nñ]ola|derechos fundamentales)\b"),
)


def align_legacy_tai(p):
    """Conserva las adscripciones verificadas y aparta códigos históricos ambiguos."""
    if p.get("topicFixed") or p.get("b") != "b1":
        return p, None
    before = p.get("t")
    if before not in LEGACY_TAI_BLOCK_ONE | {"b1-t01", "b1-t04"}:
        return p, None
    matches = [topic for topic, evidence in BLOCK_ONE_EVIDENCE if re.search(evidence, p["e"], re.I)]
    if len(matches) == 1:
        after = matches[0]
    elif set(matches) == {"b1-t01", "b1-t02"} or set(matches) == {"b1-t01", "b1-t03"}:
        after = matches[0]
    elif before in LEGACY_TAI_BLOCK_ONE:
        technical = {target for concept, expression, _, target in CONCEPTS
                     if concept in TECHNICAL_EVIDENCE and target and re.search(expression, p["e"], re.I)}
        after = next(iter(technical)) if not matches and len(technical) == 1 else None
    else:
        after = before
    if before == after:
        return p, None
    aligned = p | {"t": after, "topicFixed": True}
    if p.get("pdfSection"):
        aligned.pop("pdfSection")
    return aligned, (before, after)


def load(path):
    raw = path.read_text(encoding="utf-8-sig").strip()
    return json.loads(raw.split("=", 1)[1].lstrip().removesuffix(";") if path.suffix == ".js" else raw)


def atomic_json(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temp.write_bytes(content)
    temp.replace(path)


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def chunk(name, data):
    content = encode(data)
    filename = f"{name}-{sha256(content).hexdigest()[:16]}.json"
    if not (OUT / filename).exists():
        atomic_json(OUT / filename, content)
    return filename


def normalize(s):
    clean = unicodedata.normalize("NFKD", s.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in clean if not unicodedata.combining(c))))


def clean_text(s):
    return "\n".join(line.rstrip() for line in s.splitlines()
                     if not INDEX_LINE.search(line) and not PAGE_LINE.search(line)).strip()


def options_valid(p):
    options = p.get("o") or []
    return (len(options) == 4 and all(isinstance(o, str) and o.strip() for o in options)
            and len({normalize(o) or o.strip() for o in options}) == 4)


def key_valid(c):
    return type(c) is int and 0 <= c < 4


def selected_letter(prose):
    start = prose.strip().lstrip("*").split("\n", 1)[0][:115]
    match = LETTER.match(start)
    return ord(match[1].lower()) - ord("a") if match else None


def reading_material():
    catalog = load(D / "catalogo.js")["bloques"]
    legacy = load(D / "resumenes2.js")
    topics = {}
    for block in catalog:
        for entry in block["temas"]:
            topic = entry["id"]
            raw = (D / "temario" / f"{topic}.js").read_text(encoding="utf-8")
            data, _ = json.JSONDecoder().raw_decode(raw.split("=", 2)[2].lstrip())
            summary = legacy.get(topic, {})
            topics[topic] = {
                "title": data["titulo"],
                "text": clean_text(data["md"]),
                "summary": summary.get("resumen", ""),
                "outline": summary.get("esquema", []),
                "source": f"Temario de la academia · {topic.upper()}",
            }
    previous = 0
    group = "comun"
    for entry in load(D / "cyl_temas.json"):
        if entry["n"] <= previous:
            group = "especifico"
        previous = entry["n"]
        key = f"cyl-{group}-t{entry['n']:02d}"
        topics[key] = {"title": f"Tema {entry['n']} · {entry['texto'].strip('– ')}",
                       "source": "Castilla y León · Programa de Técnico Superior de Informática"}
    for suffix, label in (("comunes", "Materias comunes"), ("especificas", "Materias específicas")):
        topics[f"cyl-soporte-2016-{suffix}"] = {
            "title": f"Técnico de Soporte Informático 2016 · {label}",
            "source": "Junta de Castilla y León · plantilla de respuestas del primer ejercicio de 2016",
        }
    program_path = D / "fondo" / "cyl-programas.json"
    programs = load(program_path) if program_path.exists() else []
    for program in programs:
        for entry in program["topics"]:
            key = f"{program['id']}-{entry['group']}-t{entry['n']:02d}"
            topics[key] = {"title": f"Tema {entry['n']} · {entry['text']}",
                           "source": f"Junta de Castilla y León · Anexo II · página {entry['page']}",
                           "url": f"{program['url']}#page={entry['page']}", "program": program["title"]}
    sections = defaultdict(list)
    for theme in load(D / "pdf_temas.json"):
        topic = f"{theme['bloque'].lower()}-t{theme['n']:02d}"
        for a in theme["apartados"]:
            title, prose = a["titulo"], clean_text(a["texto"])
            if INDEX_LINE.search(title) or not prose:
                continue
            # El número se repite en el OCR. La identidad incluye el título y el texto.
            identity = sha256(encode([title, prose])).hexdigest()[:10]
            sections[topic].append({
                "id": f"{topic}-{identity}", "title": title, "text": prose,
                "source": f"Temario PDF depurado · {theme['titulo']}",
            })
    notes = ROOT / "datos" / "estudio-pildoras.json"
    authored = load(notes) if notes.exists() else {}
    for topic, items in sections.items():
        for section in items:
            note = authored.get(section["id"], {})
            if isinstance(note.get("summary"), str):
                section["summary"] = note["summary"]
                section["outline"] = note.get("outline", [])
    return topics, sections, programs


def choose_theory(p, old, concepts, topics, sections, concept_notes):
    direct = [f"concepto-{tag}" for tag, _, _, _ in concepts if f"concepto-{tag}" in concept_notes]
    if len(direct) == 1:
        return direct[0]
    known = {target for _, _, _, target in concepts if target in topics}
    if len(known) == 1:
        topic = next(iter(known))
    elif concepts:
        return None
    else:
        topic = p.get("t") if p.get("t") in topics else None
    if not topic:
        return None
    old_topic = f"{str(old.get('b', '')).lower()}-t{old['tema']:02d}" if type(old.get("tema")) is int else ""
    if old_topic == topic and float(old.get("p", 0)) >= 0.32:
        wanted = normalize(old.get("apt", ""))
        exact = [a for a in sections[topic] if wanted and normalize(a["title"][:80]) == wanted]
        if len(exact) == 1 and (len(wanted.split()) >= 3 or len(sections[topic]) == 1):
            return exact[0]["id"]
    return topic


def source_label(p):
    source = str(p.get("f") or "")
    return re.sub(r"^(?:web:|drive-download-\d+T\d*Z?__)", "", source).removesuffix(".pdf").replace("_", " ")


KEY_STATES = ("definitiva", "provisional", "cotejada_fuente", "propuesta", "oficial_sin_etiqueta", "sin_verificar")


def key_state(proof, key_status):
    """Estado acreditable de la clave, independiente de la etiqueta histórica del banco."""
    if key_status == "definitiva":
        return "definitiva"
    if key_status == "provisional":
        return "provisional"
    if key_status == "fuente" or proof == "fuente":
        return "cotejada_fuente"
    if proof == "propuesta":
        return "propuesta"
    if proof == "oficial":
        return "oficial_sin_etiqueta"
    return "sin_verificar"


def signature(question):
    return normalize(question["e"]), tuple(sorted(normalize(option) for option in question["o"]))


def number_cases(cases, written):
    source_prefix = re.compile(r"^(?:ADAMS|@PERDIDO|Pastilla|Cartagena|Lleida|Madrid|Parlamento|TAI|Alcalá|UC3M|Zaragoza|Soporte CyL|Vitoria|CSIC|La Vall|Navarra|Jaca|Universidad de Alicante)\b", re.I)
    number = 0
    for case in (*cases, *written):
        title = re.sub(r"^Supuesto práctico n[º.º ]*\d+\s*-\s*", "", case["title"], flags=re.I)
        if " · " in title and (source_prefix.match(title) or title.startswith("@PERDIDO")):
            title = title.rsplit(" · ", 1)[-1]
        if title == "Bloque III":
            title = "Desarrollo de aplicaciones"
        if title == "Bloque IV":
            title = "Administración de sistemas y redes"
        if case["id"] == "abierto-soporte-2026-ej2":
            title = "Resolución de incidencias y tareas de soporte"
        if case["questions"]:
            number += 1
        case["number"] = number if case["questions"] else None
        case["studyTitle"] = title


def add_definitive_exam(bank, release):
    """Sustituye el examen publicado en provisional por la plantilla definitiva."""
    if not release:
        return bank, [], 0, []
    stem = "C_ejer_1_libre_jcyl_2026"
    legacy = {}
    for row in bank:
        raw = re.sub(r"^(?:web:|drive-[^_]*__)", "", str(row.get("f", "")))
        if raw.startswith(stem):
            legacy.setdefault(normalize(row.get("e", "")), row)
    replacements = {}
    additions = []
    corrections = []
    for question in release["questions"]:
        old = legacy.get(normalize(question["e"]))
        row = {**question, "b": "cyl", "cl": "oficial", "y": release["year"], "f": release["title"],
               "official_exam": release["id"], "order": question["number"]}
        if old:
            row["id"] = old["id"]
            if key_valid(old.get("c")) and normalize(old["o"][old["c"]]) != normalize(row["o"][row["c"]]):
                corrections.append(row["id"])
            replacements[row["id"]] = row
        else:
            additions.append(row)
    dropped = [row["id"] for row in bank
               if re.sub(r"^(?:web:|drive-[^_]*__)", "", str(row.get("f", ""))).startswith(stem)
               and row["id"] not in replacements]
    kept = [row for row in bank if row["id"] not in set(dropped)]
    return [replacements.get(row["id"], row) for row in kept] + additions, corrections, len(additions), dropped


APORTES = D / "fondo" / "aportes"
KEY_TO_CL = {"definitiva": ("oficial", "oficial"), "fuente": ("oficial", "oficial"),
             "provisional": ("fuente", "fuente"), "propuesta": ("propuesta", "propuesta")}


def aportes_options(question):
    """Los registros cotejados admiten 3 o 4 opciones (hay convocatorias con tres alternativas)."""
    options = question.get("o") or []
    if len(options) not in (3, 4) or not all(isinstance(option, str) and option.strip() for option in options):
        return False
    distinct = {" ".join(option.split()) for option in options}
    if not question.get("collectionRef"):
        distinct = {option.casefold() for option in distinct}
    return len(distinct) == len(options)


def aportes_records():
    records = []
    for folder in ("examenes", "cyl", "cuestionarios"):
        for path in sorted((APORTES / folder).glob("*.json")):
            record = load(path)
            if record.get("status") not in ("cotejado", "candidato"):
                continue
            records.append(record)
    return records


def merge_aportes(bank, issues):
    """Injerta los registros cotejados de aportes sin reescribir el banco original."""
    by_id = {row["id"]: row for row in bank}
    by_position = {}
    for row in bank:
        if row.get("exam") and row.get("examOrder") is not None:
            by_position[(row["exam"], row["examOrder"])] = row
        if row.get("official_exam") and row.get("order") is not None:
            by_position[(row["official_exam"], row["order"])] = row
    additions = []
    exam_meta = {}
    anuladas = set()
    superseded_stems = set()
    fingerprints = {}
    for row in bank:
        fingerprints.setdefault(normalize(row.get("e", "")), row)
    for record in aportes_records():
        state = record.get("key_status")
        if state == "provisional" and record["id"].endswith("-provisional"):
            issues["aportes_provisional"].append(record["id"])
            continue
        if state not in KEY_TO_CL:
            issues["aportes_sin_clave"].append(record["id"])
            continue
        cl, proof = KEY_TO_CL[state]
        exercise = record.get("exercise") or {}
        exam_id = (record.get("app") or {}).get("exam_id") or record["id"]
        chapter = re.fullmatch(r"adams-cuestionarios-b([1-4])-t(\d{1,2})", record["id"])
        chapter_topic = f"b{chapter[1]}-t{int(chapter[2]):02d}" if chapter else None
        adams_section = re.fullmatch(r"adams-cuestionarios-(b[1-4])-(?:t\d{1,2}|parcial)", record["id"])
        source = record.get("source") or {}
        local_stem = Path(str(source.get("local") or "")).stem.lower()
        aliases = {Path(name).stem.lower() for name in source.get("supersedes", [])} if state == "definitiva" else set()
        superseded_stems.update(aliases)
        by_stem = {}
        if local_stem:
            for row in bank:
                label = str(row.get("f", "")).lower()
                if local_stem in label or (aliases and Path(label.removeprefix("web:")).stem in aliases):
                    by_stem.setdefault(normalize(row.get("e", "")), row)
        plantilla = record.get("answer_key") or {}
        numeros_anulados = set(plantilla.get("annulled") or [])
        reservas_activadas = set(plantilla.get("reserve_used") or [])
        for number in numeros_anulados:
            precedente = by_position.get((exam_id, number))
            if precedente:
                anuladas.add(precedente["id"])
        title = (record.get("app") or {}).get("title") or "%s · %s · %s" % (
            exercise.get("body"), exercise.get("administration"), exercise.get("date"))
        penalty = str(exercise.get("penalty") or "")
        fraction = re.search(r"\b1/([234])\b", penalty)
        denom = 0 if penalty == "sin penalización" else int(fraction[1]) if fraction else None
        exam_meta[exam_id] = {
            "id": exam_id, "title": title, "keyStatus": state,
            "sourceUrl": (record.get("source") or {}).get("url"),
            "keyUrl": (record.get("answer_key") or {}).get("url"),
            "decisionUrl": plantilla.get("decisionUrl"),
            "excluded": sum(bool((q.get("evidence") or {}).get("hold_reason")) for q in record.get("questions") or []),
            "minutes": exercise.get("minutes"), "denom": denom,
            "date": exercise.get("date"), "organizer": exercise.get("administration"),
            "programTopics": len(((record.get("program") or {}).get("topics")) or []),
            "simulationNote": (record.get("app") or {}).get("simulation_note"),
            "keyOrigin": "editorial" if any(token in str((record.get("answer_key") or {}).get("document") or "").lower() for token in ("editorial", "clave del sitio", "catálogo gof", "catalogo gof", "rfc", "iana", "ieee", "docker")) else ("propuesta" if any(token in str((record.get("answer_key") or {}).get("document") or "").lower() for token in ("propuesta", "gemini")) else "tribunal"),
        }
        for question in record.get("questions") or []:
            if question.get("reserve") and question.get("number") not in reservas_activadas:
                continue
            qid = question.get("id")
            choice = question.get("c")
            fingerprint = normalize(question["e"])
            row = (by_id.get(qid)
                   or by_position.get((exam_id, question.get("number")))
                   or by_stem.get(fingerprint)
                   )
            if question.get("number") in numeros_anulados:
                if row is not None:
                    anuladas.add(row["id"])
                continue
            hold = (question.get("evidence") or {}).get("hold_reason")
            if not key_valid(choice) and hold and record.get("status") == "cotejado":
                if row is not None:
                    anuladas.add(row["id"])
                issues["aportes_retenidos"].append([qid, hold])
                continue
            if not key_valid(choice) or not aportes_options(question):
                continue
            topic = question.get("topic") or chapter_topic
            if row is None:
                row = {"id": qid, "e": question["e"], "o": question["o"], "b": question.get("block") or "cyl",
                       "f": title, "cl": cl, "y": str(exercise.get("date") or "")[:4], "exam": exam_id,
                       "examOrder": question.get("number"), "keyStatus": state,
                       "evidence": question.get("evidence")}
                additions.append(row)
                by_id[qid] = row
                by_position[(exam_id, question["number"])] = row
            row.update(c=choice, cl=cl, proof=proof, exam=exam_id, examOrder=question.get("number"),
                       keyStatus=state)
            if Path(str(row.get("f", "")).lower().removeprefix("web:")).stem in aliases:
                row["f"] = title
            if str(question.get("number")) in (plantilla.get("corrections") or {}):
                row["rectificadaPorTribunal"] = True
            if adams_section:
                row["b"] = adams_section[1]
            elif question.get("block") in BLOCKS:
                row["b"] = question["block"]
            if record.get("status") == "cotejado":
                row["e"] = question["e"]
                row["o"] = list(question["o"])
            if topic:
                row.update(t=topic, topicFixed=True)
            if question.get("outsideProgram"):
                row.update(t=None, topicFixed=True, outsideProgram=True)
            if question.get("x"):
                row["xa"] = question["x"]
            if question.get("pdfSection"):
                row["pdfSection"] = question["pdfSection"]
            if question.get("code"):
                row["code"] = question["code"]
            if question.get("collectionRef"):
                row["collectionRef"] = question["collectionRef"]
            if str(question.get("reference") or "").startswith("https://"):
                row["reference"] = question["reference"]
            contexts = record.get("contexts") or {}
            if question.get("context") and str(question["context"]) in contexts:
                row["context"] = contexts[str(question["context"])]
            if (record.get("source") or {}).get("url"):
                row["examUrl"] = record["source"]["url"]
            if (record.get("answer_key") or {}).get("url"):
                row["keyUrl"] = record["answer_key"]["url"]
    ids_existentes = {b["id"] for b in bank}
    filas = bank + [row for row in additions if row["id"] not in ids_existentes]
    return [row for row in filas if row["id"] not in anuladas and
            Path(str(row.get("f", "")).lower().removeprefix("web:")).stem not in superseded_stems], exam_meta


FIGURES = {}


FIGURE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")


def manifest_figures():
    """Manifiesto de figuras del carril de temario, agrupado por tema."""
    path = APORTES / "temario" / "figuras" / "manifest.json"
    grouped = {}
    if path.exists():
        for figure in load(path).get("figuras", []):
            grouped.setdefault(figure.get("tema"), []).append(figure)
    return grouped


def collect_figures():
    """Reúne las figuras cotejadas (manifiesto + ficha) y las deja listas para publicar."""
    manifest = manifest_figures()
    items = {}
    for folder in (D / "estudio-fichas", D / "fondo" / "aportes" / "temario"):
        for path in sorted(folder.glob("*.json")):
            edit = load(path)
            topic = edit.get("topic")
            if not topic or edit.get("status") != "cotejado":
                continue
            rows, seen = [], set()
            for figure in manifest.get(topic, []) + list(edit.get("figuras") or []):
                source = figure.get("archivo")
                if not source:
                    continue
                key = figure.get("id") or Path(str(source)).name
                if key in seen:
                    continue
                seen.add(key)
                if not str(source).lower().endswith(FIGURE_EXT):
                    text_path = D / "fondo" / "aportes" / "temario" / source
                    if text_path.exists() and str(source).lower().endswith((".md", ".txt")):
                        rows.append({"id": figure.get("id"), "src": None,
                                     "text": text_path.read_text(encoding="utf-8-sig").strip(),
                                     "pie": figure.get("pie") or "", "alt": figure.get("alt") or "",
                                     "fuente": figure.get("fuente_editable"), "page": figure.get("pagina"),
                                     "estado": figure.get("estado"), "published": True})
                    continue
                candidate = D / "fondo" / "aportes" / "temario" / source
                if not candidate.exists():
                    candidate = folder / source
                if candidate.suffix.lower() in (".jpg", ".jpeg"):
                    lighter = candidate.with_suffix(".webp")
                    if lighter.exists() and lighter.stat().st_size < candidate.stat().st_size:
                        candidate = lighter
                origin = str(figure.get("fuente_editable") or figure.get("fuente") or "")
                if re.match(r"^(?:[A-Za-z]:[\\/]|/)", origin):
                    origin = Path(origin).name
                rows.append({
                    "id": figure.get("id"),
                    "src": "figuras/" + candidate.name,
                    "pie": figure.get("pie") or "",
                    "alt": figure.get("alt") or figure.get("pie") or "",
                    "fuente": origin,
                    "page": figure.get("pagina"),
                    "estado": figure.get("estado"),
                    "published": candidate.exists(),
                    "_from": str(candidate),
                })
            if rows:
                items[topic] = rows
    return items


def page_ranges(pages):
    """Comprime una lista de páginas en rangos legibles."""
    values = sorted({int(page) for page in pages if isinstance(page, int) or str(page).isdigit()})
    if not values:
        return ""
    chunks, start, previous = [], values[0], values[0]
    for value in values[1:]:
        if value == previous + 1:
            previous = value
            continue
        chunks.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = value
    chunks.append(str(start) if start == previous else f"{start}-{previous}")
    return ", ".join(chunks)


def suspect_summary(row):
    """Resume las páginas de asignación dudosa de una ficha."""
    doubts = [item for item in (row.get("paginas_dudosas") or []) if isinstance(item, dict)]
    if not doubts:
        return {"count": 0, "byConfidence": {}, "sample": []}
    confidence = defaultdict(int)
    for item in doubts:
        confidence[str(item.get("confianza") or "sin determinar")] += 1
    return {
        "count": len(doubts),
        "byConfidence": dict(confidence),
        "sample": ["%s p. %s" % (item.get("lote") or "lote", item.get("page")) for item in doubts[:6]],
    }


def temario_extras(materials):
    """Metadatos de ficha y texto en revisión de las candidatas (sin rutas locales)."""
    for folder in (D / "estudio-fichas", D / "fondo" / "aportes" / "temario"):
        for path in sorted(folder.glob("*.json")):
            edit = load(path)
            topic = edit.get("topic")
            if not topic:
                continue
            block = topic.split("-", 1)[0]
            entry = materials.setdefault(block, {}).setdefault(topic, {})
            status = edit.get("status")
            text = clean_text(edit.get("text") or "")
            def source_row(source):
                locator = str(source.get("locator") or "")
                url = locator.split(",")[0].strip() if locator.startswith("http") else None
                return {"label": source.get("label") or "Fuente",
                        "pages": page_ranges(source.get("pages") or []),
                        "count": len(source.get("pages") or []),
                        "url": url if url and url.startswith("https://") else None}

            sources, seen_sources = [], set()
            for source in list(edit.get("sources") or []) + list(edit.get("sources_extra") or []):
                row = source_row(source)
                key = (row["label"], row["url"], row["pages"])
                if key in seen_sources:
                    continue
                seen_sources.add(key)
                sources.append(row)
            official = [{"title": item.get("titulo") or item.get("title") or "Fuente oficial",
                         "edition": item.get("edicion") or item.get("version") or "",
                         "url": item.get("url") if str(item.get("url") or "").startswith("https://") else None}
                        for item in edit.get("fuentes_oficiales") or []]
            checks = (edit.get("cotejo") or {}).get("comprobaciones") or []
            cotejo = {"pages": len(set((edit.get("cotejo") or {}).get("paginas") or [])),
                      "checks": len(checks), "items": checks[:8]} if checks else None
            entry.update({
                "status": status,
                "reviewed": status == "cotejado",
                "updated": edit.get("updated") or edit.get("actualizado"),
                "coverage": edit.get("cobertura"),
                "pending": [item for item in (edit.get("pending") or []) if isinstance(item, str)],
                "sourcesDetail": sources,
                "officialSources": official,
                "cotejo": cotejo,
                "suspectPages": suspect_summary(edit),
                "hasCase": "## Caso práctico" in text,
            })
            if status == "candidato" and text and not entry.get("long"):
                entry["long"] = {
                    "title": edit.get("title") or topic,
                    "text": text,
                    "source": " · ".join(item["label"] for item in sources if item["label"]) or "Opofuente",
                    "review": True,
                }
    return materials


def publish_figures(figures):
    import shutil as _shutil
    (OUT / "figuras").mkdir(parents=True, exist_ok=True)
    files, rows = [], []
    for topic, figures_of_topic in figures.items():
        for figure in figures_of_topic:
            if figure.get("published") and figure.get("src"):
                destination = OUT / "figuras" / Path(figure["src"]).name
                _shutil.copyfile(figure.pop("_from"), destination)
                files.append(Path(figure["src"]).name)
            else:
                figure.pop("_from", None)
            rows.append(figure)
    return sorted(set(files))


def publish_case_figures(targets):
    source = ROOT / "biblioteca" / "recursos" / "figuras-casos"
    manifest = source / "manifest.json"
    references = load(manifest) if manifest.is_file() else {}
    bank_assets = (ROOT / "biblioteca" / "fuentes" / "github" /
                   "AcidClawX41__OpoTAI-Entrenador-Oposicion-TAI" / "data" / "banks" / "assets").resolve()
    linked_asset = re.compile(r"(?<=\]\()assets/[a-z0-9-]+/[a-z0-9._-]+\.(?:png|jpe?g|webp|gif|svg)(?=\))", re.I)
    filenames = set()
    published = {}

    def copy(asset):
        if asset not in published:
            content = asset.read_bytes()
            unique = f"{asset.stem}-{sha256(content).hexdigest()[:12]}{asset.suffix.lower()}"
            destination = OUT / "figuras" / unique
            if not destination.exists():
                atomic_json(destination, content)
            published[asset] = unique
            filenames.add(unique)
        return published[asset]

    def linked(match):
        asset = (bank_assets / match[0].removeprefix("assets/")).resolve()
        if not asset.is_relative_to(bank_assets) or not asset.is_file():
            return match[0]
        return "figuras/" + copy(asset)

    for target in targets:
        context = target.get("context")
        if context:
            target["context"] = linked_asset.sub(linked, context)
        for item in references.get(target["id"], []):
            name = item["file"]
            if not re.fullmatch(r"[a-z0-9-]+\.(?:png|jpe?g|webp)", name):
                raise ValueError(f"Nombre de imagen de supuesto no válido: {name}")
            figure = f"![{item['caption']}](figuras/{copy(source / name)})"
            target["context"] = "\n\n".join(part for part in (target.get("context"), figure) if part)
    return sorted(filenames)


def supplement_rows():
    """Suplementos de explicación o clave para preguntas del banco histórico."""
    entries = {}
    path = APORTES / "preguntas" / "suplementos.json"
    if path.exists():
        entries = {entry["id"]: entry for entry in load(path).get("entries", []) if entry.get("id")}
    extra = APORTES / "preguntas" / "suplementos-editoriales.json"
    if extra.exists():
        for entry in load(extra).get("entries", []):
            if not entry.get("id"):
                continue
            current = dict(entries.get(entry.get("id")) or {})
            if entry.get("x"):
                current["x"] = entry["x"]
            for field in ("topic", "reference", "pdfSection"):
                if entry.get(field):
                    current[field] = entry[field]
            if isinstance(entry.get("c"), int):
                current["c"] = entry["c"]
            entries[entry["id"]] = current
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sin-publicar", action="store_true", help="actualiza la auditoría sin generar datos web")
    args = parser.parse_args()
    original = load(D / "preguntas.js")
    verified = {}
    for row in load(D / "estudio-ocr-cotejado.json"):
        if not options_valid(row) or not key_valid(row.get("c")):
            raise ValueError(f"Pregunta cotejada inválida: {row['id']}")
        verified[row["id"]] = row | {
            "b": "b1", "t": "b1-t01", "cl": "fuente",
            "f": "Cuestionarios ADAMS · tema 1 · foto 0010 · solución 0046",
        }
    canonical_ids = {p["id"] for p in original}
    bank = [verified.get(p["id"], p) if not key_valid(p.get("c")) else p for p in original]
    bank.extend(p for qid, p in verified.items() if qid not in canonical_ids)
    exam_file = D / "fondo" / "cyl-soporte-examen-2026.json"
    release = load(exam_file) if exam_file.exists() else {}
    bank, corrected_keys, exam_additions, dropped_exam_rows = add_definitive_exam(bank, release)
    anchors = load(D / "anclas.json")
    topics, sections, programs = reading_material()
    catalogo_pdf = temas_pdf(ROOT, load)
    for topic in catalogo_pdf:
        topics.setdefault(topic["studyTopic"], {"title": topic["title"], "summary": topic["scope"]})
    materials = library_material(D, topics, sections, normalize, clean_text, load)
    figures = collect_figures()
    for topic, rows in figures.items():
        materials.setdefault(topic.split("-", 1)[0], {}).setdefault(topic, {})["figures"] = rows
    temario_extras(materials)
    concept_notes = load(D / "estudio-conceptos.json")
    reviewed = load(D / "estudio-correcciones.json")
    sources = {}
    source_names = ["explicaciones_banco.json", "estudio-claude.json", "estudio-codex.json",
                    "estudio-glm.json", "explicaciones_codex.json", "explicaciones_codex2.json",
                    "explicaciones_codex3.json", "explicaciones_codex4.json", "explicaciones_glm.json"]
    for name in source_names:
        path = D / name
        if path.exists():
            sources[name] = load(path)
    issues = defaultdict(list)
    hold_file = D / "fondo" / "cotejo-hold.json"
    bank, aportes_exams = merge_aportes(bank, issues)
    if hold_file.exists():
        held = set(load(hold_file).get("ids") or [])
        if held:
            bank = [row for row in bank if row.get("id") not in held]
            issues.setdefault("en_cotejo", []).extend(sorted(held))
    supplements = supplement_rows()
    review_path = APORTES / "preguntas" / "revision-banco.json"
    editorial_review = {entry["id"]: entry for entry in load(review_path)["entries"]} if review_path.exists() else {}
    for row in bank:
        extra = supplements.get(row["id"])
        if not extra:
            continue
        if key_valid(extra.get("c")) and key_valid(row.get("c")) and row["c"] != extra["c"]:
            issues["suplemento_conflicto"].append([row["id"], row["c"], extra["c"]])
            continue
        if extra.get("topic") in topics:
            row.update(t=extra["topic"], topicFixed=True)
        if not row.get("rectificadaPorTribunal") and isinstance(extra.get("x"), str) and extra["x"].strip():
            row["xa"] = extra["x"]
            if row.get("keyStatus") != "definitiva":
                row["keyStatus"] = extra.get("key_status") or row.get("keyStatus")
            if str(extra.get("reference") or "").startswith("https://"):
                row["reference"] = extra["reference"]
            if isinstance(extra.get("pdfSection"), str) and extra["pdfSection"].strip():
                row["pdfSection"] = extra["pdfSection"]
        if key_valid(extra.get("c")):
            row.update(c=extra["c"], cl="oficial")
    corrections_path = APORTES / "preguntas" / "correcciones-editoriales.json"
    if corrections_path.exists():
        corrections = {item["id"]: item for item in load(corrections_path).get("entries", []) if item.get("id") and key_valid(item.get("c"))}
        for row in bank:
            item = corrections.get(row["id"])
            if not item or row.get("rectificadaPorTribunal"):
                continue
            if "o" in item:
                candidate = {"o": item["o"]}
                if not (options_valid(candidate) or (row.get("exam") and aportes_options(candidate))) \
                        or item["c"] >= len(item["o"]):
                    raise ValueError(f"Opciones inválidas en la corrección editorial de {row['id']}")
                row["o"] = item["o"]
            if item.get("e"):
                row["e"] = item["e"]
            if row.get("c") != item["c"]:
                issues.setdefault("correccion_editorial", []).append([row["id"], row.get("c"), item["c"], item.get("note") or ""])
            row["c"] = item["c"]
            if item.get("key_status") == "fuente":
                row.update(cl="fuente", keyStatus="fuente")
            if item.get("x"):
                row["xa"] = item["x"]
            if str(item.get("source") or "").startswith("https://"):
                row["reference"] = item["source"]
    footer = re.compile(r"\s*P[áa]gina\s+\d+\s+de\s+\d+\s*(?:PREGUNTAS\s+RESERVA)?\s*", re.I)
    footer_cleaned = []
    for row in bank:
        options = row.get("o")
        if not isinstance(options, list):
            continue
        changed = False
        cleaned_options = []
        for option in options:
            if isinstance(option, str) and footer.search(option):
                cleaned_options.append(footer.sub("", option).strip())
                changed = True
            else:
                cleaned_options.append(option)
        if changed:
            row["o"] = cleaned_options
            footer_cleaned.append(row["id"])
    if footer_cleaned:
        issues["pie_de_pagina_limpiado"] = footer_cleaned
    issues["corregidas_por_plantilla_definitiva"].extend(corrected_keys)
    issues["retiradas_por_plantilla_definitiva"].extend(dropped_exam_rows)
    questions = defaultdict(list)
    exam_counts = Counter()
    topic_counts = Counter()
    exam_names = {}
    seen = set()
    candidates = defaultdict(list)
    quarantined_stems = defaultdict(list)
    for p in bank:
        qid = p["id"]
        if qid in seen:
            issues["id_duplicado"].append(qid)
            continue
        seen.add(qid)
        if (p.get("v") == 0 and not p.get("exam")) \
                or not (options_valid(p) or (p.get("exam") and aportes_options(p))) \
                or not p.get("e", "").strip():
            issues["cuarentena_estructural"].append(qid)
            if p.get("e"):
                quarantined_stems[normalize(p["e"])].append(qid)
            continue
        c = p.get("c")
        editorial = aportes_exams.get(p.get("exam"), {}).get("keyOrigin") == "editorial"
        official = p.get("cl") == "oficial" and key_valid(c) and not editorial
        proof = "oficial" if official else "fuente" if editorial and key_valid(c) else (
            p.get("cl") if p.get("cl") in ("propuesta", "fuente") else "sin verificar"
        )
        x = p.get("xa") or (p.get("x", "") if proof == "fuente" else "")
        correction = reviewed.get(qid)
        if correction and official and correction["c"] == c:
            if not p.get("xa"):
                x = correction["x"]
            if "e" in correction:
                p = p | {"e": correction["e"]}
        for label, data in sources.items():
            entry = data.get(qid, {})
            choice, prose = entry.get("c"), entry.get("x")
            if not key_valid(choice) or not isinstance(prose, str) or not prose.strip():
                continue
            if key_valid(c) and choice != c:
                issues["discrepancias"].append([qid, label, c, choice])
                continue
            letter = selected_letter(prose)
            if letter is not None and letter != choice:
                issues["texto_contradictorio"].append([qid, label, choice, letter])
                continue
            if not key_valid(c):
                c, proof = choice, "propuesta"
            if not x:
                x = prose.strip()
            break
        editorial_entry = editorial_review.get(qid, {})
        editorial_topic = None
        if editorial_entry:
            if (editorial_entry.get("e") == p["e"] and editorial_entry.get("o") == p["o"]
                    and editorial_entry.get("clave_cotejada") == c and not p.get("outsideProgram")):
                if editorial_entry.get("topic") in topics and not p.get("topicFixed"):
                    editorial_topic = editorial_entry["topic"]
                    p = p | {"t": editorial_topic, "topicFixed": True}
                    p.pop("pdfSection", None)
                if editorial_entry.get("x") and not p.get("rectificadaPorTribunal"):
                    x = editorial_entry["x"]
            else:
                issues["revision_banco_desactualizada"].append(qid)
        if not key_valid(c):
            issues["sin_clave"].append(qid)
        if not x:
            issues["sin_explicacion"].append(qid)
        elif NEGATIVE.search(p["e"]) and not NEGATIVE.search(x):
            issues["revisar_polaridad"].append(qid)
        p, moved = align_legacy_tai(p)
        if moved:
            issues["tai_tema_historico"].append([qid, *moved])
        tags = [concept for concept in CONCEPTS if re.search(concept[1], p["e"], re.I)]
        if re.search(r"1600[-_ ]preguntas[-_ ]constituci", str(p.get("f", "")), re.I):
            constitution = next(c for c in CONCEPTS if c[0] == "constitucion")
            if constitution not in tags:
                tags.append(constitution)
        targets = {target for _, _, _, target in tags if target}
        exact_topic = next(iter(targets)) if len(targets) == 1 else None
        old = anchors.get(qid, {})
        theory = (p.get("t") if moved or editorial_topic else
                  None if p.get("outsideProgram") else choose_theory(p, old, tags, topics, sections, concept_notes))
        if theory in topics and not (topics[theory].get("text") or topics[theory].get("summary")
                                     or topics[theory].get("url") or topics[theory].get("program")):
            theory = None
        if not theory:
            issues["sin_temario_relacionado"].append(qid)
        raw_block = str(p.get("b") or "sin").lower()
        block = raw_block if raw_block in BLOCKS else "sin"
        if exact_topic and block not in ("c1", "cyl") and not moved:
            block = exact_topic.split("-", 1)[0]
        elif block not in ("c1", "cyl") and len(tags) == 1 and tags[0][0] in ("ods", "sir", "eni", "regimen", "clave"):
            block = "b1"
        question = {"id": qid, "e": p["e"], "o": p["o"], "f": source_label(p), "b": block}
        if p.get("outsideProgram"):
            question["outsideProgram"] = True
        if (year := re.fullmatch(r"(?:19|20)\d{2}", str(p.get("y") or ""))):
            question["year"] = int(year[0])
        if p.get("context"):
            question["context"] = p["context"]
        if key_valid(c):
            question.update(c=c, proof=proof)
            question["keyState"] = key_state(proof, p.get("keyStatus"))
        if x:
            question["x"] = x
        if p.get("reference"):
            question["reference"] = p["reference"]
        if p.get("pdfSection"):
            question["pdfSection"] = p["pdfSection"]
        if p.get("code"):
            question["code"] = p["code"]
        if p.get("collectionRef"):
            question["collectionRef"] = p["collectionRef"]
        if theory:
            question["theory"] = theory
        topic = p.get("t") if p.get("topicFixed") else ((p.get("t") if p.get("official_exam") else None) or exact_topic or p.get("t"))
        if topic in topics:
            topic_block = topic.split("-", 1)[0]
            adams_mock = qid.startswith("adams-cuestionarios-simulacro-") and topic_block in {"b1", "b2", "b3", "b4"}
            if topic_block in BLOCKS and (block not in ("c1", "cyl", "sin") or adams_mock):
                block = question["b"] = topic_block
            question["t"] = topic
            if key_valid(c):
                topic_counts[topic] += 1
        if tags:
            question["tags"] = [tag[0] for tag in tags]
        source = str(p.get("f") or "")
        if key_valid(c) and p.get("exam"):
            exam_id = p["exam"]
            exam_counts[exam_id] += 1
            exam_names.setdefault(exam_id, exam_id)
            question.update(exam=exam_id, examOrder=p.get("examOrder") or exam_counts[exam_id])
            if p.get("keyStatus"):
                question["keyStatus"] = p["keyStatus"]
            if p.get("examUrl"):
                question["sourceUrl"] = p["examUrl"]
            if str(p.get("keyUrl") or "").startswith("https://"):
                question["keyUrl"] = p["keyUrl"]
        elif official and p.get("official_exam"):
            exam_id = p["official_exam"]
            exam_counts[exam_id] += 1
            exam_names[exam_id] = source
            question.update(exam=exam_id, examOrder=p["order"], sourceUrl=p["source_url"])
        elif official and (source.startswith("web:") or re.search(r"_(?:ejer|pre)_.*(?:\d{4}|\.pdf)", source, re.I)):
            exam_counts[source] += 1
            exam_names[source] = f"{source_label(p)} · {p['y']}" if p.get("y") and str(p["y"]) not in source else source_label(p)
            question["exam"] = source
            question["examOrder"] = exam_counts[source]
        questions[block].append(question)
        stem = normalize(p["e"])
        key = stem, tuple(sorted(normalize(o) for o in p["o"]))
        candidates[key].append(question)

    valid_stems = defaultdict(list)
    for fingerprint, group in candidates.items():
        if fingerprint[0] in quarantined_stems:
            valid_stems[fingerprint[0]].extend(q["id"] for q in group if "c" in q)
        if len(group) < 2:
            continue
        key = sha256(encode(fingerprint)).hexdigest()[:16]
        for question in group:
            question["studyKey"] = key
        issues["preguntas_equivalentes"].append([q["id"] for q in group])
        choices = {normalize(q["o"][q["c"]]) for q in group if "c" in q}
        if len(choices) > 1:
            issues["equivalentes_con_claves_distintas"].append([q["id"] for q in group if "c" in q])
    for stem, repaired in valid_stems.items():
        if repaired:
            issues["cuarentena_con_enunciado_en_otra_fuente"].extend([qid, repaired] for qid in quarantined_stems[stem])

    def comparacion_2024(q):
        return tuple(normalize(value).replace(" ", "") for value in (q["e"], *q["o"]))

    modelo_a = {comparacion_2024(q): q for rows in questions.values() for q in rows
                if q.get("exam") == "tai-li-2024-modelo-a" and q.get("keyState") == "definitiva"}
    modelo_b = [(rows, q) for rows in questions.values() for q in rows
                if q.get("exam") == "tai-li-2024-modelo-b" and q.get("keyState") == "definitiva"]
    for rows, q in modelo_b:
        paired = modelo_a.get(comparacion_2024(q))
        if not paired or paired["c"] != q["c"]:
            continue
        key = paired.get("studyKey") or sha256(encode(signature(paired))).hexdigest()[:16]
        paired["studyKey"] = q["studyKey"] = key
        if paired.get("t") and not q.get("t"):
            q["t"] = paired["t"]
            topic_counts[q["t"]] += 1
        for field in ("x", "theory", "pdfSection", "tags"):
            if field in paired and field not in q:
                q[field] = paired[field]
        if q.get("t") == paired.get("t") and q["b"] != paired["b"]:
            rows.remove(q)
            q["b"] = paired["b"]
            questions[q["b"]].append(q)

    for raw in load(D / "supuestos_bank.json"):
        issues["casos_de_origen_revisados"].append(raw["fichero"])
    cases = load(D / "estudio-casos.json")
    for case in cases:
        for question in case["questions"]:
            if not options_valid(question) or not key_valid(question.get("c")):
                raise ValueError(f"Pregunta de supuesto inválida: {question['id']}")
            question.update(f="Enunciados de subnetting (2017–2022) · adaptación cotejada",
                            b="casos", theory="b4-t07", proof="propuesta")
    photo_file = D / "fondo" / "supuestos-fotos.json"
    if photo_file.exists():
        raw_cases = {str(row["case"]): row for row in load(photo_file)}
        for case_id, edition in load(D / "estudio-supuestos-fotos.json").items():
            questions_from_photos = []
            for n, explanation in edition["questions"].items():
                matches = [q for q in raw_cases[case_id]["questions"] if q["number"] == int(n) and q.get("paired_key")]
                if not matches:
                    raise ValueError(f"Coteja el supuesto {case_id}, pregunta {n}: sin coincidencias.")
                if len({m["paired_key"]["c"] for m in matches}) > 1 \
                        or len({normalize(m["e"])[:80] for m in matches}) > 1:
                    raise ValueError(f"Coteja el supuesto {case_id}, pregunta {n}: copias discrepantes.")
                q = max(matches, key=lambda m: sum(len(option) for option in m["o"]))
                key = q["paired_key"]
                questions_from_photos.append({"id": f"sup-foto-{case_id}-{n}", "e": explanation.get("e", q["e"]),
                                              "o": q["o"], "c": key["c"], "x": explanation["x"], "b": "casos",
                                              "theory": explanation["theory"], "proof": "fuente",
                                              "f": f"ADAMS · supuesto {case_id} · {q['page']} · solución {key['page']}"})
                if explanation.get("topic") in topics:
                    questions_from_photos[-1]["t"] = explanation["topic"]
            cases.append({"id": f"sup-foto-{case_id}", "title": edition["title"], "context": edition["context"],
                          "questions": questions_from_photos})

    ampliar_casos(cases, questions, ROOT, load, options_valid, key_valid)
    # Las ediciones antiguas «sup-foto-N» adaptaban el supuesto N del tomo de Sistemas; cuando el
    # supuesto está cotejado entero con su solucionario, la adaptación sobra y se retira.
    sustituidos = {c["id"] for c in cases if c["id"].startswith("sup4-supuesto-") and c.get("complete")}
    cases[:] = [c for c in cases
                if not (m := re.fullmatch(r"sup-foto-(\d+)", c["id"]))
                or f"sup4-supuesto-{int(m[1]):02}" not in sustituidos]
    # Un enunciado de código largo solo tiene sentido dentro de su supuesto: copiarlo en cada pregunta
    # suelta multiplicaría el tamaño de los bancos. Esas preguntas se sirven únicamente desde el caso.
    for rows in questions.values():
        for q in [q for q in rows if str(q.get("exam", "")).startswith(PREFIJOS_ADAMS)
                  and len(q.get("context") or "") > LIMITE_CONTEXTO_BANCO]:
            rows.remove(q)
            if q.get("t"):
                topic_counts[q["t"]] -= 1
            exam_counts[q["exam"]] -= 1
    revision_x = APORTES / "explicaciones-revisadas.json"
    edits = load(revision_x) if revision_x.exists() else {}
    revision_fuentes = APORTES / "preguntas" / "explicaciones-fuentes-primarias.json"
    if revision_fuentes.exists():
        edits.update(load(revision_fuentes))
    repository, repository_cases, repository_figures, repo_report = import_collection(
        ROOT, OUT, chunk, atomic_json, signature, normalize, questions, cases, edits)
    cases.extend(repository_cases)
    completadas = completar_casos(cases, ROOT, load, options_valid, key_valid)
    corto = sorted(c["id"] for c in cases if 0 < len(c["questions"]) < 20)
    if corto:
        issues["supuestos_con_menos_de_20_preguntas"] = corto
    if repo_report:
        atomic_json(ROOT / "informes" / "aporte-haddouche.json", encode(repo_report))
        for tid, meta in repository["topics"].items():
            topic_counts[tid] += meta["count"]
        for rows in questions.values():
            for row in rows:
                if row.get("collectionAuthor") == "haddouche":
                    row["tags"] = [key for key, pattern, _, topic in CONCEPTS
                                   if (topic is None or topic == row["t"]) and re.search(pattern, row["e"], re.I)]
    for tema, q in incorporar_practica_por_tema(questions, catalogo_pdf, ROOT, load, options_valid, key_valid):
        topics.setdefault(q["t"], {"title": tema["title"], "summary": tema["scope"]})
        topic_counts[q["t"]] += 1
    nuevo = next((tema for tema in catalogo_pdf if tema["id"] == "b2-t06"), None)
    if nuevo:
        topics.setdefault(nuevo["id"], {"title": nuevo["title"], "summary": nuevo["scope"]})
        publicados = {q["id"] for q in questions["b2"]}
        for case in cases:
            if case.get("category") != "TAI 2026":
                continue
            for q in case["questions"]:
                if q.get("t") == nuevo["id"] and q["id"] not in publicados:
                    q.update(b="b2", theory=nuevo["id"])
                    questions["b2"].append(q)
                    publicados.add(q["id"])
                    topic_counts[nuevo["id"]] += 1
    revision_pdf = APORTES / "temario" / "vinculos-pdf-revisados.json"
    if revision_pdf.exists():
        revisados = load(revision_pdf)
        por_tema = {t["id"]: t for t in catalogo_pdf}
        for rows, q in [(rows, q) for rows in questions.values() for q in rows if q["id"] in revisados]:
            ficha = revisados[q["id"]]
            if ficha.get("otro_programa"):
                q["outsideProgram"] = True
                continue
            tema = por_tema[ficha["tema"]]
            if q.get("t") != tema["studyTopic"]:
                if q.get("t"):
                    topic_counts[q["t"]] -= 1
                topic_counts[tema["studyTopic"]] += 1
            q.update(t=tema["studyTopic"], theory=tema["studyTopic"], pdfTopic=tema["id"])
            if ficha.get("apartado") and any(s["heading"] == ficha["apartado"] for s in tema["sections"]):
                q["pdfSection"] = ficha["apartado"]
            if ficha.get("bloque", q["b"]) != q["b"]:
                rows.remove(q)
                q["b"] = ficha["bloque"]
                questions[q["b"]].append(q)
    test_rows = [q for rows in questions.values() for q in rows]
    case_rows = [q for case in cases for q in case["questions"]]
    if edits:
        for q in test_rows:
            aplicar_revision(q, edits)
        for case in cases:
            for q in case["questions"]:
                aplicar_revision(q, edits, case.get("context") or "")
    opciones_archivo = APORTES / "opciones-incorrectas.json"
    if opciones_archivo.exists():
        motivos = load(opciones_archivo)
        for q in test_rows:
            aplicar_opciones(q, motivos)
        for case in cases:
            for q in case["questions"]:
                aplicar_opciones(q, motivos, case.get("context") or "")
    previous_topics = [q.get("t") for q in test_rows]
    pdf_coverage, pdf_pending = asignar_pdf(test_rows, case_rows, catalogo_pdf, signature, normalize)
    suggest_pages(ROOT, catalogo_pdf, [*test_rows, *case_rows], normalize)
    examenes_temario = examenes_en_temario(ROOT, catalogo_pdf, [*test_rows, *case_rows], normalize)
    for kind, bank_rows in (("tests", test_rows), ("supuestos", case_rows)):
        pdf_coverage[kind]["pagina_sugerida"] = sum("pdfHint" in q for q in bank_rows)
    for old, q in zip(previous_topics, test_rows):
        if old != q.get("t"):
            if old:
                topic_counts[old] -= 1
            topic_counts[q["t"]] += 1
    pdf_ids = {key for topic in catalogo_pdf for key in (topic["id"], topic["studyTopic"])}
    atomic_json(ROOT / "informes" / "cobertura-temario-preguntas.json",
                encode({"resumen": pdf_coverage, "pendientes": pdf_pending}))
    counts = {
        "origen": len(original), "altas_ocr": len(verified.keys() - canonical_ids), "altas_examen_cyl": exam_additions,
        "registros_ocr_cotejados": sum(q.get("proof") == "fuente" and not q.get("collectionAuthor")
                                     and aportes_exams.get(q.get("exam"), {}).get("keyOrigin") != "editorial"
                                     for rows in questions.values() for q in rows),
        "cuarentena": len(issues["cuarentena_estructural"]),
        "estructura_valida": sum(map(len, questions.values())),
        "con_clave": sum("c" in q for rows in questions.values() for q in rows),
        "con_explicacion": sum("x" in q for rows in questions.values() for q in rows),
        "con_clave_oficial": sum(q.get("proof") == "oficial" for rows in questions.values() for q in rows),
        "con_temario": sum("theory" in q for rows in questions.values() for q in rows),
        "casos": len(cases), "preguntas_de_casos_con_clave": sum("c" in q for case in cases for q in case["questions"]),
    }
    atomic_json(REPORT, encode({"counts": counts, "issues": dict(issues)}))
    print(json.dumps(counts, ensure_ascii=False))
    if args.sin_publicar:
        return
    open_cases = []
    open_source = D / "fondo" / "practica-abierta.json"
    adams_completos = {c["id"] for c in cases if c["id"].startswith(PREFIJOS_ADAMS)
                      and ({q.get("examOrder") for q in c["questions"] if q.get("x")} == set(range(1, 41))
                           or c.get("complete"))}
    if open_source.exists():
        for case in (load(open_source).get("cases") or []):
            if (numero := re.fullmatch(r"abierto-(\d+)", case["id"])) and \
                    f"sup4-supuesto-{int(numero[1]):02}" in adams_completos:
                continue
            rows = [{"number": question.get("number"), "e": question.get("e"), "o": question.get("o") or [],
                     "solution": question.get("solution"), "topic": question.get("topic"),
                     **({"practiceBlock": question["practiceBlock"]} if question.get("practiceBlock") else {}),
                     **({"pdfSection": question["pdfSection"]} if question.get("pdfSection") else {})}
                    for question in (case.get("questions") or []) if question.get("e")]
            if not case.get("context") or (not rows and not case.get("guide")):
                continue
            open_cases.append({"id": case["id"], "title": case.get("title") or "Supuesto abierto",
                               "context": case["context"], "questions": rows,
                               "topic": case.get("topic"),
                               "guide": [item for item in (case.get("guide") or []) if isinstance(item, str)],
                               "sources": [{"label": item.get("label"), "url": item.get("url")}
                                           for item in (case.get("sources") or [])
                                           if str(item.get("url") or "").startswith("https://")],
                               "provenance": case.get("provenance")})
    number_cases(cases, open_cases)
    figure_targets = [*cases, *open_cases, *(q for case in cases for q in case["questions"]),
                      *(q for rows in questions.values() for q in rows)]
    figure_files = sorted(set(publish_figures(figures) + publish_case_figures(figure_targets) + repository_figures))
    blocks = []
    study_index = Counter()
    for bid, name in BLOCKS.items():
        rows = questions[bid]
        for q in rows:
            if "c" in q and q.get("keyState") != "sin_verificar" and not q.get("outsideProgram"):
                has_pdf = any(q.get(key) in pdf_ids for key in ("pdfTopic", "t", "theory"))
                study_index[(bid, q.get("t", ""), tuple(q.get("tags", [])), bool(q.get("x")), has_pdf)] += 1
        blocks.append({"id": bid, "name": name, "file": chunk(bid, rows),
                       "playable": sum("c" in q for q in rows),
                       "explained": sum("x" in q for q in rows)})
    EXAM_TITLES = {"web:TAI_A_ejer_1_libre_jcyl_2026":
                   "Técnicos Auxiliares de Informática · AGE · 2025 · modelo A (fichero rotulado jcyl)"}
    exams = [{"id": k, "title": EXAM_TITLES.get(k, exam_names[k]), "count": v}
             for k, v in exam_counts.items() if v >= 10]
    exams.sort(key=lambda e: e["title"].casefold())
    exam_blocks = {e["id"]: set() for e in exams}
    for bid, rows in questions.items():
        for q in rows:
            if q.get("exam") in exam_blocks:
                exam_blocks[q["exam"]].add(bid)
    for e in exams:
        e["blocks"] = sorted(exam_blocks[e["id"]])
        if e["id"] == release.get("id"):
            e.update(minutes=release["duration"], denom=release["denom"], keyUrl=release["answer_key"])
    for exam in exams:
        rows_of_exam = [q for rows in questions.values() for q in rows if q.get("exam") == exam["id"]]
        exam["keyCounts"] = dict(Counter(q.get("keyState") for q in rows_of_exam if q.get("keyState")))
    for record in aportes_records():
        exam_id = (record.get("app") or {}).get("exam_id")
        target = next((e for e in exams if e["id"] == exam_id), None)
        if target and (record.get("answer_key") or {}).get("annulled"):
            target["annulled"] = record["answer_key"]["annulled"]
        if target and (record.get("answer_key") or {}).get("reserve_used"):
            target["reserveUsed"] = record["answer_key"]["reserve_used"]
    present = {e["id"] for e in exams}
    for exam_id, meta in aportes_exams.items():
        target = next((e for e in exams if e["id"] == exam_id), None)
        if target is None:
            count = sum(1 for rows in questions.values() for q in rows if q.get("exam") == exam_id)
            if count < 5:
                continue
            target = {"id": exam_id, "title": f"{meta['title']} ({count})",
                      "count": count, "blocks": sorted({q["b"] for rows in questions.values()
                                                        for q in rows if q.get("exam") == exam_id})}
            exams.append(target)
        target["title"] = meta["title"]
        target["keyStatus"] = meta["keyStatus"]
        target["sourceUrl"] = meta["sourceUrl"]
        target["keyUrl"] = target.get("keyUrl") or meta["keyUrl"]
        if meta["decisionUrl"]:
            target["decisionUrl"] = meta["decisionUrl"]
        if meta["excluded"]:
            target["excluded"] = meta["excluded"]
        if meta["simulationNote"]:
            target["simulationNote"] = meta["simulationNote"]
        target["keyOrigin"] = meta.get("keyOrigin") or target.get("keyOrigin")
        target["date"] = meta.get("date")
        target["organizer"] = meta.get("organizer")
        if meta.get("programTopics"):
            target["programTopics"] = meta["programTopics"]
        if meta["minutes"]:
            target["minutes"] = meta["minutes"]
        if meta["denom"] is not None:
            target["denom"] = meta["denom"]
    for exam in exams:
        if exam.get("keyStatus"):
            continue
        rows_of_exam = [q for rows in questions.values() for q in rows if q.get("exam") == exam["id"]]
        # Sin registro cotejado (los web:* de solucionario descargado): la
        # clave no está verificada («propuesta»); el origen es el que
        # acreditan las preguntas (plantilla oficial si todas lo son).
        exam["keyStatus"] = "propuesta"
        exam["keyOrigin"] = ("tribunal" if rows_of_exam
                             and all(q.get("keyState") == "oficial_sin_etiqueta" for q in rows_of_exam)
                             else "propuesta")
    directory = {
        "schema": 1, "blocks": blocks, "counts": counts, "exams": exams,
        "convocatorias": load(D / "estudio-convocatorias.json"),
        "topics": [{"id": k, "title": v["title"], "count": topic_counts[k]} for k, v in topics.items()],
        "keyStates": dict(Counter(q.get("keyState") for rows in questions.values() for q in rows if q.get("keyState"))),
        "tags": {key: name for key, _, name, _ in CONCEPTS},
        "tagTopics": {key: topic or "b1" for key, _, _, topic in CONCEPTS},
        "studyIndex": [[*key, count] for key, count in study_index.items()],
        "pdfCoverage": pdf_coverage,
        "cases": [{"id": c["id"], "title": c["title"], "count": len(c["questions"]),
                   "gradable": sum("c" in q for q in c["questions"]),
                   **{k: c[k] for k in ("category", "route", "track", "partial", "excluded", "number", "studyTitle") if k in c}} for c in cases],
        "caseFile": chunk("casos", cases),
        "openFile": chunk("practica-abierta", open_cases) if open_cases else None,
        "openCases": [{"id": case["id"], "title": case["title"], "number": case["number"], "studyTitle": case["studyTitle"], "count": len(case["questions"]),
                       "solutionCount": sum(bool(row["solution"]) for row in case["questions"])} for case in open_cases],
        "theoryFile": chunk("temario", topics | concept_notes | {s["id"]: s for ss in sections.values() for s in ss}),
        "pdfTopics": catalogo_pdf,
        # El nombre empieza por «descarga-» porque el service worker solo admite en un paquete
        # los ficheros que siguen ese patrón (estudio-sw.mjs, CHUNK).
        "examenesFile": chunk("descarga-examenes-temario", examenes_temario) if examenes_temario else None,
        "pdfCollection": coleccion_pdf(ROOT, load),
        "repositoryCollection": repository,
        "pdfBase": "../biblioteca/",
        "glossary": load(D / "estudio-glosario.json"),
        "cylPrograms": [{k: program[k] for k in ("id", "title", "url")} for program in programs],
        "materialFiles": {block: chunk(f"material-{block}", rows) for block, rows in materials.items()},
        "materialCounts": {identifier: {"annexes": len(entry.get("annexes", [])),
                                         "long": bool(entry.get("long")),
                                         "figures": len(entry.get("figures", []))}
                           for rows in materials.values() for identifier, entry in rows.items()},
        "figureFiles": figure_files,
    }
    directory["downloads"] = build_downloads(ROOT, chunk, directory, questions, cases, open_cases,
                                             topics | concept_notes | {s["id"]: s for ss in sections.values() for s in ss})
    atomic_json(OUT / "indice.json", encode(directory))
    keep = {"indice.json", directory.get("caseFile"), directory.get("theoryFile"), directory.get("openFile"),
            directory.get("examenesFile")}
    keep.update(block.get("file") for block in directory.get("blocks") or [])
    keep.update((directory.get("materialFiles") or {}).values())
    keep.update(item["file"] for item in repository.get("topics", {}).values())
    keep.update("figuras/" + name for name in (directory.get("figureFiles") or []))
    keep.update(pack["file"] for pack in directory["downloads"])
    for root, _, files in os.walk(OUT):
        for name in files:
            path = Path(root) / name
            relative = path.relative_to(OUT).as_posix()
            if relative in {item for item in keep if item}:
                continue
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
