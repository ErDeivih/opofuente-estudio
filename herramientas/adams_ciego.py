"""Prueba a ciegas de las transcripciones ADAMS: otro modelo resuelve sin ver la clave del libro.

Dos pasos:

  python herramientas/adams_ciego.py preparar sup3     # escribe los enunciados sin solución
  python herramientas/adams_ciego.py comparar sup3     # cruza las respuestas ciegas con la clave del libro

`preparar` deja en `informes/adams-transcripcion/ciego-in/<lote>/NN.json` solo contexto y preguntas
(sin soluciones, notas ni incidencias, que podrían delatar la respuesta). Un agente distinto del
transcriptor escribe `informes/adams-transcripcion/ciego-out/<lote>/NN.json` con
`{"1": {"letra": "b", "razon": "…"}, …}`. `comparar` resume el acuerdo y lista los desacuerdos en
`informes/adams-transcripcion/ciego-out/<lote>/desacuerdos.json`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BASE = RAIZ / "informes" / "adams-transcripcion"
LETRAS = "abcd"


def leer(ruta: Path):
    return json.loads(ruta.read_text(encoding="utf-8"))


def escribir(ruta: Path, datos) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def preparar(lote: str) -> int:
    total = 0
    for ruta in sorted((BASE / lote).glob("[0-9][0-9].json")):
        datos = leer(ruta)
        salida = {
            "caso": datos["caso"],
            "contexto_md": datos["contexto_md"],
            "preguntas": [
                {"n": p["n"], "e": p["e"], "o": p["o"], "necesita_figura": bool(p.get("necesita_figura"))}
                for p in datos["preguntas"]
            ],
        }
        escribir(BASE / "ciego-in" / lote / ruta.name, salida)
        total += 1
    print(f"{total} enunciados sin solución en {BASE / 'ciego-in' / lote}")
    return 0


def comparar(lote: str) -> int:
    desacuerdos: dict[str, list] = {}
    sin_respuesta = 0
    acuerdos = 0
    filas = 0
    for ruta in sorted((BASE / lote).glob("[0-9][0-9].json")):
        ciego_ruta = BASE / "ciego-out" / lote / ruta.name
        if not ciego_ruta.is_file():
            continue
        libro = leer(ruta)["soluciones"]
        ciego = leer(ciego_ruta)
        lista = []
        for n, solucion in libro.items():
            filas += 1
            respuesta = (ciego.get(n) or {}).get("letra", "").lower()
            if respuesta not in LETRAS:
                sin_respuesta += 1
                lista.append({"n": int(n), "libro": solucion["letra"], "ciego": None, "razon": ""})
            elif respuesta == solucion["letra"].lower():
                acuerdos += 1
            else:
                lista.append({"n": int(n), "libro": solucion["letra"], "ciego": respuesta,
                              "razon": (ciego.get(n) or {}).get("razon", "")})
        desacuerdos[ruta.stem] = lista
        print(f"  caso {ruta.stem}: {40 - len(lista)}/40 de acuerdo; discrepan {[d['n'] for d in lista]}")
    escribir(BASE / "ciego-out" / lote / "desacuerdos.json", desacuerdos)
    if filas:
        print(f"total: {acuerdos}/{filas} de acuerdo ({100 * acuerdos / filas:.0f} %), {sin_respuesta} sin respuesta")
    return 0


def adjudicar(lote: str) -> int:
    """Reúne por caso lo que un revisor debe decidir: desacuerdos, retenciones del explicador y figuras."""
    desacuerdos_ruta = BASE / "ciego-out" / lote / "desacuerdos.json"
    desacuerdos = leer(desacuerdos_ruta) if desacuerdos_ruta.is_file() else {}
    total = 0
    for ruta in sorted((BASE / lote).glob("[0-9][0-9].json")):
        caso = ruta.stem
        datos = leer(ruta)
        explicaciones_ruta = BASE / "explicaciones" / lote / ruta.name
        explicaciones = (leer(explicaciones_ruta).get("preguntas") or {}) if explicaciones_ruta.is_file() else {}
        pendientes = {}
        for fila in desacuerdos.get(caso, []):
            pendientes[str(fila["n"])] = {"n": fila["n"], "libro": fila["libro"], "ciego": fila["ciego"],
                                          "razon_ciego": fila["razon"], "motivo": "desacuerdo con la resolución a ciegas"}
        for n, ficha in explicaciones.items():
            if ficha.get("retener"):
                pendientes.setdefault(n, {"n": int(n), "libro": datos["soluciones"][n]["letra"], "ciego": None,
                                          "razon_ciego": "", "motivo": ""})
                pendientes[n]["motivo_explicador"] = ficha["retener"]
        for p in datos["preguntas"]:
            n = str(p["n"])
            if p.get("necesita_figura"):
                pendientes.setdefault(n, {"n": p["n"], "libro": datos["soluciones"][n]["letra"], "ciego": None,
                                          "razon_ciego": "", "motivo": ""})
                pendientes[n]["necesita_figura"] = p.get("notas") or True
        if pendientes:
            escribir(BASE / "adjudicacion-in" / lote / ruta.name, sorted(pendientes.values(), key=lambda f: f["n"]))
            total += len(pendientes)
            print(f"  caso {caso}: {len(pendientes)} por adjudicar")
    print(f"{total} preguntas por adjudicar en {BASE / 'adjudicacion-in' / lote}")
    return 0


def main(argumentos: list[str]) -> int:
    acciones = {"preparar": preparar, "comparar": comparar, "adjudicar": adjudicar}
    if len(argumentos) != 2 or argumentos[0] not in acciones:
        print(__doc__)
        return 2
    return acciones[argumentos[0]](argumentos[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
