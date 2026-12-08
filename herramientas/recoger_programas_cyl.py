"""Descarga y desglosa los anexos oficiales de informática de Castilla y León."""

from collections import Counter
import re

import pymupdf

from publicar_estudio import D, ROOT, atomic_json, encode, load, normalize
from recoger_web_estudio import get

JUNTA = "https://empleopublico.jcyl.es"
DETAIL = JUNTA + "/web/jcyl/EmpleoPublico/es/Plantilla100Detalle/1284572429695/Convocatoria/"
OFFICIAL = [
    ("cyl-soporte-2026", "Técnico de Soporte Informático · noviembre de 2026", "1285699039552",
     "/web/jcyl/binarios/282/85/programa_tecnico-a_soporte_informatico_2025.pdf", {"comun": 6, "especifico": 26}),
    ("cyl-superior-2026", "Técnico Superior en Informática · noviembre de 2026", "1285698311588",
     "/web/jcyl/binarios/43/617/programa_tecnicosuperiorinformatica_2025.pdf", {"comun": 14, "especifico": 66}),
]
TOPIC = re.compile(r"^Tema\s+(\d+)\s*(?:\.\s*[-–—]?|[-–—])\s*(.*)$", re.I)
CATEGORY = {
    "Autonomía, organización e instituciones": r"estatuto de autonomia|junta de castilla|cortes de castilla|procurador del comun|consejo consultivo|delegacion territorial",
    "Empleo público y personal": r"funcion publica|empleado publico|convenio colectivo|funcionario|personal laboral",
    "Procedimiento y contratación": r"ley 39 2015|ley 40 2015|procedimiento administrativo|contratos del sector publico|licitacion",
    "Redes y comunicaciones": r"\b(?:tcp|ipv4|ipv6|tcp ip|vlan|dns|dhcp|osi|vpn|ethernet|subred)\b|redes locales",
    "Sistemas y soporte": r"\b(?:linux|windows|powershell|virtualizacion|kerberos|ldap|itil)\b|sistema operativo|directorio activo",
    "Datos y desarrollo": r"\b(?:sql|java|xml|python|html|json|css)\b|bases? de datos|modelo entidad",
    "Seguridad y protección de datos": r"seguridad de la informacion|derechos digitales|proteccion de datos|esquema nacional de seguridad|\b(?:ens|rgpd|cifrado)\b",
}


def parse_pdf(body):
    topics = []
    group = ""
    block = ""
    item = None
    with pymupdf.open(stream=body, filetype="pdf") as document:
        for page in document:
            for raw in page.get_text().splitlines():
                line = raw.strip()
                normalized = normalize(line)
                if not line or normalized.startswith(("pagina ", "programa de ")):
                    continue
                if normalized in ("materias comunes", "materias especificas"):
                    group = "comun" if normalized.endswith("comunes") else "especifico"
                    block = ""
                    item = None
                    continue
                if re.match(r"^BLOQUE\s+[IVX]+\b", line, re.I):
                    block, item = line, None
                    continue
                match = TOPIC.match(line)
                if match and group:
                    item = {"n": int(match[1]), "group": group, "block": block, "page": page.number + 1, "text": match[2]}
                    topics.append(item)
                elif item:
                    item["text"] = (item["text"] + " " + line).strip()
    return topics


def main():
    programs = []
    for identifier, title, detail, path, expected in OFFICIAL:
        source = JUNTA + path
        original = D / "fondo" / "cyl" / f"{identifier}.pdf"
        body = original.read_bytes() if original.exists() else get(source)
        topics = parse_pdf(body)
        actual = Counter(item["group"] for item in topics)
        uniqueness = {(t["group"], t["n"]) for t in topics}
        if actual != expected or len(uniqueness) != len(topics):
            raise ValueError(f"Revisa la estructura de {title}. Se extrajo {actual}.")
        if not original.exists():
            atomic_json(original, body)
        programs.append({"id": identifier, "title": title, "url": source, "official_page": DETAIL + detail + "/_",
                         "topics": topics})
        print(identifier, dict(actual))
    atomic_json(D / "fondo" / "cyl-programas.json", encode(programs))

    cyl = [q for q in load(D / "preguntas.js") if str(q.get("b", "")).lower() == "cyl"]
    labels = {title: [q["id"] for q in cyl if re.search(regex, normalize(q["e"]))]
              for title, regex in CATEGORY.items()}
    report = {"question_count": len(cyl), "sources": dict(Counter(q.get("f", "") for q in cyl)),
              "keyword_matches": labels, "uncategorized": sorted({q["id"] for q in cyl} - {i for ids in labels.values() for i in ids})}
    atomic_json(ROOT / "informes" / "cyl-muestra-preguntas.json", encode(report))


if __name__ == "__main__":
    main()
