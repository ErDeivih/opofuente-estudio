import copy

from aplicar_explicaciones import (EDITORIAL, OPCIONES, PROPUESTAS, LOTE,
                                   entrada_editorial, motivos_validos, planificar,
                                   preguntas_publicadas, texto_valido)
from explicaciones_revision import aplicar_opciones, aplicar_revision, huella_texto
from publicar_estudio import load

X = ("El **concepto correcto** se define aquí con detalle suficiente para "
     "explicar por qué esta alternativa es la válida y qué la distingue "
     "de las demás sin nombrar ninguna letra ni posición alguna.")
W = ["Motivo de descarte uno con palabras suficientes para explicar el error.",
     "",
     "Motivo de descarte tres con palabras suficientes para explicar el error.",
     "Motivo de descarte cuatro con palabras suficientes para explicar el error."]


def pregunta(qid="s1", x="breve"):
    return {"id": qid, "e": "¿Pregunta?", "o": ["A", "B", "C", "D"], "c": 1, "x": x}


def propuesta(qid="s1", clave_ok=True, x=X, w=W):
    return {"id": qid, "x": x, "w": list(w), "fuente": "", "clave_ok": clave_ok}


def test_planificar_aplica_x_y_w_con_huellas():
    resueltas = {"s1": (pregunta(), "")}
    editorial, opciones, resumen = planificar([propuesta()], resueltas, {}, {})
    assert resumen == {"aplicada": 1, "avisos": []}
    elem = pregunta()
    assert aplicar_revision(elem, editorial)
    assert elem["x"] == X
    elem2 = pregunta()
    assert aplicar_opciones(elem2, opciones)
    assert elem2["w"] == W


def test_planificar_es_idempotente():
    resueltas = {"s1": (pregunta(), "")}
    una_vez = planificar([propuesta()], resueltas, {}, {})
    dos_veces = planificar([propuesta()], resueltas, una_vez[0], una_vez[1])
    assert dos_veces == una_vez


def test_duda_y_desconocido_no_tocan_nada():
    resueltas = {"s1": (pregunta(), "")}
    editorial, opciones, resumen = planificar(
        [propuesta(clave_ok=False), propuesta("fantasma")], resueltas, {}, {})
    assert editorial == {} and opciones == {}
    assert resumen["duda_no_aplicada"] == 1 and resumen["no_encontrado"] == 1
    assert resumen["avisos"] == ["fantasma"]


def test_propuesta_invalida_se_aparta():
    resueltas = {"s1": (pregunta(), "")}
    editorial, opciones, resumen = planificar(
        [propuesta(x="corta"), propuesta("s1", w=["", "", "", ""])],
        resueltas, {}, {})
    assert editorial == {} and opciones == {}
    assert resumen["propuesta_invalida"] == 2


def test_validaciones():
    assert texto_valido(X)
    assert not texto_valido("texto con la opción b incluida en la frase completa para probar")
    assert motivos_validos(W, pregunta())
    assert not motivos_validos(["x", "", "y", "z"], pregunta())
    assert not motivos_validos(W, {**pregunta(), "c": 0})


def test_entrada_editorial_guarda_previo_y_referencia():
    entrada = entrada_editorial(pregunta(x="actual"), "",
                                {"x": X, "fuente": "https://example.invalid/fuente"})
    assert entrada["previo"] == huella_texto("actual")
    assert entrada["referencia"] == "https://example.invalid/fuente"
    assert entrada["lote"] == LOTE


def test_propuestas_reales_sobre_copias():
    propuestas = load(PROPUESTAS)
    assert all(set(f) >= {"id", "x", "w", "fuente", "clave_ok"} for f in propuestas)
    resueltas = preguntas_publicadas()
    editorial0 = copy.deepcopy(load(EDITORIAL))
    opciones0 = copy.deepcopy(load(OPCIONES))
    editorial, opciones, resumen = planificar(propuestas, resueltas, editorial0, opciones0)
    esperadas = sum(1 for f in propuestas if f["clave_ok"] is True)
    assert resumen["aplicada"] == esperadas
    assert resumen["duda_no_aplicada"] == len(propuestas) - esperadas
    assert not resumen.get("no_encontrado") and not resumen.get("propuesta_invalida")
    # Idempotente sobre las copias ya aplicadas.
    assert planificar(propuestas, resueltas, editorial, opciones)[:2] == (editorial, opciones)
    # La publicación real recogería x y w en cada pregunta aplicada.
    por_id = {f["id"]: f for f in propuestas if f["clave_ok"] is True}
    for qid, f in por_id.items():
        pregunta, contexto = resueltas[qid]
        elem = dict(pregunta)
        assert aplicar_revision(elem, editorial, contexto), qid
        assert elem["x"] == f["x"], qid
        elem2 = dict(pregunta)
        assert aplicar_opciones(elem2, opciones, contexto), qid
        assert elem2["w"] == f["w"], qid


def test_sin_explicacion_previo_es_vacio():
    entrada = entrada_editorial({"id": "s2", "e": "¿P?", "o": ["A"], "c": 0}, "",
                                {"x": X, "fuente": ""})
    assert entrada["previo"] == huella_texto(None)
