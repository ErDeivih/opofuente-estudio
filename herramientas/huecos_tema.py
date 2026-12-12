"""Detecta preguntas del banco vinculadas a un tema cuyo contenido clave no aparece en su tema.tex.

Uso: python huecos_tema.py [tema ...]   (sin argumentos: los 66)
Salida: informes/revision-cruzada2/entradas/<tema>-huecos.json
No modifica nada más. Es una ayuda para localizar lagunas de cobertura: las palabras clave
de la pregunta y de la respuesta correcta que el tema no contiene.
"""
import glob
import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "informes" / "revision-cruzada2" / "entradas"
STOP = set("""segun entre sobre cuando donde cual cuales cuanto como estos estas esta este ese esa esos esas
siguientes siguiente respecto correcta correcto incorrecta incorrecto afirmacion afirmaciones indique senale
marque verdadera falsa falso cierta cierto opcion respuesta tiene tienen puede pueden deben debe sera seran
haber hacer hace hacen puede podra podran ambos todas todos ninguna ninguno estan esta forma tipo tipos parte
partes mismo misma mismos mismas otros otras otro otra siguen acuerdo mediante hasta desde para porque
aunque pero ademas tambien cada cual dentro fuera desde sido siendo existe existen puede""".split())


def norm(s):
    s = unicodedata.normalize("NFKD", str(s).lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def toks(s):
    return set(t for t in re.findall(r"[a-z0-9][a-z0-9/\.\-]*", norm(s)) if (len(t) >= 5 or re.search(r"\d", t)) and t not in STOP)


def temas():
    return sorted(Path(p).parent.name for p in glob.glob(str(RAIZ / "biblioteca/tex/*/*/tema.tex")))


def tex_de(t):
    return Path(glob.glob(str(RAIZ / f"biblioteca/tex/*/{t}/tema.tex"))[0])


def filas(t):
    f = glob.glob(str(RAIZ / f"app/estudio-datos/descarga-tema-{t}-*.json"))
    return json.load(open(f[0], encoding="utf8"))["rows"] if f else []


def analizar(t):
    texto = norm(tex_de(t).read_text(encoding="utf8", errors="replace"))
    palabras = set(re.findall(r"[a-z0-9][a-z0-9/\.\-]*", texto))
    res = []
    for r in filas(t):
        o = r.get("o") or []
        c = r.get("c")
        if not isinstance(c, int) or c >= len(o):
            continue
        sal = toks(r.get("e", "")) | toks(o[c])
        if len(sal) < 3:
            continue
        faltan = sorted(w for w in sal if w not in palabras and not any(w[:6] in p for p in palabras if len(p) >= 6))
        if not faltan:
            continue
        res.append({
            "id": r["id"], "fuente": r.get("f"), "anio": r.get("year"), "prueba": r.get("proof"),
            "clave_estado": r.get("keyState"), "cobertura": round(1 - len(faltan) / len(sal), 2),
            "faltan": faltan[:12], "enunciado": r.get("e"), "opciones": o, "correcta": c,
            "explicacion": (r.get("x") or "")[:500], "referencia": r.get("reference"),
        })
    res.sort(key=lambda x: (x["cobertura"], x["prueba"] != "oficial"))
    return len(filas(t)), res


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    lista = sys.argv[1:] or temas()
    for t in lista:
        n, res = analizar(t)
        top = res[:70]
        json.dump({"tema": t, "preguntas_vinculadas": n, "con_posible_hueco": len(res), "candidatas": top},
                  open(SALIDA / f"{t}-huecos.json", "w", encoding="utf8"), ensure_ascii=False, indent=1)
        print(t, n, len(res), len(top))


if __name__ == "__main__":
    main()
