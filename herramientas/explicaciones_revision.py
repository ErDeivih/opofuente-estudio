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
    if not entry or entry["huella"] != huella_explicacion(question, case_context):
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
