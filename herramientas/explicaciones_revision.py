"""Aplica revisiones editoriales únicamente al enunciado y clave que se revisaron."""

from hashlib import sha256
import json


def huella_explicacion(question, case_context=""):
    values = [question.get(field) for field in ("e", "o", "c", "code", "context")]
    if case_context:
        values.append(case_context[:3800])
    return sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def huella_texto(text):
    return sha256((text or "").encode()).hexdigest()


def aplicar_revision(question, editorial, case_context=""):
    entry = editorial.get(question["id"])
    if not entry:
        return False
    # Las filas del banco con su propio `context` se revisaron con ese texto como enunciado común.
    validas = {huella_explicacion(question, case_context)}
    if not case_context and question.get("context"):
        validas.add(huella_explicacion({**question, "context": None}, question["context"]))
    if entry["huella"] not in validas:
        return False
    text = entry.get("x")
    if not isinstance(text, str) or not text.strip():
        return False
    if entry.get("previo", huella_texto(None)) != huella_texto(question.get("x")):
        return False
    question["x"] = text
    reference = entry.get("referencia")
    if isinstance(reference, str) and reference.startswith("https://"):
        question["reference"] = reference
    return True


def huella_opciones(question, contexto=""):
    """Identifica el enunciado, las opciones y la clave a los que pertenece una explicación de opciones."""
    base = json.dumps([question["e"], question["o"], question["c"], (contexto or "")[:3800], question.get("code") or ""],
                      ensure_ascii=False)
    return sha256(base.encode()).hexdigest()[:16]


def aplicar_opciones(question, almacen, contexto=""):
    """Añade `w`: un motivo por opción incorrecta, alineado con `o` y vacío en la correcta."""
    entrada = almacen.get(question["id"])
    contexto = contexto or question.get("context") or ""
    if type(question.get("c")) is not int or not entrada or entrada.get("huella") != huella_opciones(question, contexto):
        return False
    texto = entrada.get("w")
    if not (isinstance(texto, list) and len(texto) == len(question["o"]) and texto[question["c"]] == ""
            and all(isinstance(item, str) and item for i, item in enumerate(texto) if i != question["c"])):
        return False
    question["w"] = texto
    return True
