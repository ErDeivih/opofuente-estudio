"""Aplica las decisiones del tercer voto con acuerdo total Spark/DeepSeek (informes/revision-dudas).

Es idempotente. Escribe en `correcciones-editoriales.json` los cambios de clave y las
reescrituras (como `aplicar_revision_dudas.py`) y en `cotejo-hold.json` las retiradas:
`publicar_estudio.py` retira esas filas del banco antes de aplicar correcciones, así
quedan fuera de toda práctica puntuable. Un `key_status` en correcciones no excluye
por sí solo: la publicación solo aplica entradas con clave válida y solo trata
«fuente» de forma especial. También escribe `regenerar-ids-tercer-voto.json` con los
ids cuya explicación y «por qué no» hay que regenerar. `p-12d85ccd33` queda fuera
siempre (desacuerdo). Sin id coincidente en el banco publicado no se toca nada.
"""

from collections import Counter
import json

from aplicar_revision_dudas import filas_publicadas
from publicar_estudio import APORTES, D, ROOT, atomic_json, encode, load, normalize

DIR = ROOT / "informes" / "revision-dudas"
CORRECCIONES = APORTES / "preguntas" / "correcciones-editoriales.json"
HOLD = ROOT / "datos" / "fondo" / "cotejo-hold.json"
EXCLUIDO = "p-12d85ccd33"

# Opciones redactadas para este voto (una sola correcta, distractores falsos),
# según la corrección descrita en tercer-voto.json y contraste-tercer-voto.json:
# - TIA-942: ER, MDA e IDA sí son áreas; «Independent Area» no existe (clave 3).
# - Directorio Activo: ADUC permite deshabilitar y eliminar cuentas de equipo
#   (0 y 1 falsas), el límite NetBIOS es 15 caracteres (2, cierta) y ADUC no
#   asigna IP estáticas (3, falsa).
# - SQL: NOT EXISTS correlacionando por evaluación solo deja las evaluaciones
#   sin otro criterio (0, cierta); sin exclusión, con UNION o correlacionando
#   por criterio las demás no obtienen ese conjunto.
OPCIONES_PROPIAS = {
    "p-55f97837b0": [
        "Área de entrada o “Entrance Room” (ER)",
        "Área principal de distribución o “Main Distribution Area” (MDA)",
        "Área de distribución intermedia o “Intermediate Distribution Area” (IDA)",
        "Área independiente o “Independent Area”",
    ],
    "p-9d326c0bb1": [
        "Desde la consola de Directorio Activo, podemos eliminar una cuenta de equipo, pero no podemos deshabilitarla",
        "Desde la consola de Directorio Activo, podemos deshabilitar una cuenta de equipo, pero no podemos eliminarla",
        "El nombre de las cuentas de equipo no debe superar los 15 caracteres (límite NetBIOS)",
        "Desde la consola de Directorio Activo, podemos asignar al equipo una dirección IP estática",
    ],
    "p-8efce9e3be": [
        "SELECT p1.evaluacion FROM puntuacion p1 WHERE p1.criterio = 'medioambiente' AND NOT EXISTS (SELECT 1 FROM puntuacion p2 WHERE p2.evaluacion = p1.evaluacion AND p2.criterio <> 'medioambiente')",
        "SELECT evaluacion FROM puntuacion WHERE criterio = 'medioambiente'",
        "SELECT p1.evaluacion FROM puntuacion p1 WHERE p1.criterio = 'medioambiente' UNION SELECT p2.evaluacion FROM puntuacion p2 WHERE p2.criterio <> 'medioambiente'",
        "SELECT p1.evaluacion FROM puntuacion p1 WHERE p1.criterio = 'medioambiente' AND NOT EXISTS (SELECT 1 FROM puntuacion p2 WHERE p2.criterio = p1.criterio AND p2.criterio <> 'medioambiente')",
    ],
}


def opciones_validas(opciones, clave):
    return (isinstance(clave, int) and not isinstance(clave, bool) and 0 <= clave <= 3
            and isinstance(opciones, list) and len(opciones) == 4
            and all(isinstance(o, str) and o.strip() for o in opciones)
            and len({normalize(o) for o in opciones}) == 4)


def decisiones_aplicables(tercero, contraste):
    por_id = {fila["id"]: fila for fila in tercero}
    decisiones = []
    for fila in contraste:
        qid = fila.get("id")
        if fila.get("acuerdo") != "total" or qid == EXCLUIDO or qid not in por_id:
            continue
        voto = por_id[qid]
        opciones = voto.get("opciones_propuestas")
        if qid in OPCIONES_PROPIAS:
            opciones = list(OPCIONES_PROPIAS[qid])
        decisiones.append({
            "id": qid, "decision": voto.get("decision"), "clave_final": voto.get("clave_final"),
            "enunciado_propuesto": voto.get("enunciado_propuesto"), "opciones_propuestas": opciones,
            "fuente": voto.get("fuente") or "", "motivo": voto.get("motivo") or "",
        })
    return decisiones


def detalle_retirada(motivo, extra=""):
    razon = motivo.split("Tercer voto:")[-1].strip() if "Tercer voto:" in motivo else motivo.strip()
    if not razon.startswith("retirar"):
        razon = f"retirar. {razon}"
    return f"Tercer voto (acuerdo total): {razon}{extra}"


def entrada_correccion(previa, fila, sin_clave_en_banco=False):
    # Sin clave válida en el banco, la publicación solo deja la pregunta puntuable
    # (`cotejada_fuente`) si la corrección lleva «fuente»: si no, queda sin verificar.
    previa_status = previa.get("key_status")
    entrada = {**previa, "id": fila["id"], "c": fila["clave_final"],
               "key_status": "fuente" if sin_clave_en_banco and previa_status in (None, "revisada")
               else (previa_status or "revisada"),
               "note": f"Tercer voto, acuerdo total Spark/DeepSeek ({fila['decision']}): {fila['motivo']}"[:600]}
    if fila.get("enunciado_propuesto"):
        entrada["e"] = fila["enunciado_propuesto"].strip()
    if fila.get("opciones_propuestas"):
        entrada["o"] = [o.strip() for o in fila["opciones_propuestas"]]
    if str(fila.get("fuente") or "").startswith("https://"):
        entrada["source"] = fila["fuente"]
    return entrada


def planificar(entradas, hold_ids, hold_detalles, decisiones, ids_en_banco, claves_publicadas=None,
               sin_clave_en_banco=()):
    entradas = dict(entradas)
    hold_ids = list(hold_ids)
    hold_detalles = dict(hold_detalles)
    regenerar, retiradas_en_vez, avisos = [], [], []
    resumen = Counter()

    def retirar(fila, en_vez_de_reescribir=False):
        extra = " La reescritura propuesta no garantiza una única respuesta; se retira en su lugar." \
            if en_vez_de_reescribir else ""
        if fila["id"] not in hold_ids:
            hold_ids.append(fila["id"])
        hold_detalles[fila["id"]] = detalle_retirada(fila["motivo"], extra)
        resumen["retirar"] += 1
        if en_vez_de_reescribir:
            resumen["reescribir_retirada"] += 1
            retiradas_en_vez.append(fila["id"])

    for fila in decisiones:
        qid, decision = fila["id"], fila["decision"]
        if qid not in ids_en_banco:
            resumen["no_encontrado"] += 1
            avisos.append(qid)
            continue
        if decision in ("mantener", "sin_decision"):
            resumen[decision] += 1
            if (decision == "mantener" and claves_publicadas is not None
                    and claves_publicadas.get(qid) != fila["clave_final"]):
                avisos.append(qid)
            continue
        if decision == "retirar":
            retirar(fila)
            continue
        if decision not in ("cambiar_clave", "reescribir"):
            resumen["sin_decision"] += 1
            continue
        opciones = fila.get("opciones_propuestas")
        enunciado = fila.get("enunciado_propuesto")
        if (not opciones_validas(opciones, fila["clave_final"]) if opciones else
                not (isinstance(fila["clave_final"], int) and 0 <= fila["clave_final"] <= 3)) \
                or (enunciado is not None and not (isinstance(enunciado, str) and enunciado.strip())):
            retirar(fila, en_vez_de_reescribir=True)
            continue
        entradas[qid] = entrada_correccion(entradas.get(qid, {}), fila, qid in sin_clave_en_banco)
        regenerar.append(qid)
        resumen[decision] += 1
    resumen["avisos"] = avisos
    resumen["retiradas_en_vez_de_reescribir"] = retiradas_en_vez
    resumen["regenerar"] = len(regenerar)
    return entradas, hold_ids, hold_detalles, regenerar, dict(resumen)


def main():
    tercero = load(DIR / "tercer-voto.json")
    contraste = load(DIR / "contraste-tercer-voto.json")
    correcciones = load(CORRECCIONES)
    entradas = {e["id"]: e for e in correcciones["entries"]}
    hold = load(HOLD) if HOLD.exists() else {"ids": [], "detalles": {}}
    filas = filas_publicadas()
    banco = {p["id"]: p for p in load(D / "preguntas.js")}
    sin_clave = {qid for qid, p in banco.items()
                 if not (type(p.get("c")) is int and 0 <= p["c"] <= 3)}
    decisiones = decisiones_aplicables(tercero, contraste)
    # El banco origen y las filas ya apartadas cuentan como coincidentes: reaplicar
    # tras publicar no debe perder las retiradas ya aplicadas.
    en_banco = set(banco) | set(filas) | set(hold["ids"])
    entradas, hold_ids, hold_detalles, regenerar, resumen = planificar(
        entradas, hold["ids"], hold.get("detalles", {}), decisiones, en_banco,
        {qid: pregunta.get("c") for qid, (pregunta, _) in filas.items()}, sin_clave)
    correcciones["entries"] = list(entradas.values())
    atomic_json(CORRECCIONES, encode(correcciones))
    hold["ids"] = hold_ids
    hold["detalles"] = hold_detalles
    atomic_json(HOLD, (json.dumps(hold, ensure_ascii=False, indent=1) + "\n").encode())
    atomic_json(DIR / "regenerar-ids-tercer-voto.json", encode(regenerar))
    print({"decisiones": len(decisiones), **resumen, "filas_encontradas": len(filas)})


if __name__ == "__main__":
    main()
