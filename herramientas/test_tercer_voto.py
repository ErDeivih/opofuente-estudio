import json
from pathlib import Path

from aplicar_tercer_voto import (EXCLUIDO, OPCIONES_PROPIAS, decisiones_aplicables,
                                 opciones_validas, planificar)
from publicar_estudio import ROOT, load


def fila(qid, decision, clave=None, enunciado=None, opciones=None, fuente="", motivo="Tercer voto: motivo."):
    return {"id": qid, "decision": decision, "clave_final": clave,
            "enunciado_propuesto": enunciado, "opciones_propuestas": opciones,
            "fuente": fuente, "motivo": motivo}


def test_acuerdo_total_excluye_el_desacuerdo():
    tercero = [fila("a", "retirar"), fila("b", "mantener", 0), fila(EXCLUIDO, "retirar")]
    contraste = [{"id": "a", "acuerdo": "total"}, {"id": "b", "acuerdo": "total"},
                 {"id": EXCLUIDO, "acuerdo": "desacuerdo"}]
    assert [d["id"] for d in decisiones_aplicables(tercero, contraste)] == ["a", "b"]


def test_cambiar_clave_y_reescribir_crean_entrada_y_regeneran():
    decisiones = [
        fila("c1", "cambiar_clave", 3, opciones=["A", "B", "C", "D limpia"]),
        fila("r1", "reescribir", 2, enunciado="¿Nuevo enunciado?", opciones=["A", "B", "C", "D"]),
        fila("r2", "reescribir", 1, enunciado="¿Solo cambia el enunciado?"),
    ]
    entradas, hold, detalles, regenerar, resumen = planificar(
        {}, [], {}, decisiones, {"c1", "r1", "r2"})
    assert entradas["c1"]["c"] == 3 and entradas["c1"]["o"][-1] == "D limpia"
    assert entradas["r1"]["e"] == "¿Nuevo enunciado?" and entradas["r1"]["c"] == 2
    assert entradas["r2"]["c"] == 1 and "o" not in entradas["r2"]
    assert regenerar == ["c1", "r1", "r2"]
    assert resumen["cambiar_clave"] == 1 and resumen["reescribir"] == 2
    assert hold == [] and detalles == {}


def test_retirar_va_a_hold_y_mantener_sin_decision_no_tocan():
    decisiones = [fila("x", "retirar"), fila("m", "mantener", 0), fila("s", "sin_decision")]
    entradas, hold, detalles, regenerar, resumen = planificar(
        {}, [], {}, decisiones, {"x", "m", "s"}, {"m": 0})
    assert entradas == {} and regenerar == []
    assert hold == ["x"] and "retirar" in detalles["x"]
    assert resumen["mantener"] == 1 and resumen["sin_decision"] == 1 and resumen["retirar"] == 1


def test_reescritura_sin_opciones_validas_se_retira_en_su_lugar():
    decisiones = [fila("bad", "reescribir", 0, opciones=["A", "A", "C", "D"]),
                  fila("bad2", "reescribir", 9)]
    entradas, hold, detalles, regenerar, resumen = planificar(
        {}, [], {}, decisiones, {"bad", "bad2"})
    assert entradas == {} and regenerar == []
    assert hold == ["bad", "bad2"]
    assert resumen["retiradas_en_vez_de_reescribir"] == ["bad", "bad2"]


def test_sin_id_en_el_banco_no_se_toca_nada():
    decisiones = [fila("fantasma", "cambiar_clave", 1), fila("fantasma2", "retirar")]
    entradas, hold, detalles, regenerar, resumen = planificar({}, [], {}, decisiones, set())
    assert entradas == {} and hold == [] and detalles == {} and regenerar == []
    assert resumen["no_encontrado"] == 2 and resumen["avisos"] == ["fantasma", "fantasma2"]


def test_sin_clave_en_banco_la_correccion_lleva_fuente():
    decisiones = [fila("s1", "reescribir", 0, enunciado="¿Nueva?", opciones=["A", "B", "C", "D"])]
    entradas, *_ = planificar({}, [], {}, decisiones, {"s1"}, None, {"s1"})
    assert entradas["s1"]["key_status"] == "fuente"
    entradas2, *_ = planificar(entradas, [], {}, decisiones, {"s1"}, None, {"s1"})
    assert entradas2 == entradas


def test_planificar_es_idempotente():
    decisiones = [fila("c1", "cambiar_clave", 3, opciones=["A", "B", "C", "D"]),
                  fila("x", "retirar")]
    una_vez = planificar({}, [], {}, decisiones, {"c1", "x"})
    dos_veces = planificar(una_vez[0], una_vez[1], una_vez[2], decisiones, {"c1", "x"})
    assert dos_veces == una_vez


def test_opciones_propias_de_los_tres_casos_son_validas():
    for qid, opciones in OPCIONES_PROPIAS.items():
        assert opciones_validas(opciones, {"p-55f97837b0": 3, "p-9d326c0bb1": 2,
                                           "p-8efce9e3be": 0}[qid]), qid


def test_datos_reales_36_acuerdos_con_los_conteos_esperados():
    pruebas = ROOT / "informes" / "revision-dudas"
    decisiones = decisiones_aplicables(load(pruebas / "tercer-voto.json"),
                                       load(pruebas / "contraste-tercer-voto.json"))
    conteos = {}
    for fila_real in decisiones:
        conteos[fila_real["decision"]] = conteos.get(fila_real["decision"], 0) + 1
    assert len(decisiones) == 36 and EXCLUIDO not in {d["id"] for d in decisiones}
    assert conteos == {"mantener": 5, "cambiar_clave": 5, "retirar": 7,
                       "reescribir": 13, "sin_decision": 6}
    for fila_real in decisiones:
        if fila_real["opciones_propuestas"]:
            assert opciones_validas(fila_real["opciones_propuestas"], fila_real["clave_final"]), fila_real["id"]
