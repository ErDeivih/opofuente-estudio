"""Aplica las correcciones de clave y de explicación confirmadas por doble control (informes/revision-dudas).

- CLAVE_ERRÓNEA confirmada -> entrada en `correcciones-editoriales.json` (nueva clave).
- CLAVE_OK con `x_corregida_si_procede` -> `explicaciones-revisadas.json` (con la huella vigente).
Es idempotente. Las preguntas con clave cambiada quedan en `informes/revision-dudas/clave-cambiada.json` para regenerar
su explicación y sus «por qué no».
"""

import json
from pathlib import Path

from explicaciones_revision import huella_explicacion, huella_texto
from publicar_estudio import APORTES, ROOT, atomic_json, encode, load

DIR = ROOT / "informes" / "revision-dudas"
CORRECCIONES = APORTES / "preguntas" / "correcciones-editoriales.json"
EDITORIAL = APORTES / "explicaciones-revisadas.json"


def filas_publicadas():
    filas = {}
    for ruta in sorted((ROOT / "app" / "estudio-datos").glob("*.json")):
        datos = load(ruta)
        for item in datos if isinstance(datos, list) else []:
            if not isinstance(item, dict):
                continue
            if "questions" in item:
                for pregunta in item["questions"]:
                    if pregunta.get("id"):
                        filas[pregunta["id"]] = (pregunta, item.get("context", ""))
            elif "id" in item and "o" in item:
                filas[item["id"]] = (item, "")
    return filas


def main():
    resultado = load(DIR / "resultado.json")
    contra = load(DIR / "contra-revision.json")
    correcciones = load(CORRECCIONES)
    entradas = {e["id"]: e for e in correcciones["entries"]}
    cambiadas = {}
    filas_actuales = {}
    for qid, veredicto in resultado.items():
        revision = contra.get(qid, {})
        if veredicto["veredicto"] == "CLAVE_ERRÓNEA" and revision.get("estado") == "CONFIRMADA":
            nueva = revision.get("clave_tuya")
            if nueva != veredicto.get("clave_propuesta") or not isinstance(nueva, int) or not 0 <= nueva <= 3:
                continue
            previa = entradas.get(qid, {})
            entradas[qid] = {**previa, "id": qid, "c": nueva, "key_status": previa.get("key_status", "revisada"),
                             "note": f"Doble control editorial: {veredicto['motivo']}"[:600]}
            cambiadas[qid] = nueva
    estructuradas = DIR / "ambiguas-estructuradas.json"
    reescritas = {}
    if estructuradas.exists():
        for qid, fila in load(estructuradas).items():
            if resultado.get(qid, {}).get("veredicto") != "AMBIGUA" or contra.get(qid, {}).get("estado") != "CONFIRMADA":
                continue
            opciones, clave = fila.get("o"), fila.get("c")
            if fila.get("retirar") or fila.get("verificada") is not True or not isinstance(clave, int) or not 0 <= clave <= 3:
                continue
            if opciones is not None and (not isinstance(opciones, list) or len(opciones) != 4
                                         or not all(isinstance(o, str) and o.strip() for o in opciones)):
                continue
            if not (opciones or fila.get("e")) and clave == filas_actuales.get(qid):
                continue
            previa = entradas.get(qid, {})
            entrada = {**previa, "id": qid, "c": clave, "key_status": previa.get("key_status", "revisada"),
                       "note": f"Doble control editorial (enunciado ambiguo): {fila.get('nota', '')}"[:600]}
            if fila.get("e"):
                entrada["e"] = fila["e"].strip()
            if opciones:
                entrada["o"] = [o.strip() for o in opciones]
            entradas[qid] = entrada
            reescritas[qid] = clave
    correcciones["entries"] = list(entradas.values())
    atomic_json(CORRECCIONES, encode(correcciones))
    atomic_json(DIR / "clave-cambiada.json", encode(cambiadas))
    atomic_json(DIR / "reescritas.json", encode(reescritas))
    filas = filas_publicadas()
    editorial = load(EDITORIAL) if EDITORIAL.exists() else {}
    corregidas = 0
    for qid, revision in contra.items():
        texto = revision.get("x_corregida_si_procede")
        if not texto or resultado[qid]["veredicto"] != "CLAVE_OK" or qid not in filas:
            continue
        pregunta, contexto = filas[qid]
        previo = editorial.get(qid, {}).get("previo", huella_texto(pregunta.get("x")))
        editorial[qid] = {"x": texto.strip(), "huella": huella_explicacion(pregunta, contexto), "previo": previo,
                          "hydrogen": "doble-control", "haiku": "doble-control", "lote": "revision-dudas"}
        corregidas += 1
    atomic_json(EDITORIAL, encode(editorial))
    print({"claves_cambiadas": len(cambiadas), "reescritas": len(reescritas), "x_corregidas": corregidas, "filas_encontradas": len(filas)})


if __name__ == "__main__":
    main()
