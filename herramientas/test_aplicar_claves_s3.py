import copy

from aplicar_claves_s3 import (CORRECCIONES, HOLD, MARCA_IMPUGNABLE, PROPUESTAS,
                               RETIRADAS, es_oficial, explicacion_con_nota, planificar)
from aplicar_explicaciones import preguntas_publicadas
from explicaciones_revision import aplicar_opciones
from publicar_estudio import APORTES, load

X = ("[DUDA DE CLAVE] El **concepto correcto** se define aquí con detalle "
     "suficiente para explicar por qué esta alternativa es la válida y qué "
     "la distingue de las demás sin nombrar ninguna letra ni posición alguna.")
W = ["Motivo de descarte uno con palabras suficientes para explicar el error.",
     "",
     "Motivo de descarte tres con palabras suficientes para explicar el error.",
     "Motivo de descarte cuatro con palabras suficientes para explicar el error."]


def pregunta(qid, c, proof, key_state, x="Explicación vigente de la pregunta publicada."):
    return {"id": qid, "e": "¿Pregunta?", "o": ["A", "B", "C", "D"], "c": c,
            "proof": proof, "keyState": key_state, "x": x}


def propuesta(qid, clave_propuesta, x=X, w=W):
    return {"id": qid, "x": x, "w": list(w), "fuente": "Fuente primaria",
            "clave_ok": False, "clave_propuesta": clave_propuesta}


def resueltas_sinteticas():
    return {
        # Oficial cotejada: conserva la clave 2 y solo añade la nota.
        "p-34f1daf4d1": (pregunta("p-34f1daf4d1", 2, "oficial", "cotejada_fuente"), ""),
        # Oficial sin etiqueta: conserva la clave 1 y solo añade la nota.
        "p-79c861640e": (pregunta("p-79c861640e", 1, "oficial", "oficial_sin_etiqueta"), ""),
        # No oficial (propuesta): cambia la clave a la propuesta.
        "p-ff71333080": (pregunta("p-ff71333080", 0, "propuesta", "propuesta"), ""),
        **{qid: (pregunta(qid, 1, "propuesta", "propuesta"), "") for qid in RETIRADAS},
    }


def propuestas_sinteticas():
    return [propuesta("p-34f1daf4d1", 0), propuesta("p-79c861640e", 2),
            propuesta("p-ff71333080", 1)]


def test_clasificacion_oficial_por_proof_y_keystate():
    assert es_oficial(pregunta("a", 0, "oficial", "cotejada_fuente"))
    assert es_oficial(pregunta("a", 0, "oficial", "oficial_sin_etiqueta"))
    assert not es_oficial(pregunta("a", 0, "propuesta", "propuesta"))
    assert not es_oficial(pregunta("a", 0, "fuente", "cotejada_fuente"))
    assert not es_oficial(pregunta("a", 0, "oficial", "sin_verificar"))


def test_oficial_conserva_clave_y_anade_nota_sin_tocar_opciones():
    correcciones, opciones, hold, detalles, resumen = planificar(
        propuestas_sinteticas(), resueltas_sinteticas(), {}, {"intacta": {"w": []}}, [], {})
    assert resumen["oficial_con_nota"] == 2
    assert correcciones["p-34f1daf4d1"]["c"] == 2
    assert correcciones["p-79c861640e"]["c"] == 1
    for qid in ("p-34f1daf4d1", "p-79c861640e"):
        texto = correcciones[qid]["x"]
        assert texto.startswith("Explicación vigente")
        assert MARCA_IMPUGNABLE in texto
        assert "La plantilla oficial marca" in texto
    assert opciones["intacta"] == {"w": []}
    assert "p-34f1daf4d1" not in opciones and "p-79c861640e" not in opciones


def test_no_oficial_cambia_clave_y_deja_x_w_coherentes():
    correcciones, opciones, hold, detalles, resumen = planificar(
        propuestas_sinteticas(), resueltas_sinteticas(), {}, {}, [], {})
    assert resumen["clave_cambiada"] == 1
    assert correcciones["p-ff71333080"]["c"] == 1
    assert not correcciones["p-ff71333080"]["x"].startswith("[DUDA DE CLAVE]")
    # La publicación reconstruiría la pregunta ya con la clave nueva:
    # la huella de `w` debe validar contra esa pregunta.
    elem = pregunta("p-ff71333080", 1, "propuesta", "propuesta")
    assert aplicar_opciones(elem, opciones)
    assert elem["w"] == W


def test_retiradas_van_a_hold_con_motivo():
    correcciones, opciones, hold, detalles, resumen = planificar(
        propuestas_sinteticas(), resueltas_sinteticas(), {}, {}, [], {})
    assert resumen["retirada"] == 4 == len(RETIRADAS)
    assert set(hold) == set(RETIRADAS)
    for qid in RETIRADAS:
        assert detalles[qid].startswith("Revisión cruzada S3 (arbitraje Spark): retirar.")
        assert qid not in correcciones


def test_planificar_es_idempotente_y_no_duplica_la_nota():
    una_vez = planificar(propuestas_sinteticas(), resueltas_sinteticas(), {}, {}, [], {})
    dos_veces = planificar(propuestas_sinteticas(), resueltas_sinteticas(),
                           una_vez[0], una_vez[1], una_vez[2], una_vez[3])
    assert dos_veces[:4] == una_vez[:4]
    # Si lo publicado ya trae la nota (republicado una vez), no se repite.
    resueltas = resueltas_sinteticas()
    qid = "p-79c861640e"
    resueltas[qid] = (pregunta(qid, 1, "oficial", "oficial_sin_etiqueta",
                               x=una_vez[0][qid]["x"]), "")
    texto = explicacion_con_nota(resueltas[qid][0], propuesta(qid, 2), 2, "norma")
    assert texto.count(MARCA_IMPUGNABLE) == 1


def test_desconocido_e_invalido_no_tocan_nada():
    resueltas = {"p-34f1daf4d1": resueltas_sinteticas()["p-34f1daf4d1"]}
    correcciones, opciones, hold, detalles, resumen = planificar(
        [propuesta("p-34f1daf4d1", 9), propuesta("p-ff71333080", 1)],
        resueltas, {}, {}, [], {})
    assert correcciones == {} and opciones == {} and hold == []
    assert resumen["no_encontrado"] == 8  # las otras 4 claves y las 4 retiradas no están resueltas
    assert resumen["propuesta_invalida"] == 1


def test_datos_reales_sobre_copias():
    propuestas = load(PROPUESTAS)
    resueltas = preguntas_publicadas()
    if resueltas["p-ff71333080"][0]["c"] == 1:
        import pytest
        pytest.skip("Las claves ya están aplicadas en los datos publicados.")
    correcciones0 = {e["id"]: copy.deepcopy(e)
                     for e in load(CORRECCIONES)["entries"]}
    opciones0 = copy.deepcopy(load(APORTES / "opciones-incorrectas.json"))
    hold0 = load(HOLD)
    correcciones, opciones, hold, detalles, resumen = planificar(
        propuestas, resueltas, correcciones0, opciones0,
        list(hold0.get("ids", [])), dict(hold0.get("detalles", {})))
    assert resumen["oficial_con_nota"] == 4, resumen
    assert resumen["clave_cambiada"] == 1, resumen
    assert resumen["retirada"] == 4, resumen
    assert not resumen["avisos"], resumen
    # Las cuatro oficiales conservan su clave publicada y llevan la nota.
    esperadas = {"p-34f1daf4d1": (2, 0), "p-a9b826eb20": (3, 0),
                 "p-79c861640e": (1, 2), "p-bbd202a5d1": (1, 0)}
    for qid, (oficial, propuesta_clave) in esperadas.items():
        assert resueltas[qid][0]["proof"] == "oficial", qid
        assert resueltas[qid][0]["c"] == oficial, qid
        entrada = correcciones[qid]
        assert entrada["c"] == oficial, qid
        assert MARCA_IMPUGNABLE in entrada["x"], qid
        assert f"marca {oficial}" in entrada["x"] and f"correcta es {propuesta_clave}" in entrada["x"], qid
    # La no oficial cambia a la clave propuesta, con x/w coherentes.
    assert resueltas["p-ff71333080"][0]["proof"] == "propuesta"
    assert correcciones["p-ff71333080"]["c"] == 1
    elem = dict(resueltas["p-ff71333080"][0])
    elem["c"] = 1
    assert aplicar_opciones(elem, opciones)
    prop_ff = next(f for f in propuestas if f["id"] == "p-ff71333080")
    assert elem["w"] == prop_ff["w"]
    # Las cuatro retiradas quedan apartadas en cotejo-hold.
    for qid in RETIRADAS:
        assert qid in hold and detalles[qid].startswith("Revisión cruzada S3"), qid
    # Idempotente sobre las copias ya planificadas.
    dos_veces = planificar(propuestas, resueltas, correcciones, opciones, hold, detalles)
    assert dos_veces[:4] == (correcciones, opciones, hold, detalles)
