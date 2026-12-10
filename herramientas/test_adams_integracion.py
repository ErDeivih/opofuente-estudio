"""Pruebas de la tubería de supuestos ADAMS con datos sintéticos (nada del libro real)."""

import json

import adams_ciego
import integrar_adams_registros as integrar
import pytest
from academia_material import PREFIJOS_ADAMS, ampliar_casos, completar_casos
from validar_transcripcion_adams import normalizar, parecido, validar


OPCIONES = {"a": "manzana", "b": "tractor", "c": "violeta", "d": "nube"}


def transcripcion(caso=1, preguntas=40, **cambios):
    datos = {
        "caso": caso, "lote": "sup3", "titulo": "Supuesto sintético", "contexto_md": "```\nint x = 1;\n```",
        "paginas_enunciado": ["page_00001", "page_00002"], "paginas_soluciones": ["page_00090"],
        "preguntas": [{"n": n, "e": f"¿Qué vale la variable en el paso {n}?", "pagina": "page_00001",
                       "necesita_figura": False, "notas": "",
                       "o": [f"manzana {n}", f"tractor {n}", f"violeta {n}", f"nube {n}"]}
                      for n in range(1, preguntas + 1)],
        "soluciones": {str(n): {"letra": "bcda"[n % 4], "texto": OPCIONES["bcda"[n % 4]] + f" {n}"}
                       for n in range(1, preguntas + 1)},
        "incidencias": [],
    }
    return datos | cambios


def escribir(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


def test_el_validador_acepta_una_transcripcion_completa(tmp_path):
    ruta = tmp_path / "01.json"
    escribir(ruta, transcripcion())
    errores, avisos, resumen = validar(ruta)
    assert errores == [] and avisos == []
    assert resumen["preguntas"] == 40 and resumen["soluciones"] == 40


def test_el_validador_detecta_defectos_estructurales(tmp_path):
    datos = transcripcion()
    datos["preguntas"][2]["o"] = datos["preguntas"][2]["o"][:3]
    datos["preguntas"][5]["o"][1] = ""
    del datos["soluciones"]["9"]
    datos["soluciones"]["10"]["letra"] = "z"
    ruta = tmp_path / "01.json"
    escribir(ruta, datos)
    errores, _, _ = validar(ruta)
    texto = "\n".join(errores)
    assert "P3: 3 opciones" in texto and "P6: opción vacía" in texto
    assert "faltan [9]" in texto and "S10: letra inválida" in texto


def test_el_validador_avisa_si_la_letra_no_casa_con_el_texto_impreso(tmp_path):
    datos = transcripcion()
    datos["soluciones"]["4"] = {"letra": "a", "texto": "violeta 4"}
    ruta = tmp_path / "01.json"
    escribir(ruta, datos)
    _, avisos, _ = validar(ruta)
    assert any(a.startswith("S4:") and "casa mejor con c" in a for a in avisos)


def test_c_y_cpp_no_se_confunden():
    assert normalizar("C.") == normalizar("C++.") == "c"
    assert parecido("C.", "C++.") == 0.0
    assert parecido("C.", "C.") == 1.0
    assert parecido("<h1>", "<h2>") == 0.0


def test_las_opciones_que_solo_se_distinguen_por_mayusculas_se_avisan_pero_no_son_error(tmp_path):
    datos = transcripcion()
    datos["preguntas"][0]["o"] = ["Int uno.", "int uno.", "Ingeger uno.", "Ninguna"]
    ruta = tmp_path / "01.json"
    escribir(ruta, datos)
    errores, avisos, _ = validar(ruta)
    assert errores == [] and any("repetidas" in a for a in avisos)


@pytest.fixture
def lote(tmp_path, monkeypatch):
    monkeypatch.setattr(integrar, "BASE", tmp_path)
    monkeypatch.setattr(adams_ciego, "BASE", tmp_path)
    return tmp_path


def explicaciones(preguntas=40, **excepciones):
    filas = {str(n): {"x": f"**Opción {n}.** Porque sí, y por tanto no es ninguna otra.", "topic": "b3-t02"}
             for n in range(1, preguntas + 1)}
    filas.update(excepciones)
    return {"titulo_caso": "Programación sintética", "preguntas": filas}


def test_un_caso_limpio_sale_con_las_cuarenta_jugables(lote):
    escribir(lote / "sup3" / "01.json", transcripcion())
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones())
    registro, nota = integrar.construir("sup3", 1, False)
    assert nota == "40 jugables, 0 apartadas"
    assert registro["id"] == "sup3-supuesto-01" and registro["key_status"] == "fuente"
    assert registro["app"]["title"].startswith("ADAMS Desarrollo · Supuesto 1 · Programación")
    primera = registro["questions"][0]
    assert primera["c"] == "abcd".index("c") and primera["block"] == "b3" and primera["context"] == "caso"
    assert "Solucionario" in registro["answer_key"]["document"]


def test_se_apartan_figura_desacuerdo_sin_adjudicar_y_retenciones(lote):
    datos = transcripcion()
    datos["preguntas"][1]["necesita_figura"] = True
    escribir(lote / "sup3" / "01.json", datos)
    escribir(lote / "explicaciones" / "sup3" / "01.json",
             explicaciones(**{"3": {"retener": "dos opciones defendibles"}, "4": {}}))
    escribir(lote / "ciego-out" / "sup3" / "desacuerdos.json", {"01": [{"n": 5, "libro": "b", "ciego": "a", "razon": ""}]})
    registro, nota = integrar.construir("sup3", 1, False)
    por_numero = {q["number"]: q for q in registro["questions"]}
    assert "figura" in por_numero[2]["evidence"]["hold_reason"] and "c" not in por_numero[2]
    assert por_numero[3]["evidence"]["hold_reason"] == "dos opciones defendibles"
    assert "Sin explicación" in por_numero[4]["evidence"]["hold_reason"]
    assert "discrepa" in por_numero[5]["evidence"]["hold_reason"]
    assert nota == "36 jugables, 4 apartadas"


def test_una_adjudicacion_aceptada_corrige_el_texto_y_aporta_la_figura(lote):
    datos = transcripcion()
    datos["preguntas"][1]["necesita_figura"] = True
    escribir(lote / "sup3" / "01.json", datos)
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones())
    escribir(lote / "ciego-out" / "sup3" / "desacuerdos.json",
             {"01": [{"n": 2, "libro": "c", "ciego": None, "razon": ""}, {"n": 7, "libro": "a", "ciego": "b", "razon": ""}]})
    escribir(lote / "adjudicacion" / "sup3" / "01.json", {
        "2": {"decision": "aceptar", "x": "**violeta 2.** Según la tabla adjunta.", "figura_md": "| a | b |\n|---|---|\n| 1 | 2 |"},
        "7": {"decision": "aceptar", "x": "**violeta 7.** Se ve en la foto.",
              "corrige": {"e": "¿Qué vale la variable corregida?", "o": ["manzana 7", "tractor 7", "violeta 7", "nube 7"]}},
    })
    registro, nota = integrar.construir("sup3", 1, False)
    por_numero = {q["number"]: q for q in registro["questions"]}
    assert nota == "40 jugables, 0 apartadas"
    assert por_numero[2]["e"].endswith("| 1 | 2 |") and "c" in por_numero[2]
    assert por_numero[7]["e"] == "¿Qué vale la variable corregida?"


def test_quien_adjudica_levanta_la_retencion_del_redactor_y_la_marca_de_figura(lote):
    datos = transcripcion()
    datos["preguntas"][3]["necesita_figura"] = True
    escribir(lote / "sup3" / "01.json", datos)
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones(**{"4": {"retener": "no veo la figura"}}))
    escribir(lote / "adjudicacion" / "sup3" / "01.json",
             {"4": {"decision": "aceptar", "x": "**dos.** La figura no cambia la respuesta."}})
    registro, nota = integrar.construir("sup3", 1, False)
    por_numero = {q["number"]: q for q in registro["questions"]}
    assert nota == "40 jugables, 0 apartadas" and por_numero[4]["x"].startswith("**dos.**")


def test_una_pregunta_adjudicada_sin_tema_hereda_el_mas_frecuente_del_supuesto(lote):
    escribir(lote / "sup3" / "01.json", transcripcion())
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones(**{"6": {"retener": "otro revisor la decide"}}))
    escribir(lote / "ciego-out" / "sup3" / "desacuerdos.json", {"01": [{"n": 6, "libro": "a", "ciego": "b", "razon": ""}]})
    escribir(lote / "adjudicacion" / "sup3" / "01.json",
             {"6": {"decision": "aceptar", "x": "**cuatro.** Se razona con la foto.", "topic": None}})
    registro, nota = integrar.construir("sup3", 1, False)
    por_numero = {q["number"]: q for q in registro["questions"]}
    assert nota == "40 jugables, 0 apartadas"
    assert por_numero[6]["topic"] == "b3-t02"


def test_una_opcion_que_remite_a_otras_por_su_letra_se_aparta(lote):
    datos = transcripcion()
    datos["preguntas"][1]["o"][2] = "Son correctas a) y b)"
    escribir(lote / "sup3" / "01.json", datos)
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones())
    registro, nota = integrar.construir("sup3", 1, False)
    por_numero = {q["number"]: q for q in registro["questions"]}
    assert "letra" in por_numero[2]["evidence"]["hold_reason"] and "c" not in por_numero[2]
    # Un texto normal con paréntesis o la letra suelta no es una remisión.
    assert not integrar.REMITE_A_LETRA.search("Usar la opción a (ver tabla) y el apartado b")
    assert not integrar.REMITE_A_LETRA.search("printf(\"%d\", f(a)) y g(b)")
    assert nota == "39 jugables, 1 apartadas"


def test_la_adjudicacion_retenida_no_se_publica(lote):
    escribir(lote / "sup3" / "01.json", transcripcion())
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones())
    escribir(lote / "ciego-out" / "sup3" / "desacuerdos.json", {"01": [{"n": 9, "libro": "c", "ciego": "a", "razon": ""}]})
    escribir(lote / "adjudicacion" / "sup3" / "01.json",
             {"9": {"decision": "retener", "motivo": "La clave impresa parece errónea: la traza da otro valor."}})
    registro, _ = integrar.construir("sup3", 1, False)
    nueve = registro["questions"][8]
    assert nueve["evidence"]["hold_reason"].startswith("La clave impresa parece errónea") and "c" not in nueve


def test_sin_explicaciones_el_caso_no_se_escribe(lote):
    escribir(lote / "sup3" / "01.json", transcripcion())
    registro, nota = integrar.construir("sup3", 1, False)
    assert registro is None and "falta" in nota


def test_adjudicar_reune_desacuerdos_retenciones_y_figuras(lote):
    datos = transcripcion()
    datos["preguntas"][2]["necesita_figura"] = True
    datos["preguntas"][2]["notas"] = "Figura 2, página 33"
    escribir(lote / "sup3" / "01.json", datos)
    escribir(lote / "explicaciones" / "sup3" / "01.json", explicaciones(**{"6": {"retener": "ambigua"}}))
    escribir(lote / "ciego-out" / "sup3" / "desacuerdos.json", {"01": [{"n": 4, "libro": "a", "ciego": "b", "razon": "tracé"}]})
    adams_ciego.adjudicar("sup3")
    pendientes = json.loads((lote / "adjudicacion-in" / "sup3" / "01.json").read_text(encoding="utf-8"))
    assert [p["n"] for p in pendientes] == [3, 4, 6]
    assert pendientes[0]["necesita_figura"] == "Figura 2, página 33"
    assert pendientes[2]["motivo_explicador"] == "ambigua"


def test_comparar_cuenta_acuerdos_y_respuestas_en_blanco(lote, capsys):
    escribir(lote / "sup3" / "01.json", transcripcion())
    ciego = {str(n): {"letra": "bcda"[n % 4], "razon": ""} for n in range(1, 41)}
    ciego["3"] = {"letra": "?", "razon": "figura"}
    ciego["8"] = {"letra": "a" if "bcda"[8 % 4] != "a" else "b", "razon": "distinto"}
    escribir(lote / "ciego-out" / "sup3" / "01.json", ciego)
    adams_ciego.comparar("sup3")
    desacuerdos = json.loads((lote / "ciego-out" / "sup3" / "desacuerdos.json").read_text(encoding="utf-8"))["01"]
    assert [d["n"] for d in desacuerdos] == [3, 8]
    assert desacuerdos[0]["ciego"] is None and desacuerdos[1]["ciego"] in "ab"
    assert "38/40" in capsys.readouterr().out


def test_los_dos_tomos_tienen_prefijo_de_supuesto():
    assert PREFIJOS_ADAMS == ("sup3-supuesto-", "sup4-supuesto-")


def registro_ampliar(identificador, completo):
    preguntas = [{"id": f"{identificador}-{n:03}", "number": n, "e": f"Pregunta número {n}", "o": ["a", "b", "c", "d"],
                  "c": 0, "x": "Porque sí.", "block": "b3", "context": "caso"} for n in range(1, 41)]
    if not completo:
        preguntas = preguntas[:10]
    return {"id": identificador, "status": "cotejado", "key_status": "fuente", "app": {"exam_id": identificador,
            "title": f"Título {identificador}"}, "questions": preguntas, "contexts": {"caso": "Enunciado " * 30}}


def test_un_supuesto_de_desarrollo_completo_se_publica_como_tal_y_no_admite_ampliaciones(tmp_path):
    fuentes = tmp_path / "datos" / "fondo" / "aportes" / "examenes"
    fuentes.mkdir(parents=True)
    (tmp_path / "biblioteca" / "preguntas").mkdir(parents=True)
    (tmp_path / "biblioteca" / "preguntas" / "supuestos-oficiales.json").write_text("[]", encoding="utf-8")
    registro = registro_ampliar("sup3-supuesto-05", True)
    (fuentes / "sup3-supuesto-05.json").write_text(json.dumps(registro), encoding="utf-8")
    banco = {"b3": [{**q, "exam": "sup3-supuesto-05", "examOrder": q["number"], "context": "Enunciado " * 30}
                    for q in registro["questions"]]}
    casos = []
    cargar = lambda ruta: json.loads(ruta.read_text(encoding="utf-8"))  # noqa: E731
    valido = lambda q: len(q["o"]) == 4  # noqa: E731
    clave = lambda c: isinstance(c, int) and 0 <= c <= 3  # noqa: E731
    ampliar_casos(casos, banco, tmp_path, cargar, valido, clave)
    caso = next(c for c in casos if c["id"] == "sup3-supuesto-05")
    assert caso["category"] == "ADAMS · Desarrollo de sistemas" and caso["route"] == "III" and caso["track"] == "III"
    assert caso["complete"] is True and caso["partial"] is False and len(caso["questions"]) == 40
    (tmp_path / "datos" / "estudio-supuestos-completados.json").write_text(json.dumps({
        "sup3-supuesto-05": [{"id": "sup3-supuesto-05-amp-01", "e": "Pregunta inventada", "o": ["a", "b", "c", "d"],
                              "c": 0, "x": "Ampliación."}]}), encoding="utf-8")
    assert completar_casos(casos, tmp_path, cargar, valido, clave) == 0
    assert len(caso["questions"]) == 40
