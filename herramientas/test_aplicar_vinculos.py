"""Tests de aplicar_vinculos.py sobre copias temporales (nunca datos vivos).

El aplicador vive en informes/revision-cruzada2/datos/, por eso se carga por
ruta. Cada test crea su propia raiz minima (catalogos de programas) y su
propio destino dentro de tmp_path.
"""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "informes" / "revision-cruzada2" / "datos" / "aplicar_vinculos.py"
FINALES = SCRIPT.with_name("vinculos-finales.json")

spec = importlib.util.spec_from_file_location("aplicar_vinculos", SCRIPT)
aplicar_vinculos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aplicar_vinculos)

TEMAS = {"tai-2026.json": ["b1-t01", "b3-t07"],
         "cyl-soporte-2026.json": ["cyl-e03", "cyl-e14"]}


def finales_mini():
    return {"preguntas": [
        {"id": "q-vinculo", "fuera_de_programa": False,
         "tema_principal": "b3-t07", "bloque_aplicar": "b3"},
        {"id": "q-sin-bloque", "fuera_de_programa": False,
         "tema_principal": "cyl-e14"},
        {"id": "q-fuera", "fuera_de_programa": True, "tema_principal": None,
         "motivo_fuera": "Normativa ajena, segun el revisor."},
        {"id": "q-ya", "fuera_de_programa": False,
         "tema_principal": "b1-t01", "bloque_aplicar": "b1"},
        {"id": "q-invalida", "fuera_de_programa": False,
         "tema_principal": "tema-que-no-existe"},
    ]}


def destino_previo():
    return {"q-ya": {"tema": "b1-t01", "apartado": "Apartado previo"}}


def test_aplicar_preguntas_vincula_fuera_y_no_pisa():
    vinculos = destino_previo()
    conteo, avisos = aplicar_vinculos.aplicar_preguntas(
        finales_mini()["preguntas"], vinculos, {"b1-t01", "b3-t07", "cyl-e14"})
    assert conteo["aplicada_vinculo"] == 2
    assert conteo["aplicada_fuera"] == 1
    assert conteo["omitida_ya_existente"] == 1
    assert conteo["error_tema_invalido"] == 1
    assert vinculos["q-vinculo"] == {"tema": "b3-t07", "bloque": "b3"}
    assert vinculos["q-sin-bloque"] == {"tema": "cyl-e14"}
    assert vinculos["q-fuera"] == {"otro_programa": True,
                                   "motivo": "Normativa ajena, segun el revisor."}
    # La entrada preexistente queda intacta, apartado incluido.
    assert vinculos["q-ya"] == {"tema": "b1-t01", "apartado": "Apartado previo"}
    assert "q-invalida" not in vinculos
    assert any("q-invalida" in a for a in avisos)


def test_aplicar_preguntas_es_idempotente():
    vinculos = destino_previo()
    preguntas = [p for p in finales_mini()["preguntas"] if p["id"] != "q-invalida"]
    temas = {"b1-t01", "b3-t07", "cyl-e14"}
    aplicar_vinculos.aplicar_preguntas(preguntas, vinculos, temas)
    tras_primera = copy.deepcopy(vinculos)
    conteo2, _ = aplicar_vinculos.aplicar_preguntas(preguntas, vinculos, temas)
    assert vinculos == tras_primera
    assert conteo2["aplicada_vinculo"] == 0 and conteo2["aplicada_fuera"] == 0
    assert conteo2["omitida_ya_existente"] == len(preguntas)


def test_aplicar_acepta_nombres_del_mecanismo_vivo():
    vinculos = {}
    conteo, _ = aplicar_vinculos.aplicar_preguntas(
        [{"id": "q1", "tema": "b1-t01", "bloque": "b1"},
         {"id": "q2", "otro_programa": True, "motivo": "Fuera, motivo vivo."}],
        vinculos, {"b1-t01"})
    assert conteo["aplicada_vinculo"] == 1 and conteo["aplicada_fuera"] == 1
    assert vinculos["q1"] == {"tema": "b1-t01", "bloque": "b1"}
    assert vinculos["q2"] == {"otro_programa": True, "motivo": "Fuera, motivo vivo."}


def preparar_raiz(tmp_path):
    raiz = tmp_path / "raiz"
    programas = raiz / "biblioteca" / "programas"
    programas.mkdir(parents=True)
    for nombre, ids in TEMAS.items():
        (programas / nombre).write_text(
            json.dumps({"temas": [{"id": i} for i in ids]}), encoding="utf-8")
    finales = tmp_path / "vinculos-finales.json"
    finales.write_text(json.dumps(finales_mini(), ensure_ascii=False),
                       encoding="utf-8")
    destino = tmp_path / "vinculos-pdf-revisados.json"
    destino.write_text(json.dumps(destino_previo()), encoding="utf-8")
    return raiz, finales, destino


def ejecutar_cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["aplicar_vinculos.py", *args])
    return aplicar_vinculos.main()


def test_cli_sobre_copia_y_dry_run_no_escribe(tmp_path, monkeypatch):
    raiz, finales, destino = preparar_raiz(tmp_path)
    antes = destino.read_text(encoding="utf-8")
    assert ejecutar_cli(monkeypatch, "--raiz", str(raiz), "--propuesta",
                        str(finales), "--destino", str(destino), "--dry-run") == 1
    assert destino.read_text(encoding="utf-8") == antes  # dry-run no escribe

    # Sin la invalida, la aplicacion sobre la copia termina limpia.
    datos = json.loads(finales.read_text(encoding="utf-8"))
    datos["preguntas"] = [p for p in datos["preguntas"] if p["id"] != "q-invalida"]
    finales.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    assert ejecutar_cli(monkeypatch, "--raiz", str(raiz), "--propuesta",
                        str(finales), "--destino", str(destino)) == 0
    tras_primera = destino.read_text(encoding="utf-8")
    aplicado = json.loads(tras_primera)
    assert aplicado["q-vinculo"] == {"tema": "b3-t07", "bloque": "b3"}
    assert aplicado["q-fuera"]["otro_programa"] is True
    assert aplicado["q-ya"] == destino_previo()["q-ya"]

    # Segunda ejecucion sobre la copia: idempotente, fichero identico.
    assert ejecutar_cli(monkeypatch, "--raiz", str(raiz), "--propuesta",
                        str(finales), "--destino", str(destino)) == 0
    assert destino.read_text(encoding="utf-8") == tras_primera


def test_finales_reales_sobre_copia_temporal(tmp_path):
    if not FINALES.is_file():
        pytest.skip("vinculos-finales.json aun no generado en esta copia")
    documento = json.loads(FINALES.read_text(encoding="utf-8"))
    preguntas = documento["preguntas"]
    ids = [p["id"] for p in preguntas]
    assert len(ids) == len(set(ids)), "ids duplicados en vinculos-finales.json"
    resumen = documento["resumen"]
    assert len(preguntas) == resumen["vinculadas"] + resumen["fuera_de_programa"]
    assert len(documento.get("dudas", [])) == resumen["dudas"]
    assert not ({*ids} & {d["id"] for d in documento.get("dudas", [])})

    temas_reales = aplicar_vinculos.catalogo_temas(RAIZ)
    assert len(temas_reales) == 66
    # Aplicar los finales reales sobre una copia del destino vivo: solo altas.
    vivo = (RAIZ / "datos" / "fondo" / "aportes" / "temario"
            / "vinculos-pdf-revisados.json")
    copia = tmp_path / "vinculos-pdf-revisados.json"
    previo = json.loads(vivo.read_text(encoding="utf-8")) if vivo.is_file() else {}
    copia.write_text(json.dumps(previo, ensure_ascii=False), encoding="utf-8")
    vinculos = aplicar_vinculos.cargar_destino(copia)
    conteo, avisos = aplicar_vinculos.aplicar_preguntas(preguntas, vinculos, temas_reales)
    assert conteo["error_tema_invalido"] == 0, avisos[:3]
    for qid, ficha in previo.items():
        assert vinculos[qid] == ficha, f"pisada la entrada previa {qid}"
    # Idempotente tambien con el fichero real.
    tras_primera = copy.deepcopy(vinculos)
    conteo2, _ = aplicar_vinculos.aplicar_preguntas(preguntas, vinculos, temas_reales)
    assert vinculos == tras_primera
    assert conteo2["aplicada_vinculo"] == 0 and conteo2["aplicada_fuera"] == 0
