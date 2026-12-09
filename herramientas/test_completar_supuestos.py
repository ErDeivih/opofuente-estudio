from completar_supuestos import OBJETIVO, barajar, parecida, propias, reservas, tokens, valida


def pregunta(**cambios):
    base = {
        "e": "¿Qué comando de PowerShell lista los servicios que están detenidos en un servidor Windows?",
        "o": ["Get-Service | Where-Object Status -eq Stopped", "Get-Process -Name Stopped",
              "Stop-Service -All", "Get-EventLog -Newest 5"],
        "c": 0,
        "x": "Get-Service devuelve los servicios y Where-Object filtra por la propiedad Status; "
             "las demás opciones listan procesos, detienen servicios o leen registros.",
    }
    return base | cambios


def test_el_objetivo_es_el_del_examen():
    assert OBJETIVO == 20


def test_una_pregunta_bien_formada_se_acepta():
    assert valida(pregunta(), [])


def test_se_rechazan_las_preguntas_mal_formadas():
    for cambio in (
        {"o": ["A uno", "B dos", "C tres"]},
        {"c": 4},
        {"c": -1},
        {"o": ["Igual", "Igual", "Otra distinta", "Otra más"]},
        {"e": "¿Corta?"},
        {"x": "Explicación demasiado corta."},
        {"o": ["", "B dos", "C tres", "D cuatro"]},
    ):
        assert not valida(pregunta(**cambio), []), cambio


def test_se_rechaza_una_pregunta_casi_igual_a_otra_ya_presente():
    existente = tokens(pregunta()["e"])
    assert not valida(pregunta(), [existente])
    distinta = pregunta(e="¿Qué puerto TCP utiliza por defecto el protocolo SSH para sesiones remotas seguras?")
    assert valida(distinta, [existente])


def test_barajar_conserva_la_opcion_correcta_y_es_reproducible():
    original = pregunta()
    for semilla in range(20):
        opciones, clave = barajar(original, semilla)
        assert sorted(opciones) == sorted(original["o"])
        assert opciones[clave] == original["o"][original["c"]]
        assert barajar(original, semilla) == (opciones, clave)


def test_parecida_usa_el_umbral_pedido():
    a, b = {"uno", "dos", "tres", "cuatro"}, {"uno", "dos", "tres", "cinco"}
    assert parecida(a, b, 0.5)
    assert not parecida(a, b, 0.8)
    assert not parecida(set(), set())


def test_solo_las_ampliaciones_y_las_reservas_oficiales_son_propias():
    assert propias({"ampliacion": True})
    assert propias({"reservaOficial": True})
    assert not propias({"id": "oficial"})


def test_sin_faltantes_no_se_piden_reservas():
    assert reservas("cualquiera", [], 0, {}) == []
    assert reservas("caso-que-no-existe-en-el-registro", [], 3, {}) == []
