from examenes_en_temario import MAXIMO_ENUNCIADO, convocatoria, recortar


def test_reconoce_las_siete_ultimas_convocatorias():
    esperadas = {
        "tai-li-2025-ext": ("2025-ext", "TAI 2025 · extraordinaria"),
        "acid-tai-li-2025-ext": ("2025-ext", "TAI 2025 · extraordinaria"),
        "tai-age-2025-modelo-a": ("2025", "TAI 2025 · mod. A"),
        "tai-li-2024": ("2024", "TAI 2024 · libre"),
        "tai-pi-2023": ("2023", "TAI 2023 · promoción"),
        "tai-li-2021-modelo-b": ("2021", "TAI 2021 · libre · mod. B"),
        "tai-pi-2024-p2-s1": ("2024", "TAI 2024 · promoción · supuesto 1"),
        "acid-tai-li-2019": ("2019", "TAI 2019 · libre"),
        "tai-li-2018": ("2018", "TAI 2018 · libre"),
    }
    for identificador, esperado in esperadas.items():
        assert convocatoria(identificador) == esperado, identificador


def test_ignora_otros_examenes():
    for identificador in ("cyl-soporte-2022-02-22", "tai-li-2022", "tai-li-2020", "sup4-supuesto-04", "", None):
        assert convocatoria(identificador) is None, identificador


def test_recortar_no_parte_palabras_y_limpia_marcas():
    assert recortar("  texto   con\nsaltos  y `comillas` ", 100) == "texto con saltos y comillas"
    largo = "palabra " * 80
    corto = recortar(largo, MAXIMO_ENUNCIADO)
    assert len(corto) <= MAXIMO_ENUNCIADO + 1
    assert corto.endswith("…")
    assert "palabr…" not in corto and not corto.rstrip("…").endswith(" ")


def test_recortar_deja_intacto_lo_que_cabe():
    assert recortar("Cabe de sobra.", 50) == "Cabe de sobra."
    assert recortar(None, 10) == ""
