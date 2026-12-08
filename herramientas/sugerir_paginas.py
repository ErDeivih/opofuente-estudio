"""Sugiere páginas del PDF del tema usando únicamente el enunciado."""

from collections import defaultdict
import re


STOP = """cuales cual indiquen indique senale selecciona seleccionar puede pueden seria
debe deberia cuanto cuantos cuantas consiste corresponde cual siguiente siguientes
afirmacion afirmaciones opcion opciones respuesta respuestas incorrecta incorrecto
correcta correcto verdadera falso falsa cada dado dada teniendo respecto segun
utilizar utiliza siguiente mismas todos todas ninguna ninguno ello estos estas
este esta sean sera son los las una unos unas por con para del que como mas
caso casos puede eran era durante debe cuando entre acerca relacion""".split()
QUESTION_TITLE = re.compile(
    r"^(?:\d+(?:\s+\d+)*\s+)?(?:preguntas?|respuestas?|test |soluciones?|prioridades de repaso)"
)


def theory_pages(pdf, normalize):
    import pymupdf

    with pymupdf.open(pdf) as doc:
        excluded = set()
        headings = doc.get_toc()
        for index, (level, title, page) in enumerate(headings):
            if not QUESTION_TITLE.match(normalize(title)):
                continue
            end = next((p for depth, _, p in headings[index + 1:] if depth <= level), len(doc) + 1)
            excluded.update(range(page, max(page + 1, end)))
        for page in doc:
            number = page.number + 1
            if number <= 3 or number in excluded:
                continue
            content = normalize(page.get_text())
            if len(content) >= 300 and not any(fragment in content for fragment in
                                              ("preguntas del banco con explicacion", "soluciones explicadas")):
                yield number, content


def suggest_pages(root, catalog, rows, normalize):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        import pymupdf  # noqa: F401
    except ImportError:
        return 0

    by_id = {key: topic for topic in catalog for key in (topic["id"], topic["studyTopic"])}
    by_topic = defaultdict(list)
    for q in rows:
        if q.get("pdfSection") or q.get("outsideProgram") or type(q.get("c")) is not int or q.get("keyState") == "sin_verificar":
            continue
        topic = next((by_id[key] for key in (q.get("pdfTopic"), q.get("t"), q.get("theory")) if key in by_id), None)
        if topic:
            by_topic[topic["id"]].append(q)
    count = 0
    for topic in catalog:
        candidates = by_topic[topic["id"]]
        if not candidates or topic.get("directed"):
            continue
        pages = list(theory_pages(root / "biblioteca" / topic["pdf"], normalize))
        if len(pages) < 4:
            continue
        vectorizer = TfidfVectorizer(stop_words=STOP, ngram_range=(1, 2), max_df=.85, sublinear_tf=True)
        matrix = vectorizer.fit_transform([content for _, content in pages])
        terms = vectorizer.get_feature_names_out()
        for start in range(0, len(candidates), 96):
            batch = candidates[start:start + 96]
            queries = vectorizer.transform([normalize(q["e"]) for q in batch])
            similarities = (queries @ matrix.T).tocsr()
            for q, query, result in zip(batch, queries, similarities):
                if query.nnz < 3 or result.nnz == 0:
                    continue
                matches = sorted(zip(result.indices, result.data), key=lambda hit: -hit[1])
                index, score = matches[0]
                page = pages[index][0]
                if score < .24 or any(score < other_score * 1.18
                                      for other, other_score in matches[1:4] if abs(pages[other][0] - page) > 1):
                    continue
                shared = set(query.indices).intersection(matrix[index].indices)
                if not any(" " in terms[i] for i in shared):
                    continue
                q["pdfHint"] = {"topic": topic["id"], "page": page}
                count += 1
    return count
