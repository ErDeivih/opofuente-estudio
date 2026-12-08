from explicaciones_revision import aplicar_revision, huella_explicacion, huella_texto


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
