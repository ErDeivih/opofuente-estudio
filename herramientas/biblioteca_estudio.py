"""Reúne material existente de tema sin truncar el texto de las fuentes."""

from collections import defaultdict
from pathlib import Path
import re


def library_material(data, topics, sections, normalize, clean_text, load):
    material = defaultdict(dict)
    annexes = load(data / "ampliaciones.js")
    for topic, items in annexes.items():
        block = topic.split("-", 1)[0]
        if topic not in topics and block != topic:
            continue
        rows = []
        seen = set()
        for item in items:
            title = item.get("titulo") or "Material complementario"
            source = item.get("fuente") or "Material previo de Opofuente"
            content = clean_text(item.get("md") or "")
            if len(content) >= 120 and content not in seen:
                rows.append({"title": title, "source": Path(source).name, "text": content})
                seen.add(content)
        if rows:
            material[block][topic] = {"annexes": rows}

    subjects = {}
    for row in load(data / "pdf_temas.json"):
        identifier = f"{row['bloque'].lower()}-t{row['n']:02d}"
        subjects[identifier] = row["titulo"]
    for path in sorted((data / "tema_largo").glob("*.md")):
        raw = path.read_text(encoding="utf-8-sig")
        title, _, body = raw.partition("\n")
        heading = re.fullmatch(r"# (B[1-4])\s*·\s*Tema\s+(\d+)\.\s*(.+)", title)
        if not heading:
            continue
        block = heading[1].lower()
        topic = f"{block}-t{int(heading[2]):02d}"
        if topic not in subjects or normalize(heading[3]) != normalize(subjects[topic]):
            continue
        content = clean_text(body.strip())
        if not content:
            continue
        entry = material[block].setdefault(topic, {})
        entry["long"] = {"title": subjects[topic], "source": f"Textos anteriores de Opofuente · {path.name}", "text": content}

    for topic, items in sections.items():
        if topic in topics and items:
            block = topic.split("-", 1)[0]
            material[block].setdefault(topic, {})["sections"] = [
                {"id": row["id"], "title": row["title"]} for row in items
            ]
    for folder in (data / "estudio-fichas", data / "fondo" / "aportes" / "temario"):
        for path in sorted(folder.glob("*.json")):
            edit = load(path)
            topic = edit.get("topic")
            if topic not in topics or edit.get("status") != "cotejado" or not edit.get("sources"):
                continue
            if not isinstance(edit.get("text"), str) or not edit["text"].strip():
                continue
            source = " · ".join(item["label"] for item in edit["sources"] if item.get("label"))
            if isinstance(edit.get("summary"), str) and edit["summary"]:
                topics[topic]["summary"] = edit["summary"]
            if isinstance(edit.get("outline"), list) and all(isinstance(point, str) for point in edit["outline"]):
                topics[topic]["outline"] = edit["outline"]
            material[topic.split("-", 1)[0]].setdefault(topic, {})["long"] = {
                "title": edit.get("title") or topics[topic]["title"], "text": edit["text"], "source": source or "Opofuente",
            }
    return dict(material)
