"""Convierte las transcripciones ADAMS en registros de aportes que `publicar_estudio.py` incorpora.

Uso:  python herramientas/integrar_adams_registros.py sup3 [--casos 1 2 3] [--sin-escribir]

Entradas (todas bajo `informes/adams-transcripcion/`, ignoradas por git):
  <lote>/NN.json                    transcripción desde las fotos (enunciado, preguntas, solucionario)
  explicaciones/<lote>/NN.json      {"titulo_caso": "...", "preguntas": {"1": {"x": "...", "topic": "b3-t02",
                                     "retener": "", "figura_ok": false}}}
  ciego-out/<lote>/desacuerdos.json preguntas donde la resolución a ciegas no coincide con la clave del libro
  adjudicacion/<lote>/NN.json       {"7": {"decision": "aceptar" | "retener", "motivo": "..."}} para esos casos

Salida: `datos/fondo/aportes/examenes/<lote>-supuesto-NN.json` (estado «cotejado», clave «fuente»).
Una pregunta solo es jugable si la clave del libro casa con el texto impreso de su opción, tiene
explicación y no depende de una figura sin transcribir; el resto se aparta con su motivo. Un caso sin
fichero de explicaciones no se escribe. Si ya había un registro parcial se copia antes a
`informes/adams-transcripcion/registros-previos/`.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validar_transcripcion_adams import LETRAS, UMBRAL_TEXTO, parecido  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
BASE = RAIZ / "informes" / "adams-transcripcion"
DESTINO = RAIZ / "datos" / "fondo" / "aportes" / "examenes"
PREVIOS = BASE / "registros-previos"

REMITE_A_LETRA = re.compile(r"(?<![\w.(])[a-dA-D]\)\s*(?:y|e|o|ni|,)\s*[a-dA-D]\)")

LOTES = {
    "sup3": {"bloque": "b3", "tomo": "Desarrollo de sistemas", "etiqueta": "ADAMS Desarrollo"},
    "sup4": {"bloque": "b4", "tomo": "Sistemas y comunicaciones", "etiqueta": "ADAMS Sistemas"},
}


def leer(ruta: Path):
    return json.loads(ruta.read_text(encoding="utf-8"))


def motivo_retencion(pregunta, solucion, explicacion, desacuerdo, adjudicacion) -> str:
    """Devuelve el motivo para apartar la pregunta o cadena vacía si es jugable."""
    n = str(pregunta["n"])
    if not solucion or str(solucion.get("letra", "")).lower() not in LETRAS:
        return "El solucionario no da una letra legible para esta pregunta."
    if len(pregunta["o"]) != 4:
        return "La transcripción no recoge las cuatro opciones."
    if any(REMITE_A_LETRA.search(opcion) for opcion in pregunta["o"]):
        return "Una opción remite a otras por su letra («a) y b)») y se rompería al barajar las opciones."
    letra = LETRAS.index(solucion["letra"].lower())
    texto = solucion.get("texto", "")
    if texto and parecido(texto, pregunta["o"][letra]) < UMBRAL_TEXTO:
        return "La letra del solucionario no casa con el texto impreso de esa opción."
    if pregunta.get("necesita_figura") and not explicacion.get("figura_ok"):
        return "Depende de una figura del libro que no se ha podido pasar a texto."
    if explicacion.get("retener"):
        return str(explicacion["retener"])
    if not str(explicacion.get("x", "")).strip():
        return "Sin explicación revisada."
    if n in desacuerdo:
        decision = (adjudicacion.get(n) or {}).get("decision")
        if decision == "aceptar":
            return ""
        return (adjudicacion.get(n) or {}).get("motivo") or \
            "La resolución a ciegas discrepa de la clave del libro y no está adjudicada."
    return ""


def construir(lote: str, caso: int, previo_existente: bool):
    ajustes = LOTES[lote]
    trans_ruta = BASE / lote / f"{caso:02}.json"
    expl_ruta = BASE / "explicaciones" / lote / f"{caso:02}.json"
    if not trans_ruta.is_file() or not expl_ruta.is_file():
        return None, "falta transcripción o explicaciones"
    trans, expl = leer(trans_ruta), leer(expl_ruta)
    desacuerdos_ruta = BASE / "ciego-out" / lote / "desacuerdos.json"
    desacuerdo = {str(d["n"]) for d in (leer(desacuerdos_ruta).get(f"{caso:02}", []) if desacuerdos_ruta.is_file() else [])}
    adjudicacion_ruta = BASE / "adjudicacion" / lote / f"{caso:02}.json"
    adjudicacion = leer(adjudicacion_ruta) if adjudicacion_ruta.is_file() else {}
    identificador = f"{lote}-supuesto-{caso:02}"
    preguntas = []
    apartadas = 0
    for p in trans["preguntas"]:
        n = str(p["n"])
        solucion = trans["soluciones"].get(n)
        e_expl = dict((expl.get("preguntas") or {}).get(n, {}))
        decision = adjudicacion.get(n) or {}
        enunciado, opciones = p["e"], list(p["o"])
        if decision.get("decision") == "aceptar":
            # La explicación de una pregunta con desacuerdo o con figura la redacta quien la adjudica,
            # que además puede corregir el enunciado o las opciones contra la foto y aportar la figura.
            e_expl.update({k: decision[k] for k in ("x", "topic", "pdfSection") if decision.get(k)})
            # Quien adjudica ha revisado el motivo por el que el redactor retuvo la pregunta y la acepta.
            e_expl.pop("retener", None)
            # Y ha mirado la figura, si la hay: la incluye en el enunciado corregido o comprueba que no hace falta.
            e_expl["figura_ok"] = True
            corrige = decision.get("corrige") or {}
            enunciado = corrige.get("e", enunciado)
            if len(corrige.get("o") or []) == 4:
                opciones = list(corrige["o"])
            if decision.get("figura_md"):
                enunciado = f"{enunciado}\n\n{decision['figura_md'].strip()}"
                e_expl["figura_ok"] = True
        pregunta = {**p, "e": enunciado, "o": opciones}
        motivo = motivo_retencion(pregunta, solucion, e_expl, desacuerdo, adjudicacion)
        fila = {
            "id": f"{identificador}-{p['n']:03}", "number": p["n"], "page": p.get("pagina"),
            "block": ajustes["bloque"], "context": "caso", "e": enunciado, "o": opciones,
        }
        letra = (solucion or {}).get("letra", "").upper()
        evidencia = {"key": "Solucionario editorial del tomo, cotejado con el texto impreso de la opción",
                     "key_pages": trans.get("paginas_soluciones"), "stem": p.get("pagina"), "printed_letter": letra}
        if motivo:
            apartadas += 1
            evidencia["hold_reason"] = motivo
        else:
            fila["c"] = LETRAS.index(letra.lower())
            fila["x"] = e_expl["x"].strip()
        if e_expl.get("topic"):
            fila["topic"] = e_expl["topic"]
        if e_expl.get("pdfSection"):
            fila["pdfSection"] = e_expl["pdfSection"]
        fila["evidence"] = evidencia
        preguntas.append(fila)
    # Una pregunta adjudicada sin tema hereda el más frecuente de su supuesto, que es su materia común.
    temas = Counter(f["topic"] for f in preguntas if f.get("topic"))
    if temas:
        habitual = temas.most_common(1)[0][0]
        for fila in preguntas:
            fila.setdefault("topic", habitual)
    titulo_caso = (expl.get("titulo_caso") or trans.get("titulo") or "").strip()
    titulo = f"{ajustes['etiqueta']} · Supuesto {caso}" + (f" · {titulo_caso}" if titulo_caso else "")
    registro = {
        "id": identificador, "status": "cotejado",
        "source": {"local": f"E:/Armadanzas/escaneo-libros/data/books/{lote}",
                   "pages": [*trans.get("paginas_enunciado", [])[:1], *trans.get("paginas_enunciado", [])[-1:]]},
        "exercise": {"administration": "ADAMS", "body": f"ADAMS · {ajustes['tomo']}", "convocatoria": lote,
                     "turno": None, "date": None, "model": "unico", "items_expected": 40, "minutes": None,
                     "penalty": None, "options": 4},
        "contexts": {"caso": trans["contexto_md"]},
        "answer_key": {"local": ", ".join(trans.get("paginas_soluciones", [])),
                       "document": f"Solucionario editorial del tomo {ajustes['tomo']}"},
        "key_status": "fuente",
        "questions": preguntas,
        "issues": [{"kind": "cotejo",
                    "detail": f"{len(preguntas) - apartadas} de {len(preguntas)} preguntas jugables; "
                              f"{apartadas} apartadas con su motivo. Incidencias de la transcripción: "
                              + " | ".join(trans.get("incidencias", []))[:1500]}],
        "app": {"exam_id": identificador, "title": titulo},
    }
    return registro, f"{len(preguntas) - apartadas} jugables, {apartadas} apartadas"


def main(argumentos: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lote", choices=sorted(LOTES))
    parser.add_argument("--casos", nargs="*", type=int)
    parser.add_argument("--sin-escribir", action="store_true")
    opciones = parser.parse_args(argumentos)
    casos = opciones.casos or sorted(int(r.stem) for r in (BASE / opciones.lote).glob("[0-9][0-9].json"))
    escritos = 0
    for caso in casos:
        destino = DESTINO / f"{opciones.lote}-supuesto-{caso:02}.json"
        registro, nota = construir(opciones.lote, caso, destino.is_file())
        if registro is None:
            print(f"  caso {caso:02}: omitido ({nota})")
            continue
        print(f"  caso {caso:02}: {nota}")
        if opciones.sin_escribir:
            continue
        if destino.is_file():
            PREVIOS.mkdir(parents=True, exist_ok=True)
            copia = PREVIOS / destino.name
            if not copia.exists():
                shutil.copy2(destino, copia)
        destino.write_text(json.dumps(registro, ensure_ascii=False, indent=1), encoding="utf-8")
        escritos += 1
    print(f"{escritos} registros escritos en {DESTINO}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
