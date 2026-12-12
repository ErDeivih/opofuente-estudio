"""Construye las descargas individuales de la edición publicada."""

from collections import defaultdict
import json
import re

from recorrido_estudio import build_routes, pdf_section_headings


FIGURE = re.compile(r"\]\(figuras/([A-Za-z0-9._-]+)\)")


def build_downloads(root, chunk, directory, questions, cases, open_cases, theory):
    topics = defaultdict(list)
    pdf_topics = {item[key]: item for item in directory["pdfTopics"] for key in ("id", "studyTopic")}
    bank = {}
    for block, rows in questions.items():
        eligible = [q for q in rows if type(q.get("c")) is int and q.get("keyState") != "sin_verificar"
                    and not q.get("outsideProgram")]
        bank[block] = eligible
        for q in eligible:
            topic = next((pdf_topics[q[key]] for key in ("pdfTopic", "t", "theory") if q.get(key) in pdf_topics), None)
            if topic:
                topics[topic["studyTopic"]].append(q)

    routes = build_routes(root, lambda path: json.loads(path.read_text(encoding="utf-8")), directory, topics, cases, theory)
    # Apartado exacto (pdfSection): solo anclas de alta confianza con heading único
    # en el catálogo del tema; el resto cae al inicio del tema.
    for item in directory["pdfTopics"]:
        route = routes.get(item["id"])
        if not route:
            continue
        headings = pdf_section_headings(route, item)
        primarias = route.pop("primarySections", {}) or {}
        for q in topics[item["studyTopic"]]:
            if not q.get("pdfSection") and q["id"] in primarias:
                destino = headings.get(primarias[q["id"]])
                if destino:
                    q["pdfSection"] = destino
    downloads = []
    figures = set(directory["figureFiles"])

    def add(identifier, kind, title, payload, rows, group=None, docs=(), *, block=None, collection=None):
        keys = {q.get("theory") for q in rows}
        basename = f"descarga-{identifier}"
        payload["theory"] = {key: theory[key] for key in sorted(keys - {None}) if key in theory}
        file = chunk(basename, payload)
        referenced = sorted(set(FIGURE.findall(json.dumps(payload, ensure_ascii=False))) & figures)
        files = {f"estudio-datos/{file}": (root / "app" / "estudio-datos" / file).stat().st_size}
        if kind == "tema" and directory.get("examenesFile"):
            exams_file = directory["examenesFile"]
            files[f"estudio-datos/{exams_file}"] = (root / "app" / "estudio-datos" / exams_file).stat().st_size
        for name in referenced:
            files[f"estudio-datos/figuras/{name}"] = (root / "app" / "estudio-datos" / "figuras" / name).stat().st_size
        if collection:
            path = root / "app" / "estudio-datos" / collection["file"]
            files[f"estudio-datos/{path.name}"] = path.stat().st_size
            extra_figures = sorted(set(FIGURE.findall(path.read_text(encoding="utf-8"))) & figures)
            for name in extra_figures:
                files[f"estudio-datos/figuras/{name}"] = (root / "app" / "estudio-datos" / "figuras" / name).stat().st_size
        pdfs = [{"path": doc["pdf"], "version": doc["version"],
                 "bytes": (root / "biblioteca" / doc["pdf"]).stat().st_size} for doc in docs]
        downloads.append({"id": identifier, "kind": kind, "title": title, "count": len(rows),
                          "file": file, "group": group, "block": block, "files": files, "pdfs": pdfs})

    for item in directory["pdfTopics"]:
        rows = sorted(topics[item["studyTopic"]], key=lambda q: (
            q.get("proof") != "practica", not bool(q.get("pdfSection")), q.get("proof") != "oficial",
            -(q.get("year") or 0), q["id"]))
        snapshot = {k: v for k, v in item.items() if k != "priority"}
        docs = [snapshot]
        if item.get("reading"):
            docs.append(snapshot["reading"])
        collection = directory.get("repositoryCollection", {}).get("topics", {}).get(item["id"])
        add(f'tema-{item["id"]}', "tema", f'{item["label"]} · {item["title"]}',
            {"rows": rows, "topic": snapshot, **({"collection": collection} if collection else {}),
             **({"guided": routes[item["id"]]} if item["id"] in routes else {})},
            rows, item["program"], docs, block=item["block"], collection=collection)

    for block in directory["blocks"]:
        identifier = block["id"]
        rows = bank[identifier]
        if rows and identifier != "sin":
            programme = {"cyl": "cyl-soporte-2026", "c1": "otros-c1"}.get(identifier, "tai-2026")
            add(f"bloque-{identifier}", "bloque", block["name"], {"rows": rows}, rows, programme)

    for case in cases:
        rows = case["questions"]
        if rows:
            edition = case.get("repositoryEdition") or {}
            case_questions = [*rows, *edition.get("questions", ())]
            topic_ids = [*(case.get("guide") or {}).get("topics", ()), *(edition.get("guide") or {}).get("topics", ()),
                         *(q.get("t") or q.get("theory") for q in case_questions)]
            docs = {pdf_topics[key]["id"]: pdf_topics[key] for key in topic_ids if key in pdf_topics}
            add(f'caso-{case["id"]}', "caso", f'Supuesto {case["number"]} · {case["studyTitle"]}',
                {"case": case, "pdfVersions": {key: doc["version"] for key, doc in docs.items()}}, rows,
                case.get("track") or case.get("category"), docs.values())

    for case in open_cases:
        rows = case["questions"]
        if rows:
            topic = pdf_topics.get(case.get("topic")) or {}
            group = "cyl-soporte-2026" if case["id"].startswith("abierto-soporte-") else topic.get("program")
            ids = [case.get("topic"), *(q.get("topic") for q in rows)]
            docs = {pdf_topics[key]["id"]: pdf_topics[key] for key in ids if key in pdf_topics}
            add(f'escrito-{case["id"]}', "escrito", f'Supuesto {case["number"]} · {case["studyTitle"]}',
                {"written": case, "pdfVersions": {key: doc["version"] for key, doc in docs.items()}}, rows, group,
                docs.values(), block=topic.get("block"))

    return downloads
