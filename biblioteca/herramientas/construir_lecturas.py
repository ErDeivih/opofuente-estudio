"""Crea un recorrido inicial con los esquemas y resúmenes íntegros del PDF de cada tema."""

import json
from hashlib import sha256
from pathlib import Path

import pymupdf


BIB = Path(__file__).resolve().parents[1]
PDF = BIB / "pdf"
LECTURAS = PDF / "lecturas"
FIN_ESTUDIO = ("test de práctica", "preguntas del banco", "preguntas del tema", "soluciones explicadas", "prioridades de repaso")
# Estos temas desarrollan el programa propio antes de las lecturas heredadas de TAI.
RESUMENES_CYL = {
    "cyl-c01": frozenset(),
    "cyl-c04": frozenset({"resumen: trebep"}),
    "cyl-c06": frozenset(),
    "cyl-e02": frozenset(),
    "cyl-e05": frozenset(),
    "cyl-e07": frozenset(),
    "cyl-e08": frozenset(),
    "cyl-e09": frozenset(),
    "cyl-e15": frozenset(),
    "cyl-e21": frozenset({"resumen: conceptos de seguridad de los sistemas de informacion", "resumen: firma electronica"}),
    "cyl-e23": frozenset(),
}
FIN_INTRODUCCION_CYL = {"cyl-e19": "4. inteligencia de negocio"}
# Un mismo resumen de Alfon cubre I.1–3. Cada lectura conserva las páginas
# de transición y el PDF completo mantiene todos los títulos del documento.
RESUMEN_CONSTITUCION = {
    "b1-t01": (("Fechas importantes", "Titulo III – De las Cortes Generales"),),
    "b1-t02": (("Titulo III – De las Cortes Generales", "Título IV – Del Gobierno y de la Administración"),
               ("Título IX – Del Tribunal Constitucional", "Desarrollo completo")),
    "b1-t03": (("Título IV – Del Gobierno y de la Administración", "Título VIII – De la Organización Territorial del Estado"),),
}


def fin_de_lectura(titulo):
    return titulo.startswith(("desarrollo completo", "desarrollo:", *FIN_ESTUDIO))


def seleccionar(toc, inicio, paginas, cyl, topic_id):
    sections = [(title, page) for _, title, page in toc if page >= inicio]
    fin_propio = FIN_INTRODUCCION_CYL.get(topic_id, "del temario tai")

    def cierra_introduccion(label):
        folded = label.casefold()
        return fin_de_lectura(folded) or (cyl and folded.startswith(fin_propio))

    stop = next((p for name, p in sections if cierra_introduccion(name)), paginas + 1)
    chosen = set(range(inicio, stop))
    constitution = RESUMEN_CONSTITUCION.get(topic_id)
    if constitution:
        page_for = {name: page for name, page in sections}
        summary = page_for.get("Resumen esencial")
        if summary and all(summary <= page_for.get(first, 0) <= page_for.get(last, -1) <= stop
                           for first, last in constitution):
            chosen = set(range(inicio, summary))
            for first, last in constitution:
                chosen.update(range(page_for[first], min(page_for[last] + 1, stop)))
    if cyl:
        autorizados = RESUMENES_CYL.get(topic_id)
        for n, (name, page) in enumerate(sections):
            nombre = name.casefold()
            if not nombre.startswith("resumen:") or (autorizados is not None and nombre not in autorizados):
                continue
            next_section = next((p for label, p in sections[n + 1:] if p >= page and (
                fin_de_lectura(label.casefold()) or label.casefold().startswith(("del temario tai", "resumen:")))), paginas + 1)
            chosen.update(range(page, max(page + 1, next_section)))
    return sorted(chosen)


def guardar_lectura(topic, previous):
    path = BIB / topic["pdf"]
    with pymupdf.open(path) as original:
        start = topic.get("pagina_repaso") or 3
        contents = original.get_toc()
        pages = seleccionar(contents, start, len(original), topic["programa"].startswith("cyl-"), topic["id"])
        if len(pages) < 3 or len(pages) + 2 >= len(original):
            return None
        relative = f"pdf/lecturas/{topic['id']}.pdf"
        output = BIB / relative
        token = sha256(f"1:{topic['huella']}:{pages}".encode()).hexdigest()[:20]
        reading = {"pdf": relative, "pages": len(pages), "version": token, "sourcePages": pages}
        if previous and previous.get("version") == token and output.is_file():
            return reading
        page_numbers = {page: n for n, page in enumerate(pages, 1)}
        with pymupdf.open() as compact:
            for page in pages:
                compact.insert_pdf(original, from_page=page - 1, to_page=page - 1)
            compact.set_toc([[1, title, page_numbers[page]] for _, title, page in contents if page in page_numbers])
            compact.set_metadata({"title": topic["titulo"] + " · Lectura de estudio", "subject": "Esquemas y resúmenes del tomo de referencia"})
            temp = output.with_suffix(".tmp")
            compact.save(temp, garbage=4, deflate=True)
            temp.replace(output)
        return reading


def main():
    LECTURAS.mkdir(exist_ok=True)
    index_path = LECTURAS / "indice.json"
    previous = json.loads(index_path.read_text(encoding="utf8")) if index_path.exists() else {}
    full = json.loads((PDF / "indice.json").read_text(encoding="utf8"))["temas"]
    results = {}
    for topic in full.values():
        if entry := guardar_lectura(topic, previous.get(topic["id"])):
            results[topic["id"]] = entry
    staged = index_path.with_suffix(".tmp")
    staged.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    staged.replace(index_path)
    print(f"{len(results)} lecturas de estudio · {sum(t['pages'] for t in results.values())} páginas")


if __name__ == "__main__":
    main()
