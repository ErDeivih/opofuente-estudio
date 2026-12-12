"""Prepara apartados, preguntas y repaso a partir del temario publicado."""
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
from math import log
import re
import unicodedata

from tex_a_html import despartir, vocabulario_despartir


INTRO = {"esquema y claves", "resumen esencial", "desarrollo del tema", "indice"}
STOP = re.compile(r"^(?:autoevaluacion|desarrollo completo|desarrollo:|test de practica|preguntas (?:del banco|del tema)|soluciones explicadas|prioridades de repaso)")
WORDS = set(("para como cada sobre entre desde puede pueden segun cuales cual tema tipo debe estas estos este "
             "esta principio concepto ejemplo gestion sistema sistemas desarrollo resumen parte administracion informacion "
             "aplicacion aplicaciones datos actual siguiente siguientes correcto correcta general uno una unos unas las "
             "los por con que del son hay mediante donde durante caso casos afirmacion afirmaciones opcion opciones "
             "respuesta respuestas senale indique indicar incorrecto incorrecta verdadero falsa falso software permite "
             "utiliza ambos otra otras otro otros todas todos ninguno ninguna nivel nombre texto pregunta opofuente").split())
BOXES = {
    (0.929, 0.957, 0.982): "Idea",        # opoidea
    (0.890, 0.933, 0.973): "Definición",  # definicion
    (0.992, 0.918, 0.918): "Trampa",      # trampa
    (1.000, 0.957, 0.851): "Dato clave",  # clave
    (0.949, 0.918, 0.969): "Mnemotecnia", # repaso
    (0.964, 0.942, 0.978): "Mnemotecnia",
    (0.118, 0.420, 0.220): "Recuerda",
}


def plain(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)).casefold()


def phrase(value):
    return " ".join(re.findall(r"[a-z0-9]+", plain(value)))


def heading(value):
    return re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", plain(value)).strip()


def normalize_title(value):
    return re.sub(r"\bTitulo\b", "Título", value)


def words(value):
    return {match for match in phrase(value).split() if len(match) >= 3 and not match.isdigit()} - WORDS


def brief(value, limit=400):
    clean = " ".join(value.split())
    if len(clean) <= limit:
        return clean
    stop = clean.rfind(". ", 55, limit)
    return clean[:stop + 1] if stop >= 0 else clean[:limit].rsplit(" ", 1)[0] + "…"


def anchor_id(title, seen):
    cabeza = heading(title)
    # cyl-e14 corrigió «sofware» por «software»: se conserva el id publicado
    # (y los de sus continuaciones) para no huérfanar el progreso guardado.
    if cabeza.startswith("resumen: administracion del sistema operativo y software de base"):
        cabeza = cabeza.replace("software", "sofware", 1)
    stem = sha256(cabeza.encode()).hexdigest()[:12]
    seen[stem] += 1
    return stem if seen[stem] == 1 else f"{stem}-{seen[stem]}"


def read_sections(biblioteca, topic, reading_pages):
    """Usa los destinos del PDF completo, incluidos sus saltos dentro de página."""
    import pymupdf

    with pymupdf.open(biblioteca / topic["pdf"]) as doc:
        toc = doc.get_toc(simple=False)
        start = topic.get("quickPage") or topic.get("overviewPage") or (toc[0][2] if toc else 1)
        if not reading_pages:
            stop = next((p for _, t, p, _ in toc if p > start and STOP.match(plain(t))), len(doc) + 1)
            reading_pages = range(start, min(stop, len(doc) + 1))
        reading_pages = sorted({p for p in reading_pages if 1 <= p <= len(doc)})
        if not reading_pages:
            return []
        marks = {}
        for level, title, page, info in toc:
            if page not in reading_pages or level > 2 or STOP.match(plain(title)):
                continue
            point = info.get("to")
            if point is None:
                continue
            pdf_page = doc[page - 1]
            # PyMuPDF devuelve los destinos nombrados de XeLaTeX en coordenadas PDF.
            if info.get("nameddest"):
                point = point * pdf_page.transformation_matrix
            y = point.y / pdf_page.rect.height
            marks[(page, round(y, 4))] = {"title": normalize_title(title), "terms": [], "level": level}
        for source in topic.get("sections", []):
            page, offset = source["page"], source["offset"]
            if page not in reading_pages:
                continue
            nearby = next((p for p, item in marks.items()
                           if p[0] == page and abs(p[1] - offset) <= .028
                           and heading(item["title"]) == heading(source["heading"])), None)
            key = nearby or (page, offset)
            marks[key] = {"title": normalize_title(marks.get(key, {}).get("title", source["heading"])),
                          "terms": source.get("terms", []), "source": source, "level": 1}
        # Los rótulos del esquema o del resumen que comparten destino se
        # integran en el apartado contiguo, sin producir un control vacío.
        points = sorted(marks)
        anchors = []
        for i, point in enumerate(points):
            item = marks[point]
            following = points[i + 1] if i + 1 < len(points) else None
            if plain(item["title"]) in INTRO and following and point[0] == following[0] and following[1] - point[1] < .11:
                continue
            if anchors and point[0] == anchors[-1][0] and point[1] - anchors[-1][1] < .042:
                original = marks[anchors[-1]]
                if item.get("source") and not original.get("source"):
                    anchors[-1] = point
                continue
            anchors.append(point)
        first_page = reading_pages[0]
        if not anchors or anchors[0][0] != first_page or anchors[0][1] > .18:
            marks[(first_page, 0)] = {"title": "Repaso de un vistazo", "terms": [], "level": 1}
            anchors.insert(0, (first_page, 0))
        extra = []
        for i, point in enumerate(anchors):
            end = anchors[i + 1][0] if i + 1 < len(anchors) else reading_pages[-1] + 1
            pages = [p for p in reading_pages if point[0] <= p < end]
            for part, page in enumerate(pages[4::4], 2):
                continuation = (page, 0)
                marks[continuation] = {"title": f"{marks[point]['title']} · continuación {part}", "terms": [], "level": 1}
                extra.append(continuation)
        anchors = sorted([*anchors, *extra])
        seen = Counter()
        sections = [{"id": anchor_id(marks[p]["title"], seen), "title": marks[p]["title"], "page": p[0],
                     "offset": p[1], "text": [], "essential": [], **marks[p]} for p in anchors]
        box_candidates = defaultdict(list)
        for number in reading_pages:
            page = doc[number - 1]
            height = page.rect.height
            blocks = page.get_text("dict", sort=True, flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
            for block in blocks:
                lines = []
                index = None
                for line in block.get("lines", []):
                    y = line["bbox"][1] / height
                    if not .057 <= y < .935:
                        continue
                    value = "".join(span["text"] for span in line["spans"]).strip()
                    if not value:
                        continue
                    target = max(0, bisect_right(anchors, (number, y + .003)) - 1)
                    if lines and target != index:
                        sections[index]["text"].append(lines)
                        lines = []
                    index = target
                    sections[index]["lastPage"] = number
                    lines.append(value)
                if lines:
                    sections[index]["text"].append(lines)
            for drawing in page.get_drawings():
                rec, fill = drawing["rect"], drawing["fill"]
                if not fill or rec.width < .58 * page.rect.width or rec.height < 13:
                    continue
                kind = BOXES.get(tuple(round(x, 3) for x in fill))
                if not kind:
                    continue
                clip = rec
                if kind == "Recuerda":
                    if rec.height <= 21:
                        continue
                    clip = pymupdf.Rect(rec.x0, rec.y0 + 13, rec.x1, rec.y1)
                text = brief(page.get_text(clip=clip, sort=True), 640)
                if len(text) > 24:
                    i = max(0, bisect_right(anchors, (number, rec.y0 / height + .003)) - 1)
                    box_candidates[i].append({"type": kind, "text": text})
            # «dato» tiene fondo blanco y un filetín del color de la plantilla.
            for drawing in page.get_drawings():
                rec, fill = drawing["rect"], drawing["fill"]
                if (not fill or tuple(round(x, 3) for x in fill) != (.620, .345, 0.0)
                        or not 1 <= rec.width <= 5 or rec.height < 20):
                    continue
                clip = pymupdf.Rect(rec.x1, rec.y0, page.rect.width - rec.x0, rec.y1)
                text = brief(page.get_text(clip=clip, sort=True), 640)
                if len(text) > 24:
                    i = max(0, bisect_right(anchors, (number, rec.y0 / height + .003)) - 1)
                    box_candidates[i].append({"type": "Dato clave", "text": text})
        for i, section in enumerate(sections):
            paragraphs = []
            for lines in section["text"]:
                if len(lines) == 1 and heading(lines[0]) == heading(section["title"]):
                    continue
                value = " ".join(lines)
                if value:
                    paragraphs.append(value)
            section["text"] = paragraphs
            section["essential"].extend(box_candidates[i])
        # Las cajas se extraen del PDF con get_text y traen la partición
        # de fin de línea («ejer- cicio»); se desparten con el vocabulario
        # genuino de todo el tema, igual que los párrafos.
        vocabulario = vocabulario_despartir(
            [section["title"] for section in sections]
            + [text for section in sections for text in section["text"]]
            + [box["text"] for boxes in box_candidates.values() for box in boxes])
        for section in sections:
            section["text"] = [despartir(text, vocabulario) for text in section["text"]]
            seen_boxes = set()
            unique_boxes = []
            for box in section["essential"]:
                box["text"] = despartir(box["text"], vocabulario)
                if box["text"] not in seen_boxes:
                    unique_boxes.append(box)
                    seen_boxes.add(box["text"])
            section["essential"] = unique_boxes
        # Los apartados «Mapas mentales» casi vacíos (el mapa es una imagen)
        # se funden en el anterior: no cuentan como lectura ni rompen el avance.
        kept = []
        for section in sections:
            if not section["text"]:
                continue
            if plain(section["title"]).startswith("mapas mentales") and len(" ".join(section["text"])) < 120:
                if kept and section.get("lastPage") is not None and kept[-1].get("lastPage") is not None:
                    kept[-1]["lastPage"] = max(kept[-1]["lastPage"], section["lastPage"])
                continue
            kept.append(section)
        return kept


def section_index(sections):
    vocabulary = {}
    frequency = Counter()
    for section in sections:
        # Usa palabras repetidas o presentes en el título para descartar errores de extracción.
        all_words = Counter(term for text in section["text"] for term in words(text))
        significant = words(section["title"]) | {term for term, count in all_words.items() if count >= 2}
        significant |= {term for item in section["essential"] for term in words(item["text"])}
        vocabulary[section["id"]] = significant
        frequency.update(significant)
    weights = {word: 1 + log((1 + len(sections)) / count) for word, count in frequency.items()}
    return vocabulary, weights


def _stem_word(word):
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 4 and word.endswith("s"):
        return word[:-1]
    return word


def content_words(text):
    return {_stem_word(word) for word in words(text or "")}


def topic_union(sections):
    union = set()
    for section in sections:
        union |= content_words(section["title"])
        for text in section["text"]:
            union |= content_words(text)
        for item in section["essential"]:
            union |= content_words(item.get("text", ""))
    return union


def foreign_groups(entries, *, min_size=8, max_mean_own=2.5, min_mean_diff=3.0):
    """Grupos (examen, tema) cuyas preguntas sin ancla apenas tocan su tema
    y tocan mucho otro del mismo programa: etiquetado ajeno sistemático."""
    groups = defaultdict(list)
    for exam, topic, qid, own, other in entries:
        groups[(exam, topic)].append((own, other, qid))
    foreign = set()
    for items in groups.values():
        if len(items) < min_size:
            continue
        mean_own = sum(item[0] for item in items) / len(items)
        mean_other = sum(item[1] for item in items) / len(items)
        if mean_own <= max_mean_own and mean_other - mean_own >= min_mean_diff:
            foreign.update(qid for _, _, qid in items)
    return foreign


def _section_match_tier(question, sections, index=None, *, topic_id=None, related=False):
    explicit = heading(question.get("pdfSection") or "")
    if explicit and not related:
        matches = [s for s in sections if explicit in (heading(s["title"]), heading(s.get("source", {}).get("heading", "")))]
        if len(matches) == 1:
            return matches[0]["id"], "explícita", 999
    stem = f" {phrase(question['e'])} "
    choice = f" {phrase(question['o'][question['c']])} "
    stem_words, choice_words = words(stem), words(choice)
    matched = []
    for section in sections:
        def term_score(term):
            literal = f" {phrase(term)} "
            if len(literal.strip()) < 2:
                return 0
            return 100 + len(literal) if literal in stem else len(literal) if (
                not section.get("source", {}).get("stemOnly") and literal in choice) else 0
        terms = max((term_score(term) for term in section["terms"]), default=0)
        title = heading(section["title"])
        title_words = words(title)
        same = stem_words & title_words
        in_choice = choice_words & title_words
        literal_title = phrase(title)
        score = 0
        if literal_title and f" {literal_title} " in stem and title_words:
            score = 76 + len(literal_title)
        elif len(same) >= 2:
            score = 15 * len(same) + 2 * len(in_choice) + len(same) / len(title_words)
        elif len(title_words) == len(same) == 1 and len(title) > 4 and len(phrase(title).split()) == 1:
            score = 14
        matched.append((max(terms, score), section["id"]))
    matched.sort(reverse=True)
    if (matched and matched[0][0] >= (25 if related else 14)
            and (len(matched) == 1 or matched[0][0] - matched[1][0] >= 3)):
        return matched[0][1], "título", matched[0][0]
    if not index:
        return None, None, 0
    vocabulary, weights = index
    hint = question.get("pdfHint") or {}
    distinct = {word for word in stem_words if weights.get(word, 0) > 1.4}
    scored = []
    for section in sections:
        key = section["id"]
        terms = vocabulary[key]
        overlap = terms & distinct
        all_terms = terms & (stem_words | choice_words)
        short = len(overlap) == 1 and len(all_terms) >= 3 and not related
        if not (len(overlap) >= 2 or short):
            continue
        if related and len(overlap) < 3 and len(all_terms) < 4:
            continue
        strength = sum(weights[word] for word in overlap) + .35 * sum(weights[word] for word in all_terms - overlap)
        strength /= max(1, log(5 + len(terms), 24))
        if topic_id and not related and hint.get("topic") == topic_id and section["page"] <= hint["page"] <= section["lastPage"]:
            strength += 1
        scored.append((strength, key))
    scored.sort(reverse=True)
    if (scored and scored[0][0] >= (4.8 if related else 3.2)
            and (len(scored) == 1 or scored[0][0] >= scored[1][0] * (1.32 if related else 1.22))):
        return scored[0][1], "vocabulario", scored[0][0]
    return None, None, 0


def section_match(question, sections, index=None, *, topic_id=None, related=False):
    return _section_match_tier(question, sections, index, topic_id=topic_id, related=related)[0]


def eligible(q):
    return (type(q.get("c")) is int and 0 <= q["c"] < len(q.get("o") or [])
            and q.get("x") and q.get("keyState") != "sin_verificar" and not q.get("outsideProgram"))


def exam_pattern(question):
    stem = plain(question["e"])
    if re.search(r"\b(?:excepto|incorrect[ao]|fals[ao]|no es|no se)\b", stem):
        return "Pide detectar la excepción o la afirmación incorrecta."
    if re.search(r"\b(?:calcule|valor|resultado|cuantos?|cuantas?|bits)\b", stem):
        return "Pide obtener un valor o comprobar un resultado."
    if re.search(r"\b(?:articulo|real decreto|ley|reglamento)\b", stem):
        return "Pide identificar una regla a partir de una referencia normativa."
    if question.get("code") or question.get("context") or "supuesto" in stem:
        return "Plantea un caso y pide aplicar la regla a sus datos."
    if re.search(r"\b(?:significa|define|definicion|consiste)\b", stem):
        return "Pide reconocer una definición o el significado de un término."
    return "Pide distinguir la alternativa que encaja con la formulación exacta."


def examples(rows, editorial_exams, anchored=frozenset()):
    official = [q for q in rows if q.get("exam") and q["exam"] not in editorial_exams and not q.get("collectionAuthor")
                and q.get("proof") not in {"practica", "ampliacion", "propuesta"}]
    picked = []
    patterns, keys = set(), set()
    for q in sorted(official, key=lambda q: (q["id"] not in anchored, not bool(q.get("w")), -(q.get("year") or 0), q["id"])):
        pattern = exam_pattern(q)
        key = q.get("studyKey") or q["id"]
        if key in keys:
            continue
        keys.add(key)
        if not picked or pattern not in patterns:
            picked.insert(len(patterns), {"id": q["id"], "pattern": pattern})
            patterns.add(pattern)
        else:
            picked.append({"id": q["id"], "pattern": pattern})
        if len(patterns) == 2:
            break
    return picked[:2]


def review_cards(path, load, topics):
    result = defaultdict(list)
    if not path.is_file():
        return result
    raw = load(path)
    rows = (raw.get("fichas") or raw.get("cards") or []) if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        return result
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        if not all(isinstance(row.get(key), str) and row[key].strip()
                   for key in ("id", "tema", "pregunta", "respuesta")):
            continue
        topic = topics.get(row["tema"].strip().lower())
        key = (topic, row["id"])
        if not topic or key in seen:
            continue
        seen.add(key)
        card = {field: row[field] for field in ("id", "pregunta", "respuesta", "tipo", "ref", "nivel")
                if isinstance(row.get(field), (str, int)) and not isinstance(row[field], bool)}
        if isinstance(row.get("ref"), dict):
            ref = row["ref"]
            card["ref"] = " · ".join(str(ref[k]) for k in ("apartado", "seccion", "fuente", "pagina")
                                     if isinstance(ref.get(k), (str, int)))
        result[topic].append(card)
    return result


def route_data(topic, sections, test, practical, cards, theory, related=(), editorial_exams=frozenset()):
    candidates = defaultdict(list)
    practical_sections = defaultdict(list)
    by_section = {}
    index = section_index(sections)
    vocabulario = vocabulario_despartir(
        [section["title"] for section in sections]
        + [text for section in sections for text in section["text"]]
        + [item.get("text", "") for section in sections for item in section["essential"]]
        + [re.sub(r"<[^>]+>", " ", section.get("html") or "") for section in sections])
    # Anclas de alta confianza para pdfSection: la explícita y la de
    # evidencia literal en el enunciado (título íntegro o término de la
    # sección en el stem, puntaje >= 76). El resto (palabras del título,
    # vocabulario, relleno y temas afines) queda solo para el control guiado.
    primarias = {}
    for rows, bank in ((test, candidates), (practical, practical_sections)):
        for q in rows:
            key, nivel, puntaje = _section_match_tier(q, sections, index, topic_id=topic["id"])
            if key is not None:
                by_section[q["id"]] = key
                bank[key].append(q)
                if nivel == "explícita" or puntaje >= 76:
                    primarias[q["id"]] = key
    transferred = []
    # Solo complementa apartados con escasez y equivalencia en el mapa editorial.
    if related:
        for q in related:
            if key := section_match(q, sections, index, related=True):
                if len(candidates[key]) < 8:
                    by_section[q["id"]] = key
                    candidates[key].append(q)
                    transferred.append(q)

    # Segundo intento para apartados sin control o con control escaso: enlaza
    # las preguntas del tema más afines que no alcanzaron el ancla principal.
    vocabulary, weights = index
    original_counts = {sid: len(rows) for sid, rows in candidates.items()}
    second_chance = []
    for q in test:
        if q["id"] in by_section:
            continue
        stem_words = words(phrase(q["e"]))
        choice_words = words(phrase(q["o"][q["c"]]))
        distinct = {word for word in stem_words if weights.get(word, 0) > 1.4}
        scored = []
        for section in sections:
            terms = vocabulary[section["id"]]
            overlap = terms & distinct
            if len(overlap) < 2:
                continue
            all_terms = terms & (stem_words | choice_words)
            strength = sum(weights[word] for word in overlap) + .35 * sum(weights[word] for word in all_terms - overlap)
            strength /= max(1, log(5 + len(terms), 24))
            scored.append((strength, section["id"]))
        if not scored:
            continue
        scored.sort(reverse=True)
        if scored[0][0] >= 2.0 and (len(scored) == 1 or scored[0][0] >= scored[1][0] * 1.10):
            second_chance.append((scored[0][0], q, scored[0][1]))
    for _, q, sid in sorted(second_chance, key=lambda item: -item[0]):
        if q["id"] in by_section:
            continue
        cap = 5 if original_counts.get(sid, 0) == 0 else 3
        if len(candidates[sid]) < cap:
            by_section[q["id"]] = sid
            candidates[sid].append(q)

    def preferred(q):
        return (not bool(q.get("w")), not bool(q.get("exam")), -(q.get("year") or 0), q["id"])

    for section in sections:
        sid = section["id"]
        seen_essential = set()
        kept_essential = []
        for item in section["essential"]:
            item["text"] = despartir(item.get("text", ""), vocabulario)
            if item["text"] not in seen_essential:
                kept_essential.append(item)
                seen_essential.add(item["text"])
        section["essential"] = kept_essential
        rows = sorted(candidates[sid], key=preferred)
        section["questionIds"] = [q["id"] for q in rows]
        if not rows:
            section["sinControl"] = True
        exams = {q["exam"] for q in rows if q.get("exam") and q["exam"] not in editorial_exams}
        section["weight"] = 1 + min(4, len(exams)) + int(any(
            box["type"] in {"Trampa", "Dato clave"} for box in section["essential"]))
        section["examples"] = examples([*rows, *practical_sections[sid]], editorial_exams, set(by_section))
        if not section["essential"]:
            for q in rows[:2]:
                note = theory.get(q.get("theory"), {})
                if q.get("theory") == topic["studyTopic"]:
                    note = {}
                text = despartir(brief(note.get("summary") or q["x"], 330), vocabulario)
                if text and all(text != item["text"] for item in section["essential"]):
                    section["essential"].append({"type": "Clave de una pregunta", "text": text})
        if not section["essential"]:
            paragraphs = sorted(section["text"], key=lambda text: not (85 <= len(text) <= 360))
            section["essential"] = [{"type": "En la lectura",
                                     "text": despartir(brief(paragraphs[0], 350), vocabulario)}]
        section["essential"] = section["essential"][:4]
        for field in ("source", "level", "terms", "lastPage"):
            section.pop(field, None)

    for card in cards:
        reference = phrase(str(card.get("ref", "")))
        matches = [s for s in sections if len(phrase(s["title"])) >= 8 and phrase(s["title"]) in reference]
        if len(matches) == 1:
            card["section"] = matches[0]["id"]
        elif card["pregunta"]:
            inferred = {"e": card["pregunta"], "c": 0, "o": [card["respuesta"]]}
            if match := section_match(inferred, [{**s, "terms": []} for s in sections], index):
                card["section"] = match

    essential = []
    if summary := (topic.get("review") or {}).get("summary"):
        essential.append({"type": "Idea", "text": despartir(summary, vocabulario)})
    for section in sorted(sections, key=lambda s: -sum(bool(q.get("exam")) for q in candidates[s["id"]])):
        item = section["essential"][0]
        if item["text"] not in {entry["text"] for entry in essential}:
            essential.append({**item, "section": section["id"]})
        if len(essential) >= 5:
            break
    return {"sections": sections, "essential": essential, "cards": cards, "questionSections": by_section,
            "primarySections": primarias,
            "examples": examples([*test, *practical, *transferred], editorial_exams, set(by_section)), "practical": practical,
            "relatedQuestions": transferred}


def pdf_section_headings(route, topic):
    """Heading exacto del catálogo para las secciones con ancla de alta confianza.

    Solo cuando el título de la sección coincide de forma única (normalizado)
    con un heading del tema: ante la duda no se rellena y la pregunta cae
    al inicio del tema.
    """
    candidatos = {}
    for section in topic.get("sections") or []:
        candidatos.setdefault(heading(section.get("heading") or ""), []).append(section.get("heading") or "")
    primarias = set((route.get("primarySections") or {}).values())
    resultado = {}
    for section in route.get("sections") or []:
        if section["id"] not in primarias:
            continue
        opciones = [text for text in candidatos.get(heading(section.get("title") or ""), []) if text]
        if len(opciones) == 1:
            resultado[section["id"]] = opciones[0]
    return resultado


def _con_html_lectura(biblioteca, topic, sections):
    """Añade ``html`` (lectura estructurada del .tex) a cada apartado.

    Conserva id, orden y ``text``. Si el .tex no está o la conversión
    falla, el HTML se genera desde ``text``: publicar nunca se rompe por
    esto (la validación estricta sobre los 66 temas va aparte).
    """
    from tex_a_html import aplicar_html, html_desde_texto

    ruta = biblioteca / "tex" / topic.get("program", "") / topic["id"] / "tema.tex"
    if ruta.is_file():
        try:
            aplicar_html(sections, ruta.read_text(encoding="utf-8"))
            return
        except Exception:
            pass
    for section in sections:
        section["html"] = html_desde_texto(section)


def build_routes(root, load, directory, questions_by_topic, cases, theory):
    if not directory["pdfTopics"]:
        return {}
    biblioteca = root / "biblioteca"
    reading_index = biblioteca / "pdf" / "lecturas" / "indice.json"
    readings = load(reading_index) if reading_index.is_file() else {}
    lookup = {t[key]: t["id"] for t in directory["pdfTopics"] for key in ("id", "studyTopic")}
    cards = review_cards(root / "datos" / "fondo" / "aportes" / "fichas-repaso.json", load, lookup)
    practical = defaultdict(list)
    for case in cases:
        for q in case["questions"]:
            topic_id = next((lookup[q[key]] for key in ("pdfTopic", "t", "theory") if q.get(key) in lookup), None)
            if eligible(q) and topic_id:
                practical[topic_id].append({**q, "guidedCase": case["id"]})
    routes = {}
    editorial_exams = {exam["id"] for exam in directory["exams"] if exam.get("keyOrigin") == "editorial"}
    prepared = []
    for topic in directory["pdfTopics"]:
        tid = topic["id"]
        sections = read_sections(biblioteca, topic, readings.get(tid, {}).get("sourcePages"))
        if not sections:
            continue
        _con_html_lectura(biblioteca, topic, sections)
        rows = [q for q in questions_by_topic[topic["studyTopic"]] if eligible(q)]
        items = practical[tid]
        present = {q.get("studyKey") or q["id"] for q in [*rows, *items]}
        related = []
        for other in topic.get("related", []):
            for q in questions_by_topic.get(other, []):
                key = q.get("studyKey") or q["id"]
                if key not in present and eligible(q):
                    related.append(q)
                    present.add(key)
        related.sort(key=lambda q: (not bool(q.get("exam")), not bool(q.get("w")), -(q.get("year") or 0), q["id"]))
        route = route_data(topic, sections, rows, items, cards[tid], theory, related, editorial_exams)
        case_ids = {q["guidedCase"] for q in items}
        route["cases"] = {case["id"]: {k: case[k] for k in ("studyTitle", "context", "figure") if case.get(k)}
                          for case in cases if case["id"] in case_ids}
        route["testIds"] = [q["id"] for q in rows]
        prepared.append((topic, sections, rows, items, route))
    # Grupos (examen, tema) etiquetados en otro tema: sus preguntas sin ancla
    # salen del test final y de los ejemplos del índice.
    unions = {topic["id"]: topic_union(route["sections"]) for topic, _, _, _, route in prepared}
    word_topics = defaultdict(set)
    for tid, union in unions.items():
        for word in union:
            word_topics[word].add(tid)
    programs = {topic["id"]: topic.get("program") for topic, _, _, _, _ in prepared}
    entries = []
    for topic, _, rows, _, route in prepared:
        tid = topic["id"]
        for q in rows:
            if q["id"] in route["questionSections"] or not q.get("exam"):
                continue
            stem = content_words(q["e"])
            own = len(stem & unions[tid])
            counts = Counter()
            for word in stem:
                for other_id in word_topics.get(word, ()):
                    if other_id != tid and programs.get(other_id) == topic.get("program"):
                        counts[other_id] += 1
            entries.append((q["exam"], tid, q["id"], own, max(counts.values(), default=0)))
    foreign = foreign_groups(entries)
    for topic, sections, rows, items, route in prepared:
        tid = topic["id"]
        if foreign:
            route["testIds"] = [qid for qid in route["testIds"] if qid not in foreign]
            pool = [q for q in [*rows, *items, *route["relatedQuestions"]] if q["id"] not in foreign]
            route["examples"] = examples(pool, editorial_exams, set(route["questionSections"]))
        topic["guided"] = {"sections": len(sections), "checkpoints": sum(bool(s["questionIds"]) for s in sections),
                           "cards": len(cards[tid]),
                           "questions": len(route["testIds"]) + len(items) + len(route["relatedQuestions"])}
        routes[tid] = route
    return routes

