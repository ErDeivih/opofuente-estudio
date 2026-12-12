"""Aplica propuestas de explicación (`x`/`w`) de revision-cruzada2 por el mecanismo de publicación.

Es idempotente. Escribe `x` en `datos/fondo/aportes/explicaciones-revisadas.json`
(con `huella` y `previo`, como `explicaciones_nuevas.py`) y `w` en
`datos/fondo/aportes/opciones-incorrectas.json` (con su huella de opciones):
`publicar_estudio.py` los recoge con `aplicar_revision`/`aplicar_opciones` antes
de publicar y solo los aplica si la huella sigue coincidiendo con el enunciado,
las opciones y la clave revisados. Las propuestas con `clave_ok` distinto de
`True` no se aplican nunca: quedan como dudas para revisión humana.
Sin id coincidente en lo publicado no se toca nada.

Por defecto hace simulacro (`--dry-run`); para escribir los ficheros vivos hay
que pasar `--aplicar` expresamente. Las pruebas usan `planificar` sobre copias.
"""

import argparse
from collections import Counter
import json
import re
from pathlib import Path

from explicaciones_revision import huella_explicacion, huella_opciones, huella_texto
from opciones_incorrectas import LETRAS, PALABRAS
from publicar_estudio import APORTES, OUT, ROOT, atomic_json, encode, load

EDITORIAL = APORTES / "explicaciones-revisadas.json"
OPCIONES = APORTES / "opciones-incorrectas.json"
PROPUESTAS = ROOT / "informes" / "revision-cruzada2" / "datos" / "explicaciones-nuevas.json"
SAFEGUARD = re.compile(r"\b(?:exploit|payload|shellcode)\b", re.I)
LOTE = "revision-cruzada2-explicaciones"


def preguntas_publicadas(manifiesto=None):
    """Resuelve cada id a (pregunta publicada, contexto de caso) como `candidates()`."""
    manifiesto = manifiesto or load(OUT / "indice.json")
    resueltas = {}
    for bloque in manifiesto["blocks"]:
        for q in load(OUT / bloque["file"]):
            resueltas[q["id"]] = (dict(q), "")
    for caso in load(OUT / manifiesto["caseFile"]):
        for q in caso["questions"]:
            resueltas[q["id"]] = (dict(q), (caso.get("context") or "")[:3800])
    return resueltas


def texto_valido(texto):
    texto = (texto or "").strip()
    palabras = len(texto.split())
    return bool(20 <= palabras <= 150 and not LETRAS.search(texto) and not SAFEGUARD.search(texto))


def motivos_validos(w, pregunta):
    if not isinstance(w, list) or len(w) != len(pregunta["o"]):
        return False
    c = pregunta["c"]
    if type(c) is not int or not 0 <= c < len(w) or w[c] != "":
        return False
    for i, texto in enumerate(w):
        if i == c:
            continue
        if not isinstance(texto, str) or not PALABRAS[0] <= len(texto.split()) <= PALABRAS[1]:
            return False
        if LETRAS.search(texto) or SAFEGUARD.search(texto):
            return False
    return True


def entrada_editorial(pregunta, contexto, propuesta):
    entrada = {
        "x": propuesta["x"].strip(),
        "huella": huella_explicacion(pregunta, contexto),
        "previo": huella_texto(pregunta.get("x")),
        "lote": LOTE,
    }
    fuente = propuesta.get("fuente") or ""
    if isinstance(fuente, str) and fuente.startswith("https://"):
        entrada["referencia"] = fuente
    return entrada


def planificar(propuestas, resueltas, editorial, opciones):
    """Devuelve (editorial, opciones, resumen) sin tocar disco. Idempotente."""
    editorial = dict(editorial)
    opciones = dict(opciones)
    resumen = Counter()
    avisos = []
    for propuesta in propuestas:
        qid = propuesta.get("id")
        if propuesta.get("clave_ok") is not True:
            resumen["duda_no_aplicada"] += 1
            continue
        if qid not in resueltas:
            resumen["no_encontrado"] += 1
            avisos.append(qid)
            continue
        pregunta, contexto = resueltas[qid]
        if type(pregunta.get("c")) is not int or not texto_valido(propuesta.get("x")) \
                or not motivos_validos(propuesta.get("w"), pregunta):
            resumen["propuesta_invalida"] += 1
            avisos.append(qid)
            continue
        editorial[qid] = entrada_editorial(pregunta, contexto, propuesta)
        opciones[qid] = {
            "w": [t.strip() for t in propuesta["w"]],
            "huella": huella_opciones(pregunta, contexto or pregunta.get("context") or ""),
            "modelo": LOTE,
        }
        resumen["aplicada"] += 1
    resumen["avisos"] = avisos
    return editorial, opciones, dict(resumen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--propuestas", default=str(PROPUESTAS))
    parser.add_argument("--aplicar", action="store_true",
                        help="Escribe los ficheros vivos; sin esto solo simula.")
    args = parser.parse_args()
    propuestas = load(Path(args.propuestas))
    if isinstance(propuestas, dict):
        propuestas = propuestas.get("propuestas") or propuestas.get("items") or []
    editorial = load(EDITORIAL) if EDITORIAL.exists() else {}
    opciones = load(OPCIONES) if OPCIONES.exists() else {}
    nuevo_editorial, nuevo_opciones, resumen = planificar(
        propuestas, preguntas_publicadas(), editorial, opciones)
    print({**resumen, "aplicar": args.aplicar})
    if args.aplicar:
        atomic_json(EDITORIAL, encode(nuevo_editorial))
        atomic_json(OPCIONES, encode(nuevo_opciones))


if __name__ == "__main__":
    main()
