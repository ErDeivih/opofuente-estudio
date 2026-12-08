"""Propone apartados para las preguntas todavía sin enlace usando TF-IDF local."""

from sklearn.feature_extraction.text import TfidfVectorizer

from publicar_estudio import OUT, ROOT, atomic_json, encode, load, normalize

STOP = """cual cuales hay una unas unos los las del por para entre desde esta estas estos
          este sobre puede pueden respecto correcto correcta incorrecto incorrecta
          debe dicho dicha donde cuando siguiente siguientes todas todos ninguna ninguno
          afirmaciones respuesta respuestas indique señale""".split()


def main():
    manifest = load(OUT / "indice.json")
    material = load(OUT / manifest["theoryFile"])
    available = {
        key: entry for key, entry in material.items()
        if any(entry.get(field) for field in ("summary", "text"))
    }
    questions = [q for block in manifest["blocks"] for q in load(OUT / block["file"]) if "theory" not in q]
    documents = []
    for entry in available.values():
        title, summary = entry.get("title", ""), entry.get("summary") or ""
        text = entry.get("text") or ""
        documents.append(normalize(f"{title} {title} {title} {summary} {summary} {text[:4200]}"))
    vectorizer = TfidfVectorizer(stop_words=[normalize(word) for word in STOP], ngram_range=(1, 2),
                                 sublinear_tf=True, min_df=2)
    sections = vectorizer.fit_transform(documents)
    ids = list(available)
    rows = []
    for start in range(0, len(questions), 512):
        batch = questions[start:start + 512]
        queries = [normalize(f"{q['e']} {q['e']} {q.get('x', '')}") for q in batch]
        similarities = (vectorizer.transform(queries) @ sections.T).toarray()
        for q, scores in zip(batch, similarities):
            best = sorted(range(len(ids)), key=lambda i: -scores[i])[:3]
            hits = [{"id": ids[i], "title": available[ids[i]]["title"], "score": round(float(scores[i]), 4)}
                    for i in best if scores[i] > 0.05]
            if hits:
                rows.append({"id": q["id"], "candidatos": hits})
    report = {"metodo": "similitud TF-IDF", "sin_ancla": len(questions), "para_revision": rows}
    atomic_json(ROOT / "informes" / "reanclaje-candidatos.json", encode(report))
    print(f"{len(rows)} preguntas con candidatos locales, de {len(questions)} sin ancla.")


if __name__ == "__main__":
    main()
