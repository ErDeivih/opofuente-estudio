"""Aplica el arbitraje S3 de claves (revision-cruzada2) por el mecanismo del tercer voto.

Cinco dudas con `clave_propuesta` en `explicaciones-nuevas.json` (arbitraje Spark
con fuente primaria, `informes/revision-cruzada2/datos/explicaciones-revision.md`)
y cuatro retiradas de los arbitrajes por tema (`b1-t01/3-arbitro.json` y
`b3-t02/3-arbitro.json`, campo `claves_banco`):

- Clave de plantilla oficial (`proof=oficial` en lo publicado, con
  `keyState` `cotejada_fuente` u `oficial_sin_etiqueta`): NO se sobrescribe
  la clave. Se conserva la explicación vigente y se le añade una nota breve
  («La plantilla oficial marca X; según <norma/fuente> la correcta es Y; es
  una respuesta impugnable»). La nota va en el campo `x` de la entrada de
  `correcciones-editoriales.json`, que `publicar_estudio.py` recoge como
  explicación (`xa`) conservando clave y `key_status` previos.
- Clave no oficial (`proof=propuesta`/`fuente`): se cambia por el mecanismo
  de `aplicar_tercer_voto.py` (decisión `cambiar_clave`): entrada en
  `correcciones-editoriales.json` con la clave nueva, la `x` propuesta y
  la `w` propuesta en `opciones-incorrectas.json` con la huella calculada
  ya sobre la clave nueva (la que `publicar_estudio.py` reconstruirá al
  aplicar la corrección antes que `aplicar_opciones`).
- Sin clave alternativa verificable o ítem corrupto: retirada por
  `datos/fondo/cotejo-hold.json`, como las retiradas del tercer voto;
  `publicar_estudio.py` saca esas filas del banco antes de aplicar
  correcciones, así que quedan fuera de toda práctica puntuable.

Es idempotente. Por defecto hace simulacro (`--dry-run`); para escribir
los ficheros vivos hay que pasar `--aplicar` expresamente. Las pruebas
usan `planificar` sobre copias en memoria.

Orden obligatorio respecto a `aplicar_explicaciones.py`: este script se
aplica DESPUÉS de `aplicar_explicaciones.py --aplicar` y antes de
republicar con `publicar_estudio.py`. `aplicar_explicaciones.py` salta
siempre las propuestas con `clave_ok` distinto de `True` (las 16 dudas,
entre ellas estas 5 y `p-98bbd29efb`/`p-8085d2c41a`), así que nunca pisa
estas entradas ni siquiera si se reejecuta después: solo escribe `x`/`w`
de las propuestas válidas. Al republicar, la corrección de clave se
aplica antes que las explicaciones, por lo que la huella de `w` de la
clave cambiada debe calcularse con la clave nueva, como hace aquí.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

from aplicar_explicaciones import motivos_validos, preguntas_publicadas, texto_valido
from explicaciones_revision import huella_opciones
from publicar_estudio import APORTES, ROOT, atomic_json, encode, load

CORRECCIONES = APORTES / "preguntas" / "correcciones-editoriales.json"
HOLD = ROOT / "datos" / "fondo" / "cotejo-hold.json"
PROPUESTAS = ROOT / "informes" / "revision-cruzada2" / "datos" / "explicaciones-nuevas.json"
LOTE = "revision-cruzada2-claves-s3"
PREFIJO_DUDA = "[DUDA DE CLAVE] "
MARCA_IMPUGNABLE = "es una respuesta impugnable"

# Claves erróneas de forma comprobable según el arbitraje S3 (con
# `clave_propuesta` y `x`/`w` coherentes en `explicaciones-nuevas.json`).
# La fuente corta se usa en la nota de las claves oficiales y en el
# motivo trazable de la corrección.
FUENTE_CORTA = {
    "p-34f1daf4d1": "Microsoft Learn («KeInitializeEvent»: sincronización/notificación; HKCU guarda configuración de usuario)",
    "p-a9b826eb20": "el Estatuto de Castilla y León (LO 14/2007, art. 70.1) y la CE (art. 148.1): «dentro de su propio territorio» e «íntegramente»",
    "p-79c861640e": "la Ley 39/2015 (art. 11.1: basta la identidad con carácter general; art. 11.2: la firma es obligatoria para formular solicitudes e interponer recursos)",
    "p-bbd202a5d1": "NIST SP 800-61 (recopilar y preservar evidencias es Detección y Análisis; la contención detiene la propagación)",
    "p-ff71333080": "el Reglamento del Congreso (art. 113.1: la Ponencia eleva un informe; el dictamen lo emite la Comisión)",
}

# Sin clave alternativa verificable: retirada por `cotejo-hold.json`
# (arbitrajes Spark b1-t01 y b3-t02, campo `claves_banco`).
RETIRADAS = {
    "p-60163806": "retirar. El enunciado está truncado («¿Cuál es el máximo de candidatos que se pueden presentar…») y la clave publicada («el triple del número de puestos a cubrir») carece de sustento: la LOPJ (BOE-A-1985-12666, art. 567) no fija ningún máximo de candidatos para elegir a los vocales del CGPJ. Sin clave alternativa verificable (informe revision-cruzada2/b1-t01/3-arbitro.json, claves_banco).",
    "p-495e190c97": "retirar. La clave publicada es autocontradictoria: marca una supuesta versión nativa para Apple Silicon desde la 4.1.15 mientras su explicación afirma una primera versión de Windows 64 bits «5.4» que no existe y niega ese soporte nativo (openoffice.org: última versión 4.1.17, sin builds oficiales para Apple Silicon). Ninguna opción es correcta; sin alternativa verificable (informe revision-cruzada2/b3-t02/3-arbitro.json, claves_banco).",
    "p-98bbd29efb": "retirar. Enunciado mezclado: pregunta cuántos objetos de la clase Servicio puede haber en Programa1, pero los programas adjuntos son Alcance/Serie/Matriz/Ventana y falta el código necesario; además la explicación («auxiliar no instanciable») no concuerda con la clave publicada («depende del número de peticiones simultáneas»). Sin clave verificable en la fila (informe revision-cruzada2/b3-t02/3-arbitro.json, claves_banco; ya apartada como duda en explicaciones-nuevas.json).",
    "p-8085d2c41a": "retirar. Enunciado corrupto por OCR: fusiona en un solo ítem los ítems 8 a 15 de un cuestionario ADAMS con fragmentos de página, sin pregunta única recuperable (en datos/preguntas.json la clave ni siquiera es válida: c=-1). No utilizable como pregunta (informe revision-cruzada2/b3-t02/3-arbitro.json, claves_banco).",
}

CLAVES_OFICIALES_KEYSTATE = ("cotejada_fuente", "oficial_sin_etiqueta", "definitiva", "provisional")


def es_oficial(pregunta):
    """True si la clave publicada procede de la plantilla oficial del tribunal."""
    return (pregunta.get("proof") == "oficial"
            and pregunta.get("keyState") in CLAVES_OFICIALES_KEYSTATE)


def texto_sin_prefijo(texto):
    texto = (texto or "").strip()
    return texto[len(PREFIJO_DUDA):] if texto.startswith(PREFIJO_DUDA) else texto


def nota_oficial(clave_oficial, clave_propuesta, fuente_corta):
    return (f"La plantilla oficial marca {clave_oficial}; según {fuente_corta} "
            f"la correcta es {clave_propuesta}; es una respuesta impugnable.")


def explicacion_con_nota(pregunta, propuesta, clave_propuesta, fuente_corta):
    """Explicación vigente (o la propuesta si lo publicado no trae `x`) más la
    nota de impugnación, sin reescribir el texto base. La guardia sobre la
    marca evita duplicar la nota si ya se republicó una vez."""
    base = (pregunta.get("x") or "").strip() or texto_sin_prefijo(propuesta.get("x"))
    if MARCA_IMPUGNABLE in base:
        return base
    nota = nota_oficial(pregunta.get("c"), clave_propuesta, fuente_corta)
    return f"{base} {nota}".strip()


def entrada_correccion(previa, qid, clave, texto_x, nota, sin_clave_en_banco=False):
    # Mismo criterio que `aplicar_tercer_voto.entrada_correccion`: sin clave
    # válida en el banco, «fuente» es lo que deja la pregunta puntuable.
    previa_status = previa.get("key_status")
    entrada = {**previa, "id": qid, "c": clave,
               "key_status": "fuente" if sin_clave_en_banco and previa_status in (None, "revisada")
               else (previa_status or "revisada"),
               "note": nota[:600]}
    if texto_x:
        entrada["x"] = texto_x
    return entrada


def planificar(propuestas, resueltas, correcciones, opciones, hold_ids, hold_detalles):
    """Devuelve (correcciones, opciones, hold_ids, hold_detalles, resumen)
    sin tocar disco. Entradas y salidas son dicts por id. Idempotente."""
    correcciones = dict(correcciones)
    opciones = dict(opciones)
    hold_ids = list(hold_ids)
    hold_detalles = dict(hold_detalles)
    resumen = Counter()
    avisos = []
    por_id = {f.get("id"): f for f in propuestas if isinstance(f, dict)}

    for qid, fuente_corta in FUENTE_CORTA.items():
        propuesta = por_id.get(qid)
        clave_propuesta = propuesta.get("clave_propuesta") if propuesta else None
        if qid not in resueltas:
            resumen["no_encontrado"] += 1
            avisos.append(qid)
            continue
        if (not isinstance(clave_propuesta, int) or isinstance(clave_propuesta, bool)
                or not 0 <= clave_propuesta <= 3):
            resumen["propuesta_invalida"] += 1
            avisos.append(qid)
            continue
        pregunta, contexto = resueltas[qid]
        clave_publicada = pregunta.get("c")
        if type(clave_publicada) is not int or not 0 <= clave_publicada <= 3:
            resumen["propuesta_invalida"] += 1
            avisos.append(qid)
            continue
        if clave_publicada == clave_propuesta:
            resumen["ya_coherente"] += 1
            continue
        previa = correcciones.get(qid, {})
        if es_oficial(pregunta):
            texto_x = explicacion_con_nota(pregunta, propuesta, clave_propuesta, fuente_corta)
            nota_previa = str(previa.get("note") or "").strip()
            traza = (f"Revisión cruzada S3: plantilla oficial {clave_publicada}; "
                     f"correcta {clave_propuesta} según {fuente_corta}; impugnable.")
            nota = nota_previa if traza in nota_previa else f"{nota_previa} {traza}".strip()
            correcciones[qid] = entrada_correccion(
                previa, qid, clave_publicada, texto_x, nota)
            resumen["oficial_con_nota"] += 1
            continue
        texto_x = texto_sin_prefijo(propuesta.get("x"))
        corregida = {**pregunta, "c": clave_propuesta}
        if not texto_valido(texto_x) or not motivos_validos(propuesta.get("w"), corregida):
            resumen["propuesta_invalida"] += 1
            avisos.append(qid)
            continue
        nota = (f"Revisión cruzada S3, arbitraje Spark con fuente primaria según {fuente_corta}: "
                f"la clave publicada ({clave_publicada}) es errónea; clave cambiada a "
                f"{clave_propuesta}. Explicación y «por qué no» de explicaciones-nuevas.json "
                "(clave_propuesta).")
        correcciones[qid] = entrada_correccion(
            previa, qid, clave_propuesta, texto_x, nota)
        opciones[qid] = {
            "w": [t.strip() for t in propuesta["w"]],
            "huella": huella_opciones(corregida, contexto or pregunta.get("context") or ""),
            "modelo": LOTE,
        }
        resumen["clave_cambiada"] += 1

    for qid, motivo in RETIRADAS.items():
        if qid not in resueltas:
            resumen["no_encontrado"] += 1
            avisos.append(qid)
            continue
        if qid not in hold_ids:
            hold_ids.append(qid)
        hold_detalles[qid] = f"Revisión cruzada S3 (arbitraje Spark): {motivo}"
        resumen["retirada"] += 1

    resumen["avisos"] = avisos
    return correcciones, opciones, hold_ids, hold_detalles, dict(resumen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--propuestas", default=str(PROPUESTAS))
    parser.add_argument("--aplicar", action="store_true",
                        help="Escribe los ficheros vivos; sin esto solo simula.")
    args = parser.parse_args()
    propuestas = load(Path(args.propuestas))
    if isinstance(propuestas, dict):
        propuestas = propuestas.get("propuestas") or propuestas.get("items") or []
    correcciones_doc = load(CORRECCIONES)
    correcciones = {e["id"]: e for e in correcciones_doc.get("entries", [])}
    opciones = load(APORTES / "opciones-incorrectas.json") \
        if (APORTES / "opciones-incorrectas.json").exists() else {}
    hold = load(HOLD) if HOLD.exists() else {"ids": [], "detalles": {}}
    nuevo_corr, nuevo_opc, hold_ids, hold_detalles, resumen = planificar(
        propuestas, preguntas_publicadas(), correcciones, opciones,
        hold.get("ids", []), hold.get("detalles", {}))
    print({**resumen, "aplicar": args.aplicar})
    if args.aplicar:
        correcciones_doc["entries"] = list(nuevo_corr.values())
        atomic_json(CORRECCIONES, encode(correcciones_doc))
        atomic_json(APORTES / "opciones-incorrectas.json", encode(nuevo_opc))
        hold["ids"] = hold_ids
        hold["detalles"] = hold_detalles
        atomic_json(HOLD, (json.dumps(hold, ensure_ascii=False, indent=1) + "\n").encode())


if __name__ == "__main__":
    main()
