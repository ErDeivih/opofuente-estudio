"""Coteja unos apuntes nuevos (Markdown por bloque) con el temario vigente y lista lo que falta.

Para cada sección asignada a un tema extrae términos clave (negritas, siglas, normas y títulos) y
comprueba cuáles no aparecen en el PDF actual de ese tema. Es una medida de cobertura de vocabulario,
no una prueba de que el contenido esté bien explicado: el contraste fino lo hacen los modelos y la lectura.

Uso:
  python -B -X utf8 biblioteca/herramientas/cotejar_apuntes_nuevos.py <carpeta con b1.md..b4.md> <salida.json>
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf

BIB = Path(__file__).resolve().parents[1]
PDF = BIB / "pdf" / "tai-2026"

# Cabecera de sección (texto normalizado, en minúsculas) -> tema. Se aplica al primer encabezado que la contenga.
SECCIONES = {
    "b1": [("titulo preliminar", "b1-t01"), ("titulo i.", "b1-t01"), ("titulo ii.", "b1-t01"),
           ("titulo iii", "b1-t02"), ("titulo ix", "b1-t02"), ("defensor del pueblo", "b1-t02"),
           ("titulo iv", "b1-t03"), ("titulo v", "b1-t03"),
           ("tema 4", "b1-t04"), ("tema 5", "b1-t05"), ("lgtbi", "b1-t05"), ("tema 6", "b1-t06"),
           ("tema 7", "b1-t07"), ("tema 8", "b1-t08"), ("tema 9", "b1-t09")],
    "b2": [(f"tema{n}", f"b2-t0{n}") for n in range(1, 7)] + [(f"tema {n}", f"b2-t0{n}") for n in range(1, 7)],
    "b3": [("tema1", "b3-t01"), ("tema2", "b3-t02"), ("tema 3", "b3-t03"), ("tema 4", "b3-t04"),
           ("tema 8", "b3-t08"), ("tema 9", "b3-t09"), ("metrica v3", "b3-t09"), ("tema 5", "b3-t05"), ("tema 6", "b3-t06"), ("tema 7", "b3-t07")],
    "b4": [(f"tema {n}", f"b4-t{n:02d}") for n in range(1, 11)],
}
ACRONIMO = re.compile(r"\b[A-ZÁÉÍÓÚÑ][A-Za-z0-9ÁÉÍÓÚÑ/\-]{2,}\b")
NORMA = re.compile(r"\b(?:Ley|RD|Real Decreto|Reglamento|Directiva|Orden|LO|Ley Orgánica)\s+(?:\(UE\)\s*)?[\d/]+(?:/[\d]+)?(?:/[A-Z]+)?", re.I)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "").lower()
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def coincide(clave: str, titulo_normalizado: str) -> bool:
    """La clave debe aparecer como palabras completas («tema 1» no casa con «tema 10»)."""
    return re.search(r"(?:^| )" + re.escape(norm(clave)) + r"(?: |$)", titulo_normalizado) is not None


def asignar(bloque: str, titulo: str, actual: str | None) -> str | None:
    n = norm(titulo)
    for clave, tid in SECCIONES[bloque]:
        if coincide(clave, n):
            return tid
    return actual


def terminos(trozo: str) -> Counter:
    t = Counter()
    for m in re.finditer(r"\*\*([^*\n]{3,70})\*\*", trozo):
        t[m.group(1).strip(" :.")] += 1
    for m in re.finditer(r"^#{1,4}\s+(.{3,90})$", trozo, flags=re.M):
        t[re.sub(r"[*_<>/u]+", "", m.group(1)).strip(" :.")] += 1
    for m in NORMA.finditer(trozo):
        t[m.group(0).strip()] += 1
    for m in ACRONIMO.finditer(re.sub(r"[#*]", "", trozo)):
        w = m.group(0)
        if w.isupper() and len(w) >= 3 and not w.isdigit():
            t[w] += 1
    return t


def texto_tema(tid: str) -> str:
    p = PDF / f"{tid}.pdf"
    if not p.exists():
        return ""
    with pymupdf.open(p) as doc:
        return norm(" ".join(page.get_text() for page in doc))


def main():
    carpeta, salida = Path(sys.argv[1]), Path(sys.argv[2])
    trozos = defaultdict(list)
    for bloque in ("b1", "b2", "b3", "b4"):
        actual = None
        buf = []
        for linea in (carpeta / f"{bloque}.md").read_text(encoding="utf-8").splitlines():
            if re.match(r"^#{1,2}\s", linea):
                nuevo = asignar(bloque, linea, actual)
                if nuevo != actual and buf and actual:
                    trozos[actual].append("\n".join(buf))
                    buf = []
                actual = nuevo
            buf.append(linea)
        if buf and actual:
            trozos[actual].append("\n".join(buf))
    informe = {}
    for tid in sorted(trozos):
        cuerpo = "\n".join(trozos[tid])
        ya = texto_tema(tid)
        frec = terminos(cuerpo)
        faltan, cubiertos = [], 0
        for term, n in frec.most_common():
            nt = norm(term)
            if len(nt) < 3:
                continue
            if f" {nt} " in f" {ya} ":
                cubiertos += 1
            else:
                faltan.append({"termino": term, "veces": n})
        total = cubiertos + len(faltan)
        informe[tid] = {"palabras_nuevas": len(cuerpo.split()), "terminos": total, "cubiertos": cubiertos,
                        "cobertura": round(cubiertos / total, 3) if total else None, "faltan": faltan[:80]}
    salida.write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    for tid, r in informe.items():
        print(f"{tid}: {r['cubiertos']}/{r['terminos']} términos ({r['cobertura']}), faltan {len(r['faltan'])}, {r['palabras_nuevas']} palabras nuevas")


if __name__ == "__main__":
    main()
