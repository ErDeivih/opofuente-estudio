"""Extrae las explicaciones muy breves de ADAMS que se pueden mejorar ahora."""

import csv
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "app" / "estudio-datos"
REPORT = ROOT / "informes"
OUTPUT = REPORT / "seguimiento-deepseek" / "cola-adams-revision.json"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    index = PUBLISHED / "indice.json"
    snapshot = sha256(index.read_bytes()).hexdigest()
    current = {}
    for block in load(index)["blocks"]:
        for q in load(PUBLISHED / block["file"]):
            if q["id"].startswith("adams-cuestionarios-") and type(q.get("c")) is int \
                    and q.get("keyState") != "sin_verificar":
                current[q["id"]] = q
    sources = {}
    for path in sorted((ROOT / "datos" / "fondo" / "aportes" / "cuestionarios").glob("adams-*.json")):
        record = load(path)
        for q in record.get("questions", []):
            sources[q["id"]] = (path.relative_to(ROOT).as_posix(), q)

    pending = []
    with (REPORT / "cola-explicaciones-estudio.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["Vista"] != "Test" or row["ID"] not in current or "muy_breve" not in row["Motivos"]:
                continue
            q = current[row["ID"]]
            source, original = sources.get(q["id"], (None, {}))
            pending.append({
                "id": q["id"], "tema": row["Tema"], "enunciado": q["e"], "opciones": q["o"], "c": q["c"],
                "explicacion_servida": q["x"], "referencia": q.get("reference"),
                "estado_clave": q["keyState"], "registro": source, "posicion": original.get("number"),
                "pagina_impresa": original.get("page"), "evidencia": original.get("evidence"),
                "motivos": row["Motivos"],
            })
    if sha256(index.read_bytes()).hexdigest() != snapshot:
        raise SystemExit("El índice cambió durante la lectura. Vuelve a generar la cola.")
    pending.sort(key=lambda q: (q["tema"].startswith("b1-"), q["tema"], q["id"]))
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps({"indice_sha256": snapshot, "total_adams_test": len(current),
                                "candidatas": pending}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)
    print(f"{len(pending)} explicaciones breves de {len(current)} preguntas puntuables de ADAMS")


if __name__ == "__main__":
    main()
