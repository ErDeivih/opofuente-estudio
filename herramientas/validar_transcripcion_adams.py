"""Valida las transcripciones de supuestos ADAMS hechas desde las fotos.

Uso:  python herramientas/validar_transcripcion_adams.py informes/adams-transcripcion/sup3/*.json

Comprueba, para cada JSON: 40 preguntas numeradas 1..40, cuatro opciones distintas y no vacías,
una solución por pregunta con letra a-d y que el texto que imprime el solucionario case con la
opción de esa letra. No decide nada por su cuenta: lista lo que hay que mirar contra la foto.
Código de salida distinto de cero si algún fichero tiene un defecto estructural (los avisos de
texto no lo provocan).
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

LETRAS = "abcd"
UMBRAL_TEXTO = 0.72


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"\[…\]|\.\.\.|…", " ", texto)
    limpio = re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()
    # Opciones de puro símbolo («<h1>», «==», «%d»): sin letras ni cifras se compara el texto crudo.
    return limpio or re.sub(r"\s+", "", texto.lower())


def parecido(a: str, b: str) -> float:
    crudo_a, crudo_b = (re.sub(r"\s+", "", x.lower()).rstrip(".") for x in (a or "", b or ""))
    a, b = normalizar(a), normalizar(b)
    if not a or not b:
        return 0.0
    if min(len(a), len(b)) <= 3:
        # «C», «C++» y «C#» se parecen demasiado tras quitar símbolos: aquí se exige igualdad literal.
        return 1.0 if crudo_a == crudo_b else 0.0
    if a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def validar(ruta: Path) -> tuple[list[str], list[str], dict]:
    errores: list[str] = []
    avisos: list[str] = []
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    preguntas = datos.get("preguntas", [])
    soluciones = datos.get("soluciones", {})
    numeros = [p.get("n") for p in preguntas]
    if numeros != list(range(1, 41)):
        errores.append(f"numeración de preguntas no es 1..40: {numeros}")
    for p in preguntas:
        n = p.get("n")
        opciones = p.get("o", [])
        if len(opciones) != 4:
            errores.append(f"P{n}: {len(opciones)} opciones")
        elif any(not str(o).strip() for o in opciones):
            errores.append(f"P{n}: opción vacía")
        elif len({re.sub(r"\s+", " ", str(o).strip().lower()) for o in opciones}) < 4:
            avisos.append(f"P{n}: opciones repetidas o casi iguales")
        if not str(p.get("e", "")).strip():
            errores.append(f"P{n}: enunciado vacío")
        for i, o in enumerate(opciones):
            if "ilegible" in o.lower() or "[…]" in o:
                avisos.append(f"P{n}{LETRAS[i]}: opción con hueco o ilegible")
        if p.get("necesita_figura"):
            avisos.append(f"P{n}: necesita figura ({p.get('notas', '')[:80]})")
    claves = sorted(int(k) for k in soluciones)
    if claves != list(range(1, 41)):
        errores.append(f"soluciones no cubren 1..40: faltan {sorted(set(range(1, 41)) - set(claves))}")
    for k, s in soluciones.items():
        letra = str(s.get("letra", "")).lower()
        if letra not in LETRAS:
            errores.append(f"S{k}: letra inválida {letra!r}")
            continue
        idx = int(k) - 1
        if not 0 <= idx < len(preguntas):
            continue
        opciones = preguntas[idx].get("o", [])
        texto = s.get("texto", "")
        if len(opciones) == 4 and texto:
            sim = parecido(texto, opciones[LETRAS.index(letra)])
            if sim < UMBRAL_TEXTO:
                mejor = max(range(4), key=lambda i: parecido(texto, opciones[i]))
                avisos.append(
                    f"S{k}: la letra {letra} no casa con el texto impreso "
                    f"(parecido {sim:.2f}; casa mejor con {LETRAS[mejor]} {parecido(texto, opciones[mejor]):.2f})"
                )
        elif not texto:
            avisos.append(f"S{k}: el solucionario no trae texto; solo letra {letra}")
    if not str(datos.get("contexto_md", "")).strip():
        errores.append("contexto_md vacío")
    resumen = {
        "preguntas": len(preguntas),
        "soluciones": len(soluciones),
        "incidencias": len(datos.get("incidencias", [])),
    }
    return errores, avisos, resumen


def main(argumentos: list[str]) -> int:
    if not argumentos:
        print(__doc__)
        return 2
    fallos = 0
    for texto in argumentos:
        ruta = Path(texto)
        try:
            errores, avisos, resumen = validar(ruta)
        except (OSError, json.JSONDecodeError) as fallo:
            print(f"{ruta}: ILEGIBLE ({fallo})")
            fallos += 1
            continue
        estado = "FALLA" if errores else "ok"
        print(f"{ruta.name}: {estado} · {resumen['preguntas']} preguntas · {resumen['soluciones']} soluciones · "
              f"{resumen['incidencias']} incidencias · {len(avisos)} avisos")
        for linea in errores:
            print(f"   ERROR  {linea}")
        for linea in avisos:
            print(f"   aviso  {linea}")
        fallos += bool(errores)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
