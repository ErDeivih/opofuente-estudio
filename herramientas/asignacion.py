
# -*- coding: utf-8 -*-
"""Carga la evidencia base aplicando la revision manual de asignaciones."""
import json, os
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUAL = os.path.join(BASE, "datos/fondo/aportes/temario/asignacion-manual.json")

def overrides():
    if not os.path.exists(MANUAL):
        return {}
    with open(MANUAL, encoding="utf-8") as f:
        return json.load(f)

def cargar_base():
    with open(os.path.join(BASE, "informes/fondo-temario-base.json"), encoding="utf-8") as f:
        base = json.load(f)
    ov = overrides()
    for t in base["temas"]:
        reglas = ov.get(t["id"])
        if not reglas:
            continue
        for lote in list(t["paginas"]):
            quitar = {x["page"] for x in reglas.get("quitar", []) if x["lote"] == lote}
            if quitar:
                t["paginas"][lote] = [x for x in t["paginas"][lote] if x["page"] not in quitar]
        for x in reglas.get("anadir", []):
            t["paginas"].setdefault(x["lote"], []).append(
                {"page": x["page"], "conf": "alta", "score": 0.0, "second": None,
                 "printed": x.get("printed"), "origen": "manual"})
        for lote in t["paginas"]:
            t["paginas"][lote].sort(key=lambda y: y["page"])
    return base
