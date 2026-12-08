
# -*- coding: utf-8 -*-
"""Suite del fondo de temario TAI: contrato de fichas, trazabilidad y artefactos.

Se ejecuta con: python -m pytest herramientas/test_fondo_temario.py -q
"""
import json, os, glob, re, sys, unicodedata
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "datos", "fondo", "aportes", "temario")
LOTES = ("bloque1y2", "bloque3", "bloque4", "sup4", "cuestionarios")
REQUIRED = ("topic", "status", "title", "text", "summary", "outline", "sources", "pending")
WORDS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{4,}")
ACRON = re.compile(r"[A-Z]{2,5}")
STOP_EP = {"frente", "desde", "paso", "para", "como", "sobre", "entre", "segun", "tras",
           "ante", "bajo", "contra", "cuatro", "tres", "siete", "dos", "los", "las", "del",
           "con", "por", "que", "sus", "una", "unos", "unas"}

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

TOPIC_IDS = [t["id"] for t in load(os.path.join(BASE, "datos", "temario.json"))]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asignacion
BASE_EV = asignacion.cargar_base()
BASE_ROWS = {t["id"]: t for t in BASE_EV["temas"]}
FICHA_PATHS = sorted(glob.glob(os.path.join(OUT, "b?-t??.json")))

def ficha(tid):
    return load(os.path.join(OUT, tid + ".json"))

def raiz(w, n=4):
    return norm(w)[:n]

def test_hay_una_ficha_por_tema():
    assert len(TOPIC_IDS) == 32
    assert len(FICHA_PATHS) == len(TOPIC_IDS)
    assert sorted(os.path.basename(p)[:-5] for p in FICHA_PATHS) == sorted(TOPIC_IDS)

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_contrato_de_la_ficha(tid):
    f = ficha(tid)
    for k in REQUIRED:
        assert k in f, "falta %s" % k
    assert f["topic"] == tid
    assert f["status"] in ("cotejado", "candidato")
    assert isinstance(f["outline"], list) and len(f["outline"]) >= 3
    assert isinstance(f["sources"], list) and f["sources"]
    assert isinstance(f["pending"], list)
    assert len(f["text"]) >= 800
    assert isinstance(f["summary"], str) and 80 <= len(f["summary"]) <= 900

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_fuentes_bien_formadas(tid):
    for s in ficha(tid)["sources"]:
        assert s.get("label")
        assert s.get("locator") is not None
        for pg in (s.get("pages") or []):
            assert isinstance(pg, int) and not isinstance(pg, bool)
            assert pg >= 0

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_trazabilidad_de_paginas(tid):
    f = ficha(tid)
    assigned = {lote: {x["page"]: x["conf"] for x in items} for lote, items in BASE_ROWS[tid]["paginas"].items()}
    for s in f["sources"]:
        loc = s.get("locator") or ""
        for lote in LOTES:
            if lote in loc:
                for pg in (s.get("pages") or []):
                    assert pg in assigned.get(lote, {}), "%s cita %s p.%d fuera de la asignacion" % (tid, lote, pg)
                    assert assigned[lote][pg] != "baja", "%s cita %s p.%d de confianza baja" % (tid, lote, pg)

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_cotejado_exige_paginas(tid):
    f = ficha(tid)
    if f["status"] == "cotejado":
        assert any(s.get("pages") for s in f["sources"])
        assert f["text"].count("## ") >= 5

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_esquema_apoyado_en_el_texto(tid):
    """Cada epigrafe debe estar respaldado por el vocabulario o las siglas del texto."""
    f = ficha(tid)
    raices = {raiz(w) for w in WORDS.findall(f["text"])}
    texto = f["text"]
    for ep in f["outline"]:
        palabras = [p for p in WORDS.findall(ep) if norm(p) not in STOP_EP][:3]
        if not palabras:
            siglas = ACRON.findall(ep)
            if siglas:
                assert any(s in texto for s in siglas), "%s: siglas %r ausentes (%r)" % (tid, siglas, ep)
            continue
        faltan = [w for w in palabras if raiz(w) not in raices]
        necesarias = 1 if len(palabras) <= 2 else 2
        assert len(palabras) - len(faltan) >= necesarias, "%s: epigrafe %r sin apoyo (%r)" % (tid, ep, faltan)

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_cotejo_o_bloqueo_declarado(tid):
    """Cada ficha cotejada declara su cotejo; cada candidata declara el bloqueo o el hueco."""
    f = ficha(tid)
    if f["status"] == "cotejado":
        c = f.get("cotejo") or {}
        assert c.get("paginas"), "%s cotejado sin paginas de cotejo" % tid
        assert c.get("comprobaciones"), "%s cotejado sin comprobaciones" % tid
    else:
        assert f.get("fuente_bloqueada") or f.get("pending"), "%s candidato sin bloqueo ni pendientes" % tid
        if f.get("fuente_bloqueada"):
            assert f["fuente_bloqueada"].get("motivo"), "%s bloqueo sin motivo" % tid
            assert f["fuente_bloqueada"].get("alternativas"), "%s bloqueo sin alternativas" % tid

def test_figuras_declaradas_existen_y_se_describen():
    total = 0
    for tid in TOPIC_IDS:
        for fg in ficha(tid).get("figuras", []):
            total += 1
            ruta = os.path.join(OUT, fg["archivo"])
            assert os.path.exists(ruta), "figura ausente: %s" % ruta
            if fg["tipo"] == "tabla-texto":
                with open(ruta, encoding="utf-8-sig") as file:
                    filas = [line for line in file if line.strip().startswith("|")]
                assert len(filas) >= 3, "tabla sin filas de datos: %s" % ruta
            else:
                assert os.path.getsize(ruta) > 1000
            for campo in ("pie", "alt", "pagina", "tipo"):
                assert fg.get(campo), "%s: figura %s sin %s" % (tid, fg.get("id"), campo)
            if fg.get("tipo") == "recreada":
                assert fg.get("fuente") and os.path.exists(os.path.join(OUT, fg["fuente"]))
    assert total >= 3

def test_manifiesto_de_figuras_coincide():
    man = load(os.path.join(OUT, "figuras", "manifest.json"))
    declaradas = {(tid, fg["id"]) for tid in TOPIC_IDS for fg in ficha(tid).get("figuras", [])}
    listadas = {(x["tema"], x["id"]) for x in man["figuras"]}
    assert declaradas == listadas
    assert all(x["existe"] for x in man["figuras"])
    assert man["total"] == len(man["figuras"])

def test_matriz_cubre_todos_los_temas():
    m = load(os.path.join(OUT, "matriz-temas.json"))
    temas = [t["topic"] for b in m["bloques"].values() for t in b["temas"]]
    assert sorted(temas) == sorted(TOPIC_IDS)
    for b in m["bloques"].values():
        for t in b["temas"]:
            assert t["epigrafes"]
            for ep in t["epigrafes"]:
                assert ep["epigrafe"]
                for pg in ep["paginas"]:
                    assert pg["lote"] in LOTES and isinstance(pg["page"], int)

def test_avance_una_fila_por_tema_y_totales_coherentes():
    av = load(os.path.join(BASE, "informes", "fondo-temario-avance.json"))
    assert sorted(t["topic"] for t in av["temas"]) == sorted(TOPIC_IDS)
    for fila in av["temas"]:
        assert fila["estado"] in ("completa", "parcial", "pendiente")
        assert fila["status_ficha"] in ("cotejado", "candidato", "sin ficha")
        assert fila["pruebas"]["texto_chars"] == fila["caracteres_texto"]
    tot = av["totales"]
    assert tot["temas"] == len(TOPIC_IDS)
    assert tot["completa"] + tot["parcial"] + tot["pendiente"] == tot["temas"]
    assert tot["cotejadas"] == sum(1 for t in av["temas"] if t["status_ficha"] == "cotejado")
    assert tot["candidatas"] == sum(1 for t in av["temas"] if t["status_ficha"] == "candidato")

def test_control_visual_del_ocr():
    pares = load(os.path.join(OUT, "control-ocr", "pares.json"))["pares"]
    assert len(pares) >= 4
    con_correccion = 0
    for p in pares:
        assert p["ocr_chars"] > 200
        if p["captura"]:
            assert os.path.exists(os.path.join(BASE, "informes", p["captura"]))
        if p["rectificada"]:
            assert os.path.exists(os.path.join(BASE, "informes", p["rectificada"]))
        if p["texto_corregido"] and p["texto_corregido"] != p["texto_ocr"]:
            con_correccion += 1
    assert con_correccion >= 2

def test_documentos_de_entrega():
    for rel in ("datos/fondo/aportes/temario/README.md",
                "informes/fondo-temario-avance.json",
                "informes/fondo-temario-base.json",
                "informes/fondo-estado-recursos.json",
                "informes/control-visual-ocr.md",
                "informes/fondo-temario-entrega.md",
                "informes/MUESTRA-INTEGRACION.md"):
        assert os.path.exists(os.path.join(BASE, rel)), "falta %s" % rel

def test_tablas_revisadas_encargo2():
    esperado = {"C1_sol_2_libre_Xunta_2009.pdf": (43, 0), "C_sol_1_libre_DZA_2026.pdf": (60, 5),
                "C_sol_1_libre_RMU_2026.pdf": (100, 5)}
    for name, (total, reservas) in esperado.items():
        d = load(os.path.join(BASE, "datos", "fondo", "ocr-encargo1", name + ".json"))
        tabla = d["answer_table"]
        assert len(tabla) == total, name
        assert len(d["answer_table_reservas"]) == reservas, name
        for row in tabla:
            assert row["letter"] in "abcd", (name, row)
            assert isinstance(row["number"], int)
        assert d["needs_visual_review"] is False

def test_ocr_rapidocr_registro_completo():
    ocr = load(os.path.join(BASE, "informes", "fondo-ocr-rapidocr.json"))
    assert "paginas_sin_texto" in ocr
    assert ocr["documentos"] == len(ocr["filas"])
    for f in ocr["filas"]:
        if f["estado"] != "ocr_rapidocr":
            continue
        d = load(os.path.join(BASE, f["archivo"]))
        assert d["method"], f["id"]
        assert d["mean_score"] is not None, f["id"]
        for pg in d["pages"]:
            assert isinstance(pg["page"], int)
            assert "text" in pg and "score" in pg

def test_plantillas_jcyl_transcritas():
    for year, total, reservas in (("2007", 60, 6), ("2009", 50, 10)):
        d = load(os.path.join(BASE, "datos", "estudio-c1-ocr", "TSI_ejer_sol_1_libre_jcyl_%s.plantilla.json" % year))
        assert d["total_preguntas"] == total and d["total_reservas"] == reservas
        for k in range(1, total + 1):
            assert str(k) in d["preguntas"], "falta la pregunta %d de %s" % (k, year)
        letras = set(d["preguntas"].values()) | set(d["reservas"].values())
        assert letras <= set("abcde"), "letra inesperada en %s: %r" % (year, letras)
        txt = os.path.join(BASE, "datos", "estudio-c1-ocr", "TSI_ejer_sol_1_libre_jcyl_%s.pdf.ocr.txt" % year)
        assert os.path.exists(txt)
        contenido = open(txt, encoding="utf-8").read()
        assert "===== pagina 1" in contenido and len(contenido) > 5000

def test_ocr_lineas_jcyl_y_preguntas():
    for year, minimo in (("2007", 55), ("2009", 50)):
        base = os.path.join(BASE, "datos", "estudio-c1-ocr", "TSI_ejer_sol_1_libre_jcyl_%s.pdf.ocr" % year)
        lineas = load(base + ".lineas.json")
        assert len(lineas["pages"]) >= 13
        assert sum(len(p["lines"]) for p in lineas["pages"]) > 400
        for p in lineas["pages"]:
            for l in p["lines"]:
                assert len(l["box"]) == 4 and l["text"]
        q = load(base + ".preguntas.json")
        assert q["total"] >= minimo
        assert q["con_enunciado"] >= minimo - 10
        assert q["con_opciones"] >= 35
        nums = [x["number"] for x in q["preguntas"]]
        assert nums == sorted(nums) and len(nums) == len(set(nums))

def test_ocr_rapidocr_complementario():
    d = load(os.path.join(BASE, "informes", "fondo-ocr-rapidocr.json"))
    assert d["documentos"] >= 5
    assert d["con_texto"] >= 5
    assert d["score_medio"] and d["score_medio"] > 0.8
    for f in d["filas"]:
        assert f["id"]
        if f["estado"] == "ocr_rapidocr":
            assert f["archivo"] and os.path.exists(os.path.join(BASE, f["archivo"]))
            assert f["paginas"] >= 1 and f["chars"] >= 20
            assert f["calidad"] in ("alta", "media", "baja")
    e = load(os.path.join(BASE, "informes", "fondo-estado-por-archivo.json"))
    assert "ocr_rapidocr" in e

def test_estado_de_recursos():
    e = load(os.path.join(BASE, "informes", "fondo-estado-recursos.json"))
    assert e["cola"]["total"] > 5000
    assert sum(e["cola"]["por_estado"].values()) == e["cola"]["total"]
    assert e["extracciones"]["ficheros"] > 100
    assert e["extracciones"]["paginas_con_texto"] <= e["extracciones"]["paginas"]

def test_candidatos_ambiguos_con_sha256():
    d = load(os.path.join(BASE, "informes", "fondo-candidatos-ambiguos.json"))
    assert d["grupos_mismo_nombre_y_tamano"] >= 1
    for g in d["detalle"]:
        assert len(g["candidatos"]) >= 2
        assert g["veredicto"]
        for c in g["candidatos"]:
            assert c["sha256"] or c["motivo"], "candidato sin hash ni motivo"

def test_estado_explicito_por_archivo():
    d = load(os.path.join(BASE, "informes", "fondo-estado-por-archivo.json"))
    assert d["extracciones_con_estado_no_extraido"] >= 50
    for f in d["filas"]:
        assert f["id"] and f["motivo"] and f["estado"]
    assert d["formatos_sin_proceso"] >= 0

def test_materiales_por_epigrafe():
    m = load(os.path.join(OUT, "matriz-temas.json"))
    total = 0
    for b in m["bloques"].values():
        for t in b["temas"]:
            assert "materiales" in t
            for ep in t["epigrafes"]:
                assert "materiales" in ep
                total += len(ep["materiales"])
    assert total >= 20, "muy pocos materiales asignados a epigrafes: %d" % total

def test_paginas_dudosas_estructuradas():
    for tid in TOPIC_IDS:
        dudosas = ficha(tid).get("paginas_dudosas")
        assert isinstance(dudosas, list)
        for x in dudosas:
            assert x["lote"] in LOTES and isinstance(x["page"], int) and x["confianza"] in ("media", "baja")

def test_transcripcion_de_examen_y_tabla_en_texto():
    exam = os.path.join(OUT, "figuras", "examen-b3-t01-p112.md")
    crop = os.path.join(OUT, "figuras", "examen-b3-t01-p112-crop.jpg")
    tabla = os.path.join(OUT, "figuras", "tablas", "b4-t07-osi-capas.md")
    for p in (exam, crop, tabla):
        assert os.path.exists(p), "falta %s" % p
    texto = open(exam, encoding="utf-8").read()
    assert "Test de Tema 1" in texto and "Peter Chen" in texto and "cardinalidad" in texto
    osi = open(tabla, encoding="utf-8").read()
    assert "Aplicación" in osi and "Segmento" in osi and "Trama" in osi and osi.count("| ---") >= 5

@pytest.mark.parametrize("tid", TOPIC_IDS)
def test_texto_sin_danos_de_ocr(tid):
    """El texto publicado no arrastra artefactos del OCR ni líneas de columnas mezcladas."""
    f = ficha(tid)
    texto = f["text"]
    assert "| |" not in texto, "%s: celdas vacías de tabla del OCR" % tid
    assert "####" not in texto, "%s: encabezado de nivel 4 heredado" % tid
    for linea in texto.split(chr(10)):
        if not linea.strip() or linea.strip().startswith("|"):
            continue
        # una linea larga es normal en prosa; es sospechosa si casi no tiene espacios
        if len(linea) > 300:
            assert linea.count(" ") >= 25, "%s: linea de %d caracteres con aspecto de columnas unidas" % (tid, len(linea))
    largas = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{30,}", texto)
    assert not largas, "%s: palabras pegadas del OCR: %r" % (tid, largas[:3])
    palabras_pegadas = re.findall(r"[a-záéíóúñ]{18,}", texto)
    assert not palabras_pegadas, "%s: posibles columnas unidas: %r" % (tid, palabras_pegadas[:3])
