from explicaciones_revision import aplicar_opciones, aplicar_revision, huella_explicacion, huella_opciones, huella_texto


def test_revision_requires_the_same_question_key_context_and_previous_text():
    question = {"id": "p1", "e": "Enunciado", "o": ["A", "B"], "c": 1, "x": "Explicación anterior"}
    context = "El supuesto contiene un dato necesario."
    edition = {"p1": {"huella": huella_explicacion(question, context),
                      "previo": huella_texto(question["x"]), "x": "Explicación revisada"}}
    for changed, other_context in (
        ({"c": 0}, context),
        ({"o": ["B", "A"]}, context),
        ({"x": "Una edición posterior"}, context),
        ({}, "Contexto nuevo"),
    ):
        candidate = question | changed
        assert not aplicar_revision(candidate, edition, other_context)
        assert candidate["x"] == changed.get("x", question["x"])
    assert aplicar_revision(question, edition, context)
    assert question["x"] == "Explicación revisada"


def test_rows_with_their_own_context_match_the_case_form_used_when_the_review_was_written():
    context = "Tabla de datos del simulacro."
    candidate = {"id": "p2", "e": "Enunciado", "o": ["A", "B", "C", "D"], "c": 2, "x": ""}
    edition = {"p2": {"huella": huella_explicacion(candidate, context), "previo": huella_texto(""), "x": "Explicación nueva"}}
    published = {"id": "p2", "e": "Enunciado", "o": ["A", "B", "C", "D"], "c": 2, "context": context}
    assert aplicar_revision(published, edition)
    assert published["x"] == "Explicación nueva"
    reasons = ["Motivo uno suficiente.", "Motivo dos suficiente.", "", "Motivo cuatro suficiente."]
    store = {"p2": {"huella": huella_opciones(candidate, context), "w": reasons}}
    row = {"id": "p2", "e": "Enunciado", "o": ["A", "B", "C", "D"], "c": 2, "context": context}
    assert not aplicar_opciones(row | {"c": 1}, store)
    assert aplicar_opciones(row, store)
    assert row["w"] == reasons
