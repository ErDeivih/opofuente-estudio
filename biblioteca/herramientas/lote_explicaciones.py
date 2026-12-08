"""Saca un lote de preguntas sin explicación para redactarlas (biblioteca/explicaciones/<nombre>.json).

  python -B biblioteca/herramientas/lote_explicaciones.py repaso-tai.json --bloque 4 --n 40 > lote.txt

Las explicaciones se guardan como {id: {"x": texto, "notas": [por opción o null], "refs": [...], "clave": "..."}}.
Si al redactar la clave parece errónea, se pone "clave": "dudosa" y se explica por qué en x.
"""
import argparse
import json
import sys
from pathlib import Path

BIB = Path(__file__).resolve().parents[1]

ap = argparse.ArgumentParser()
ap.add_argument("fichero")
ap.add_argument("--bloque", type=int)
ap.add_argument("--tema")
ap.add_argument("--n", type=int, default=40)
a = ap.parse_args()
hechas = {}
for f in (BIB / "explicaciones").glob("*.json"):
    hechas.update(json.loads(f.read_text(encoding="utf-8")))
qs = json.loads((BIB / "preguntas" / a.fichero).read_text(encoding="utf-8"))
sal = []
for q in qs:
    if q.get("x") or q["id"] in hechas:
        continue
    if a.bloque and not (q.get("bloque") == a.bloque or (q.get("t") or "").startswith(f"b{a.bloque}-")):
        continue
    if a.tema and q.get("t") != a.tema:
        continue
    sal.append(q)
    if len(sal) >= a.n:
        break
out = sys.stdout
out.reconfigure(encoding="utf-8")
for q in sal:
    out.write(f"## {q['id']} [{q.get('t')}] clave={'abcdefgh'[q['c']]}\n{q['e']}\n")
    for j, o in enumerate(q["o"]):
        out.write(f"  {'abcdefgh'[j]}) {o}\n")
    out.write("\n")
