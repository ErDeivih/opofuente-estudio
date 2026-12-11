"""Tests de la ingesta Drive fase 1 (herramientas/importar_drive_fase1.py)."""
import json

import importar_drive_fase1 as fase


def test_etiqueta_y_familia():
    assert fase.etiqueta("¿Qué asociación asigna a cada elemento su rasgo?") == "asociacion_rasgo"
    assert fase.etiqueta("Hay 40 hosts en 10 ms. ¿Cuántas direcciones hay?") == "calculo_cifras"
    assert fase.etiqueta("¿Qué plazo fija el artículo 30 para responder?") == "sustantiva_otra"
    assert fase.familia("Hay 40 hosts").__contains__("#")
    assert fase.familia("Hay 40 hosts. Justifica tu respuesta.") == fase.familia("Hay 99 hosts.")


def test_tema_drive():
    assert fase.tema_drive("I.1") == "b1-t01"
    assert fase.tema_drive("II.6") == "b2-t06"
    assert fase.tema_drive("III.8") == "b3-t08"
    assert fase.tema_drive("IV.10") == "b4-t10"


def test_corregir_border_box():
    e, o, cambios = fase.corregir(
        "Una cuadrícula tiene 384 px de ancho de borde con padding horizontal de 26 px "
        "y dos columnas con gap de 3 px. ¿Cuánto mide cada columna?",
        ["1 px", "2 px", "3 px", "164,50 px"])
    assert "box-sizing: border-box" in e
    assert "css_border_box:enunciado" in cambios
    assert o[3] == "164,50 px"


def test_corregir_reserva_reformas_y_owasp():
    e, o, cambios = fase.corregir(
        "¿Qué dice la línea de reformas?",
        ["atribuye senador propio a Formentera según el art. 69.3.",
         "OWASP Top 10 en A02.", "6 TB PREGUNTAS DE RESERVA", "Otra."])
    assert "Ibiza y Formentera" in o[0]
    assert "primera convocatoria posterior" in o[0]
    assert o[1] == "OWASP Top 10:2025 en A02."
    assert o[2] == "6 TB"
    assert any(c.startswith("reformas_art69_3") for c in cambios)
    assert any(c.startswith("owasp_2025") for c in cambios)
    assert any(c.startswith("reserva_sufijo") for c in cambios)


def test_corregir_no_toca_owasp_2025_ni_reforma_correcta():
    e, o, cambios = fase.corregir(
        "¿Qué lista aplica?", ["OWASP Top 10:2025.", "El nuevo art. 69.3 separa Ibiza y Formentera.", "A.", "B."])
    assert o[0] == "OWASP Top 10:2025."
    assert not cambios


def test_opciones_validas():
    assert fase.opciones_validas(["A", "B", "C", "D"])
    assert not fase.opciones_validas(["A", "B", "C"])
    assert not fase.opciones_validas(["A", "a", "C", "D"])
    assert not fase.opciones_validas(["A", " ", "C", "D"])


def _fila4(fid, e, c=0):
    return {"id": fid, "tema": {"codigo": "I.8", "nombre": "Adm. electrónica"},
            "e": e, "o": ["A", "B", "C", "D"], "c": c}


def test_seleccion_tier_a_tope_y_exclusiones(monkeypatch):
    filas = [_fila4(f"drv4-i8-t01-{n:02d}", f"¿Qué plazo hay con {n} días hábiles?")
             for n in range(1, 8)]
    filas.append(_fila4("drv4-i6-t18-48", "¿Qué asociación asigna a cada elemento su rasgo? X"))
    desarrollo = [{"id": "drvd-i8-0001", "tema": {"codigo": "I.8"},
                   "e": "¿Qué plazo hay con 3 días hábiles? Justifica tu respuesta.",
                   "respuesta": "El plazo."}]
    monkeypatch.setattr(fase, "cargar",
                        lambda nombre: filas if "4opciones" in nombre else desarrollo)
    candidatos, descartes = fase.seleccion_tier_a(set())
    assert len(candidatos) == fase.TOPE_FAMILIA == 5
    assert all(q["t"] == "b1-t08" for q in candidatos)
    assert not descartes


def test_construir_registros_cuestionario_y_supuesto():
    veredicto = {"estado": "ok", "correcta_deepseek": 1, "clave_fuente": 1, "nota": ""}
    tier = fase.candidato("drv4-i8-t01-01", "tier_a", "¿Qué plazo rige?", ["A", "B", "C", "D"], 1, "b1-t08")
    sup = fase.candidato("drvs-01-s3-01", "s3", "¿Qué cardinalidad hay?", ["A", "B", "C", "D"], 1,
                         "b3-t01", contexto="UNIDAD(id PK). SOLICITUD(id PK).",
                         extra={"simulacro": 1, "n": 1, "reserva_origen": False,
                                "titulo_supuesto": "Tramitación", "registro": "drive-sim01-s3"})
    veredictos = {q["fuente_id"]: veredicto for q in (tier, sup)}
    supuestos = {"drive-sim01-s3": {"contexto": "UNIDAD(id PK). SOLICITUD(id PK).",
                                    "titulo": "Tramitación", "route": "II + III",
                                    "guide": {"objective": "o", "steps": ["s"], "task": "t"},
                                    "seccion": "s3", "simulacro": 1}}
    registros = fase.construir_registros([tier, sup], veredictos, supuestos)
    cuestionario = registros["cuestionarios/drive-b1-t08.json"]
    assert cuestionario["status"] == "cotejado" and cuestionario["key_status"] == "fuente"
    pregunta = cuestionario["questions"][0]
    assert pregunta["id"] == "drive-b1-t08-001" and pregunta["x"] == "" and pregunta["c"] == 1
    assert pregunta["evidence"]["verificacion_deepseek"]["correcta_deepseek"] == 1
    examen = registros["examenes/drive-sim01-s3.json"]
    assert examen["app"]["study_cases"][0]["context"] == "caso"
    assert examen["contexts"]["caso"].startswith("UNIDAD")
    assert examen["questions"][0]["context"] == "caso"


def test_retirar_supuestos_cortos():
    veredicto = {"correcta_deepseek": 0}
    filas = []
    for n in range(1, 20):
        filas.append(fase.candidato(f"drvs-01-s3-{n:02d}", "s3", f"¿Pregunta {n}?",
                                    ["A", "B", "C", "D"], 0, "b3-t01", contexto="ctx",
                                    extra={"registro": "drive-sim01-s3", "n": n}))
    veredictos = {q["fuente_id"]: veredicto for q in filas}
    aceptadas, dudas = fase.retirar_supuestos_cortos(filas, [], veredictos)
    assert aceptadas == []
    assert len(dudas) == 19 and "por_debajo_de_20" in dudas[0]["nota"]


def test_sin_explicacion_entra_en_cola_candidates(tmp_path, monkeypatch):
    import revisar_explicaciones_modelos as cola

    fila = {"id": "drive-b1-t08-001", "e": "¿Qué plazo rige para responder?",
            "o": ["A", "B", "C", "D"], "c": 1, "proof": "fuente",
            "keyState": "cotejada_fuente", "t": "b1-t08", "theory": "b1-t08"}
    (tmp_path / "b1.json").write_text(json.dumps([fila]), encoding="utf-8")
    (tmp_path / "casos.json").write_text("[]", encoding="utf-8")
    (tmp_path / "indice.json").write_text(json.dumps({
        "pdfTopics": [], "blocks": [{"id": "b1", "file": "b1.json"}],
        "caseFile": "casos.json", "repositoryCollection": {"topics": {}},
    }), encoding="utf-8")
    monkeypatch.setattr(cola, "OUT", tmp_path)
    pools, _ = cola.candidates()
    assert [q["id"] for _, q in pools[0]] == ["drive-b1-t08-001"]
