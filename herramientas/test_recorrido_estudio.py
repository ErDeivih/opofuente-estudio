from collections import Counter
import json

import pymupdf

import publicar_estudio
from recorrido_estudio import (anchor_id, eligible, foreign_groups, normalize_title, pdf_section_headings,
                               read_sections, review_cards, route_data, section_match)


def question(qid, **extra):
    return {"id": qid, "e": "¿Qué representa un sello de tiempo electrónico?",
            "o": ["Una evidencia temporal", "Un cifrado", "Una revocación"], "c": 0,
            "x": "Vincula datos con un momento comprobable.", **extra}


def section(sid, title, *, terms=(), **extra):
    return {"id": sid, "title": title, "terms": terms, "text": [f"Texto de {title}."],
            "essential": [], "page": 3, "lastPage": 3, "offset": .2, **extra}


def test_explicit_anchor_precedes_stem_and_ambiguous_terms_are_rejected():
    cert = section("cert", "Certificados", terms=["sello de tiempo"])
    seal = section("sello", "Sellado", terms=["sello de tiempo"], source={"heading": "4. Sellado"})
    q = question("q", pdfSection="4. Sellado")
    assert section_match(q, [cert, seal]) == "sello"
    assert section_match(question("q"), [cert, seal]) is None


def test_route_keeps_tests_and_case_context_separate_and_links_cards():
    cert = section("cert", "Certificados digitales", terms=["certificado digital"])
    seal = section("sello", "Sello de tiempo", terms=["sello de tiempo"])
    bank = [question("ex", exam="oficial", year=2025, w=[None, "No cifra", "No revoca"]),
            question("r", pdfSection="Certificados digitales"),
            question("ed", exam="editorial", year=2026, w=[None, "No cifra", "No revoca"])]
    case = question("caso", guidedCase="sup")
    cards = [{"id": "fic", "ref": "Resumen: Certificados digitales",
              "pregunta": "¿Qué acredita?", "respuesta": "La relación con una clave."}]
    route = route_data({"id": "b1", "studyTopic": "b1"}, [cert, seal], bank, [case], cards, {},
                       editorial_exams={"editorial"})
    assert cert["questionIds"] == ["r"]
    assert set(seal["questionIds"]) == {"ex", "ed"}
    assert seal["examples"] == [{"id": "ex", "pattern": "Pide distinguir la alternativa que encaja con la formulación exacta."}]
    assert route["questionSections"] == {"ex": "sello", "ed": "sello", "r": "cert", "caso": "sello"}
    assert route["practical"] == [case]
    assert cards[0]["section"] == "cert"


def test_invalid_and_unexplained_questions_cannot_enter_the_route():
    assert eligible(question("valid"))
    for fields in ({"c": True}, {"c": 3}, {"x": ""}, {"keyState": "sin_verificar"}, {"outsideProgram": True}):
        assert not eligible({**question("invalid"), **fields})


def test_optional_cards_are_validated_without_requiring_the_file(tmp_path):
    path = tmp_path / "fichas-repaso.json"
    load = lambda file: json.loads(file.read_text(encoding="utf-8"))
    topics = {"b2-t01": "b2-t01"}
    assert not review_cards(path, load, topics)
    card = {"id": "p", "tema": "B2-T01", "tipo": "trampa", "nivel": 2,
            "pregunta": "Pregunta", "respuesta": "Respuesta", "ref": {"apartado": "Memoria", "pagina": 12}}
    path.write_text(json.dumps({"fichas": [card, card, {}, {**card, "id": "x", "tema": "ausente"}]}), encoding="utf-8")
    assert review_cards(path, load, topics)["b2-t01"] == [
        {"id": "p", "tipo": "trampa", "nivel": 2, "pregunta": "Pregunta", "respuesta": "Respuesta", "ref": "Memoria · 12"}]


def test_pdf_bookmarks_on_the_same_page_split_text_and_collect_editorial_boxes(tmp_path):
    file = tmp_path / "topic.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 110), "Tema de prueba")
        page.draw_rect((55, 134, 530, 163), width=0, fill=(.929, .957, .982), overlay=False)
        page.insert_text((60, 150), "Idea editorial de la primera parte.")
        page.insert_text((60, 430), "Segundo apartado")
        page.insert_text((60, 460), "Texto que corresponde al segundo apartado.")
        pdf.set_toc([[1, "Primera parte", 1, 100], [1, "Segundo apartado", 1, 420]])
        pdf.save(file)
    first, second = read_sections(tmp_path, {"pdf": file.name, "quickPage": 1}, [1])
    assert first["title"] == "Primera parte" and second["title"] == "Segundo apartado"
    assert first["page"] == second["page"] == 1
    assert first["offset"] < second["offset"]
    assert first["essential"] == [{"type": "Idea", "text": "Idea editorial de la primera parte."}]
    assert second["text"] == ["Texto que corresponde al segundo apartado."]


def test_imported_case_figure_is_added_to_the_offline_publication(monkeypatch, tmp_path):
    output = tmp_path / "out"
    (output / "figuras").mkdir(parents=True)
    asset_dir = (tmp_path / "biblioteca" / "fuentes" / "github" /
                 "AcidClawX41__OpoTAI-Entrenador-Oposicion-TAI" / "data" / "banks" / "assets" / "exam")
    asset_dir.mkdir(parents=True)
    (asset_dir / "schema.png").write_bytes(b"synthetic-image")
    (asset_dir / "diagram.svg").write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'/>")
    monkeypatch.setattr(publicar_estudio, "ROOT", tmp_path)
    monkeypatch.setattr(publicar_estudio, "OUT", output)
    context = "![Esquema](assets/exam/schema.png)\n![Diagrama](assets/exam/diagram.svg)"
    targets = [{"id": qid, "context": context} for qid in ("a", "b")]
    svg, png = publicar_estudio.publish_case_figures(targets)
    assert svg.endswith(".svg") and png.endswith(".png")
    assert (output / "figuras" / png).read_bytes() == b"synthetic-image"
    assert all(q["context"] == f"![Esquema](figuras/{png})\n![Diagrama](figuras/{svg})" for q in targets)


def test_title_without_accent_is_normalized_without_changing_anchor():
    assert normalize_title("Titulo V – Del Gobierno") == "Título V – Del Gobierno"
    assert anchor_id("Titulo V – Del Gobierno", Counter()) == anchor_id("Título V – Del Gobierno", Counter())


def test_cyl_e14_software_keeps_published_anchor():
    nuevo = "Resumen: administracion del sistema operativo y software de base"
    viejo = "Resumen: administracion del sistema operativo y sofware de base"
    assert anchor_id(nuevo, Counter()) == anchor_id(viejo, Counter()) == "602d4ab64b76"
    assert (anchor_id(f"{nuevo} · continuación 2", Counter())
            == anchor_id(f"{viejo} · continuación 2", Counter()))


def test_pdf_section_headings_only_primary_unique():
    route = {"sections": [{"id": "a", "title": "1.2 Certificados digitales"},
                          {"id": "b", "title": "Claves"},
                          {"id": "c", "title": "Duplicado"}],
             "primarySections": {"q1": "a", "q2": "b"}}
    topic = {"sections": [{"heading": "Certificados digitales"}, {"heading": "Claves"}, {"heading": "2. Claves"}]}
    assert pdf_section_headings(route, topic) == {"a": "Certificados digitales"}


def test_foreign_groups_flags_only_systematic_mislabels():
    entries = ([("ajeno", "b1-t03", f"a{i}", 1.8, 6.2) for i in range(8)]
               + [("legitimo", "b3-t05", f"l{i}", 6.6, 11.1) for i in range(8)]
               + [("corto", "b4-t01", f"c{i}", 0.0, 9.0) for i in range(7)])
    assert foreign_groups(entries) == {f"a{i}" for i in range(8)}


def test_second_chance_links_affine_questions_and_marks_empty_sections():
    filler = " ".join(f"relleno{i}" for i in range(120))
    escaso = section("escaso", "Apartado escaso",
                     text=[f"ballena telescopio {filler}", f"ballena telescopio {filler}"])
    principal = section("principal", "Principal", text=["Texto principal del tema."])
    vacio = section("vacio", "Sin preguntas", text=["Contenido sin relacion alguna."])
    bank = [question("anchor", pdfSection="Principal"),
            question("afine", e="¿Qué hacen la ballena y el telescopio en el ejemplo?")]
    route = route_data({"id": "b1", "studyTopic": "b1"}, [escaso, principal, vacio], bank, [], [], {})
    assert "afine" in escaso["questionIds"]
    assert route["questionSections"]["afine"] == "escaso"
    assert route["primarySections"] == {"anchor": "principal"}
    assert principal["questionIds"] == ["anchor"] and "sinControl" not in principal
    assert vacio["questionIds"] == [] and vacio["sinControl"] is True


def test_vocab_anchor_stays_out_of_primary_sections():
    filler = " ".join(f"relleno{i}" for i in range(10))
    escaso = section("escaso", "Apartado escaso",
                     text=[f"ballena telescopio {filler}", f"ballena telescopio {filler}"])
    principal = section("principal", "Principal", text=["Texto principal del tema."])
    bank = [question("afine", e="¿Qué hacen la ballena y el telescopio en el ejemplo?"),
            question("titular", e="Apartado escaso: ¿qué hacen la ballena y el telescopio?")]
    route = route_data({"id": "b1", "studyTopic": "b1"}, [escaso, principal], bank, [], [], {})
    assert route["questionSections"]["afine"] == "escaso"
    assert "afine" not in route["primarySections"]
    assert route["primarySections"]["titular"] == "escaso"


def test_topic_examples_prefer_anchored_officials():
    cert = section("cert", "Certificados digitales", terms=["certificado digital"])
    bank = [question("sin-ancla", e="¿Qué significa un faro submarino costero?", exam="oficial",
                     year=2026, w=[None, "No alumbra", "No flota"]),
            question("anclada", pdfSection="Certificados digitales", exam="oficial", year=2020)]
    route = route_data({"id": "b1", "studyTopic": "b1"}, [cert], bank, [], [], {})
    assert route["examples"][0]["id"] == "anclada"


def test_route_data_preserves_html_and_drops_internal_fields():
    cert = section("cert", "Certificados", html="<p>Lectura <strong>estructurada</strong>.</p>")
    route = route_data({"id": "b1", "studyTopic": "b1"}, [cert], [], [], [], {})
    assert cert["html"] == "<p>Lectura <strong>estructurada</strong>.</p>"
    assert route["sections"][0]["html"] == cert["html"]
    for field in ("source", "level", "terms", "lastPage"):
        assert field not in cert


def test_pdf_box_text_is_dehyphenated(tmp_path):
    file = tmp_path / "topic.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 110), "Tema de prueba")
        page.draw_rect((55, 134, 530, 163), width=0, fill=(.929, .957, .982), overlay=False)
        page.insert_text((60, 150), "La ley regula su ejerci- cio esencial.")
        page.insert_text((60, 430), "Segundo apartado")
        page.insert_text((60, 460), "Texto que corresponde al segundo apartado.")
        pdf.set_toc([[1, "Primera parte", 1, 100], [1, "Segundo apartado", 1, 420]])
        pdf.save(file)
    first, _ = read_sections(tmp_path, {"pdf": file.name, "quickPage": 1}, [1])
    assert first["essential"] == [{"type": "Idea", "text": "La ley regula su ejercicio esencial."}]


def test_route_data_dehyphenates_fallback_essential():
    cert = section("cert", "Certificados",
                   text=["La ley regula su ejerci- cio esencial en todo el asunto."])
    route_data({"id": "b1", "studyTopic": "b1"}, [cert], [], [], [], {})
    assert cert["essential"][0]["text"] == "La ley regula su ejercicio esencial en todo el asunto."


def test_empty_mapas_section_is_merged_and_title_gets_accent(tmp_path):
    file = tmp_path / "topic.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 110), "Primera parte")
        page.insert_text((60, 140), "Texto de la primera parte con contenido suficiente.")
        page.insert_text((60, 320), "Mapas mentales")
        page.insert_text((60, 350), "Resumen esencial")
        page.insert_text((60, 520), "Titulo V – De las relaciones")
        page.insert_text((60, 550), "Texto del titulo quinto con contenido suficiente.")
        pdf.set_toc([[1, "Primera parte", 1, 100], [1, "Mapas mentales", 1, 310],
                     [1, "Titulo V – De las relaciones", 1, 510]])
        pdf.save(file)
    sections = read_sections(tmp_path, {"pdf": file.name, "quickPage": 1}, [1])
    assert [s["title"] for s in sections] == ["Primera parte", "Título V – De las relaciones"]

