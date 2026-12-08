"""Importa bancos de preguntas externos a biblioteca/preguntas/ en un formato común para el lector y el temario.

  python -B biblioteca/herramientas/importar_preguntas.py

Fuentes actuales:
  * AcidClawX41/OpoTAI-Entrenador-Oposicion-TAI (GPL-3.0): exámenes oficiales TAI 2015-2025 con clave,
    explicación, notas por opción y referencias normativas.

Formato de salida (lista): {id, e, o[], c, x, notas[], refs[], t, f, examen, anulada, obsoleta, enApp}
  t = tema del programa 2026 (b1-t01…), f = procedencia legible, enApp = id de la misma pregunta en el banco
  publicado de la app si ya estaba (para no duplicar y para que el Encargo 2 pueda enriquecerla).
No escribe fuera de biblioteca/.
"""
from __future__ import annotations

import json
import re
import unicodedata
from hashlib import sha256
from pathlib import Path

from archivo_fuentes import resolver_original

BIB = Path(__file__).resolve().parents[1]
ROOT = BIB.parent
ACID = BIB / "fuentes" / "github" / "AcidClawX41__OpoTAI-Entrenador-Oposicion-TAI" / "data"
APPDATA = ROOT / "app" / "estudio-datos"
SALIDA = BIB / "preguntas"
ROMANO = {"I": 1, "II": 2, "III": 3, "IV": 4}
ACCESO = {"li": "libre", "pi": "promoción interna", "libre": "libre", "promocion_interna": "promoción interna"}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def tema(topic: str | None) -> str | None:
    m = re.match(r"^(I{1,3}|IV)\.(\d+)$", topic or "")
    return f"b{ROMANO[m.group(1)]}-t{int(m.group(2)):02d}" if m else None


def indice_app() -> dict:
    idx = {}
    try:
        ind = json.loads((APPDATA / "indice.json").read_text(encoding="utf-8"))
        for b in ind["blocks"]:
            for q in json.loads((APPDATA / b["file"]).read_text(encoding="utf-8")):
                k = norm(q.get("e", ""))[:160]
                if k:
                    idx.setdefault(k, q["id"])
    except Exception as e:
        print("Aviso: sin banco de la app:", e)
    return idx


def acidclaw(app: dict) -> list[dict]:
    notas = {}
    for f in (ACID / "anotaciones").glob("*.json"):
        for a in json.loads(f.read_text(encoding="utf-8")):
            notas[a["id"]] = a
    out = []
    for f in sorted((ACID / "banks" / "oficiales").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        acceso = ACCESO.get(d.get("access", ""), d.get("access", ""))
        titulo = d.get("title") or f.stem
        for s in d.get("sections", []):
            contexto = s.get("statement") or ""
            for q in s.get("questions", []) + (s.get("reserve") or []):
                if not q.get("options") or not q.get("answer"):
                    continue
                a = notas.get(q["id"], {})
                c = "ABCD".find(str(q["answer"]).upper()[:1])
                if c < 0:
                    continue
                e = q["text"]
                out.append({
                    "id": "acid-" + q["id"],
                    "e": e,
                    "o": q["options"],
                    "c": c,
                    "x": a.get("explanation") or q.get("explanation") or "",
                    "notas": a.get("option_notes") or q.get("option_notes") or [],
                    "refs": a.get("references") or q.get("references") or [],
                    "t": tema(a.get("topic") or q.get("topic")),
                    "f": f"{titulo} · pregunta {q.get('number', '')}".strip(),
                    "examen": d.get("id") or f.stem,
                    "parte": s.get("part") or s.get("kind"),
                    "contexto": contexto if s.get("kind") not in (None, "test") and contexto else "",
                    "acceso": acceso,
                    "anulada": bool(q.get("annulled")),
                    "obsoleta": bool(a.get("outdated")),
                    "nota_obsoleta": a.get("outdated_note"),
                    "revisar": bool(a.get("needs_review")),
                    "clave": "oficial",
                    "licencia": "GPL-3.0 · github.com/AcidClawX41/OpoTAI-Entrenador-Oposicion-TAI",
                    "enApp": app.get(norm(e)[:160]),
                })
    return out


def md_html(md: str, base_url: str) -> str:
    import subprocess
    r = subprocess.run(["pandoc", "-f", "markdown", "-t", "html", "--wrap=none"], input=md, capture_output=True,
                       text=True, encoding="utf-8")
    html = r.stdout
    return re.sub(r'src="(?!https?:|/)([^"]+)"', lambda m: f'src="{base_url}/{m.group(1)}"', html)


def huella_pregunta(pregunta: dict) -> str:
    contenido = json.dumps([pregunta["e"], pregunta["o"]], ensure_ascii=False)
    return sha256(contenido.encode("utf-8")).hexdigest()


def acreditar_plantilla_tai_2017(casos: list[dict]) -> None:
    cotejo = ROOT / "datos" / "fondo" / "cotejo" / "tai-oep-2017-ej2.json"
    if not cotejo.is_file():
        return
    verificados = {caso["case"]: caso["items"] for caso in json.loads(cotejo.read_text(encoding="utf-8"))["cases"]}
    for caso in casos:
        plantilla = verificados.get(caso["id"])
        if plantilla is None:
            continue
        preguntas = caso["preguntas"]
        if len(plantilla) != len(preguntas) or not all(
            item["id"] == pregunta["id"]
            and item["printed"] == pregunta["n"]
            and item["reserve"] == pregunta["reserva"]
            and item["official"] == "ABCD"[pregunta["c"]]
            and item.get("question_sha256") == huella_pregunta(pregunta)
            for item, pregunta in zip(plantilla, preguntas)
        ):
            raise ValueError(f"El caso {caso['id']} cambió desde el cotejo de la plantilla del INAP.")
        caso["examen"] = re.sub(r"\s*\(respuestas propuestas por OpoTAI\)$", "", caso["examen"])
        fuente_plantilla = " · plantilla definitiva del INAP, OEP 2017"
        if not caso["fuente"].endswith(fuente_plantilla):
            caso["fuente"] += fuente_plantilla
        caso["clave"] = "definitiva"
        for pregunta in preguntas:
            pregunta["x"] = re.sub(
                r"\s*\*Respuesta propuesta por OpoTAI: el INAP no publicó plantilla de este ejercicio\.\*\s*$",
                "", pregunta["x"],
            )


def supuestos_acidclaw() -> list[dict]:
    """Los supuestos prácticos (segunda parte) de los exámenes oficiales, con enunciado en HTML."""
    notas = {}
    for f in (ACID / "anotaciones").glob("*.json"):
        for a in json.loads(f.read_text(encoding="utf-8")):
            notas[a["id"]] = a
    base = "/" + (ACID / "banks").relative_to(ROOT).as_posix()
    out = []
    for f in sorted((ACID / "banks" / "oficiales").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for s in d.get("sections", []):
            if s.get("kind") != "case" or not s.get("statement"):
                continue
            preguntas = []
            for reserva, lista in ((False, s.get("questions", [])), (True, s.get("reserve") or [])):
                for q in lista:
                    c = "ABCD".find(str(q.get("answer") or "").upper()[:1])
                    if c < 0 or not q.get("options"):
                        continue
                    a = notas.get(q["id"], {})
                    preguntas.append({"id": "acid-" + q["id"], "n": q.get("number"), "e": q["text"], "o": q["options"],
                                      "c": c, "x": a.get("explanation") or q.get("explanation") or "",
                                      "notas": a.get("option_notes") or [], "refs": a.get("references") or [],
                                      "t": tema(a.get("topic") or q.get("topic")), "reserva": reserva,
                                      "anulada": bool(q.get("annulled")), "obsoleta": bool(a.get("outdated")),
                                      "nota_obsoleta": a.get("outdated_note")})
            bloque = s.get("block") or ""
            out.append({"id": f"{d.get('id', f.stem)}-{s['id']}", "examen": d.get("title") or f.stem,
                        "anio": d.get("year"), "acceso": ACCESO.get(d.get("access"), d.get("access")) + (" (extraordinaria)" if "-ext" in (d.get("id") or f.stem) else ""),
                        "bloque": bloque, "titulo": s.get("title") or f"Supuesto bloque {bloque}",
                        "enunciado_html": md_html(s["statement"], base), "minutos": 60 if len(preguntas) <= 25 else 90,
                        "preguntas": preguntas, "fuente": "Examen oficial TAI · anotado en github.com/AcidClawX41/OpoTAI-Entrenador-Oposicion-TAI (GPL-3.0)"})
    acreditar_plantilla_tai_2017(out)
    out.sort(key=lambda x: (-(x["anio"] or 0), x["acceso"] or "", x["bloque"]))
    return out


_clasificador = None


def clasificar(textos: list[str], bloques: list[int | None]) -> list[str | None]:
    """Tema TAI 2026 más parecido (TF-IDF contra epígrafe + texto del tema), dentro del bloque si se conoce."""
    global _clasificador
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel
    if _clasificador is None:
        pr = json.loads((BIB / "programas" / "tai-2026.json").read_text(encoding="utf-8"))
        ids, docs = [], []
        for t in pr["temas"]:
            f = BIB / "tex" / "tai-2026" / t["id"] / "tema.tex"
            extra = re.sub(r"\\[a-zA-Z]+|[{}\[\]]", " ", f.read_text(encoding="utf-8", errors="replace")[:150000]) if f.exists() else ""
            ids.append(t["id"])
            docs.append((t["epigrafe"] + " ") * 10 + extra)
        v = TfidfVectorizer(strip_accents="unicode", sublinear_tf=True, ngram_range=(1, 2), max_df=0.6, max_features=80000)
        _clasificador = (v, v.fit_transform(docs), ids)
    v, X, ids = _clasificador
    S = linear_kernel(v.transform(textos), X)
    out = []
    for fila, b in zip(S, bloques):
        cand = [i for i, k in enumerate(ids) if b is None or k.startswith(f"b{b}-")]
        mejor = max(cand, key=lambda i: fila[i])
        out.append(ids[mejor] if fila[mejor] > 0.02 else None)
    return out


def norm_e(t: str) -> str:
    t = norm(re.sub(r"^\s*[\(\[][^)\]]{0,40}[)\]]\s*", "", t or ""))
    return t[:120]


def repaso_portable(app_full: dict, ya: set) -> list[dict]:
    """Banco de la web «TAI repaso» (Descargas/TAI-repaso-portable): enunciado, opciones y clave, sin explicación."""
    p = resolver_original(Path.home() / "Downloads" / "TAI-repaso-portable" / "index.html")
    if not p.exists():
        return []
    s = p.read_text(encoding="utf-8")
    m = re.search(r'<script id="questions-data" type="application/json">(.*?)</script>', s, re.S)
    if not m:
        return []
    out = []
    for i, q in enumerate(json.loads(m.group(1))):
        k = norm_e(q["text"])
        if not k or k in ya:
            continue
        ya.add(k)
        a = app_full.get(k)
        origen = re.match(r"^\s*[\(\[]([^)\]]{1,40})[)\]]", q["text"])
        out.append({"id": f"repaso-{i:05d}", "e": q["text"], "o": q["options"], "c": int(q["correct"]),
                    "x": (a or {}).get("x") or "", "notas": [], "refs": [], "t": None,
                    "bloque": {"I": 1, "II": 2, "III": 3, "IV": 4}.get(q.get("block")),
                    "f": "Repaso TAI" + (f" · {origen.group(1)}" if origen else ""), "clave": "fuente",
                    "enApp": (a or {}).get("id")})
    temas = clasificar([q["e"] + " " + " ".join(q["o"]) for q in out], [q["bloque"] for q in out]) if out else []
    for q, t in zip(out, temas):
        q["t"] = t
    return out


def filas_anki(p: Path):
    """Exportación de Anki «Todos los mazos» (Descargas/12-11): tarjetas de test con la clave en `var X`."""
    import csv
    import html as H
    csv.field_size_limit(10 ** 9)
    limpiar = lambda s: re.sub(r"\s+", " ", H.unescape(re.sub(r"<br\s*/?>", "\n", re.sub(r"<[^>]+>", " ", s)))).strip()
    with open(p, encoding="utf-8") as f:
        for i, r in enumerate(csv.reader(f, delimiter="\t")):
            if not r or r[0].startswith("#") or len(r) < 2:
                continue
            back = re.sub(r"<style.*?</style>|<svg.*?</svg>", "", r[1], flags=re.S)
            m = re.search(r'<div class="back">.*?font-weight:bold;\'>(.*?)</div>', back, re.S)
            opciones = [limpiar(o) for o in re.findall(r'<div\s+class="option">(.*?)</div>', back, re.S)]
            clave = re.search(r'var X = "([A-Za-z0-9])"', back)
            if not m or len(opciones) < 2 or not clave:
                continue
            e = limpiar(m.group(1))
            c = "ABCDEFGH".find(clave.group(1).upper()) if clave.group(1).isalpha() else int(clave.group(1)) - 1
            if not e or not (0 <= c < len(opciones)):
                continue
            ex = re.search(r'<div id="extra" class="content">(.*?)</div>\s*</div>', back, re.S)
            yield {"id": f"anki-{i:05d}", "e": e, "o": opciones, "c": c, "x": limpiar(ex.group(1)) if ex else "",
                   "notas": [], "refs": [], "t": None, "bloque": None, "f": "Mazos de Anki (Telegram)",
                   "clave": "fuente", "enApp": None}


def anki_todos_mazos(ya: set) -> list[dict]:
    """Importa tarjetas y descarta las coincidencias del banco existente."""
    p = resolver_original(Path.home() / "Downloads" / "12-11" / "Todos los mazos.txt")
    if not p.is_file():
        return []
    out = []
    for fila in filas_anki(p):
        k = norm_e(fila["e"])
        if k not in ya:
            ya.add(k)
            out.append(fila)
    temas = clasificar([q["e"] + " " + " ".join(q["o"]) for q in out], [None] * len(out)) if out else []
    for q, t in zip(out, temas):
        q["t"] = t
    return out


def filas_sql(sql: str, tabla: str) -> list[list]:
    """Lee las tuplas de un INSERT INTO `tabla` ... VALUES (...),(...); de un volcado MySQL."""
    i = sql.find(f"INSERT INTO `{tabla}`")
    if i < 0:
        return []
    i = sql.find("VALUES", i) + 6
    filas, fila, campo, en_cad, esc, profundidad, j = [], [], "", False, False, 0, i
    while j < len(sql):
        ch = sql[j]
        if en_cad:
            if esc:
                campo += {"n": "\n", "r": "", "t": "\t", "0": ""}.get(ch, ch)
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == "'":
                if j + 1 < len(sql) and sql[j + 1] == "'":
                    campo += "'"
                    j += 1
                else:
                    en_cad = False
            else:
                campo += ch
        else:
            if ch == "'":
                en_cad = True
            elif ch == "(":
                profundidad += 1
                fila, campo = [], ""
            elif ch in ",)" and profundidad:
                v = campo.strip()
                fila.append(None if v == "NULL" else v)
                campo = ""
                if ch == ")":
                    profundidad -= 1
                    filas.append(fila)
            elif ch == ";" and not profundidad:
                break
            elif profundidad:
                campo += ch
        j += 1
    return filas


def preparadortai(ya: set) -> list[dict]:
    """Volcado SQL de «Preparador TAI v2» (@carlillos79), en el bruto de Drive: pregunta, correcta, incorrectas y justificación."""
    base = ROOT / "datos" / "bruto"
    sqls = list(base.rglob("preparadortaiv2.sql"))
    if not sqls:
        return []
    sql = sqls[0].read_text(encoding="utf-8", errors="replace")
    malas = {}
    for f in filas_sql(sql, "incorrectas"):
        if len(f) >= 4 and f[1]:
            malas.setdefault(int(f[1]), []).append((f[2] or "", f[3] or ""))
    out = []
    for f in filas_sql(sql, "ptype"):
        if len(f) < 8:
            continue
        pid, e, buena, just, img, cat, bloque, tema_n = f[:8]
        e = re.sub(r"^\s*\d{1,3}\s*[.)-]\s*", "", e or "").strip()
        m = re.match(r"^\s*([a-dA-D])\s*\)\s*(.*)$", buena or "", re.S)
        letra = "abcd".find(m.group(1).lower()) if m else None
        correcta = (m.group(2) if m else buena or "").strip()
        inc = malas.get(int(pid), [])
        if not e or not correcta or len(inc) < 2:
            continue
        k = norm_e(e)
        if k in ya:
            continue
        ya.add(k)
        opciones = [re.sub(r"^\s*[a-dA-D]\s*\)\s*", "", x).strip() for x, _ in inc][:3]
        pos = letra if letra is not None and 0 <= letra <= len(opciones) else int(pid) % (len(opciones) + 1)
        notas_malas = [j for _, j in inc][:3]
        opciones.insert(pos, correcta)
        notas = notas_malas[:pos] + [None] + notas_malas[pos:]
        b = int(bloque) if bloque and bloque.isdigit() and 1 <= int(bloque) <= 4 else None
        t = f"b{b}-t{int(tema_n):02d}" if b and tema_n and tema_n.isdigit() and int(tema_n) > 0 else None
        out.append({"id": f"ptai-{pid}", "e": e, "o": opciones, "c": pos, "x": (just or "").strip(),
                    "notas": [n or None for n in notas], "refs": [], "t": t, "bloque": b,
                    "f": "Preparador TAI v2" + (f" · {cat}" if cat else ""), "clave": "fuente", "enApp": None})
    validos = {t["id"] for t in json.loads((BIB / "programas" / "tai-2026.json").read_text(encoding="utf-8"))["temas"]}
    for q in out:
        if q["t"] not in validos:
            q["t"] = None
    sin = [q for q in out if not q["t"]]
    for q, t in zip(sin, clasificar([q["e"] + " " + " ".join(q["o"]) for q in sin], [q["bloque"] for q in sin]) if sin else []):
        q["t"] = t
    return out


def main():
    app = indice_app()
    SALIDA.mkdir(parents=True, exist_ok=True)
    sup = supuestos_acidclaw()
    (SALIDA / "supuestos-oficiales.json").write_text(json.dumps(sup, ensure_ascii=False), encoding="utf-8")
    print(f"{len(sup)} supuestos oficiales, {sum(len(s['preguntas']) for s in sup)} preguntas")
    qs = acidclaw(app)
    (SALIDA / "oficiales-tai-acidclaw.json").write_text(json.dumps(qs, ensure_ascii=False), encoding="utf-8")
    # claves ya conocidas: banco de la app y oficiales (para no duplicar)
    app_full, ya = {}, {norm_e(q["e"]) for q in qs}
    try:
        ind = json.loads((APPDATA / "indice.json").read_text(encoding="utf-8"))
        for b in ind["blocks"]:
            for q in json.loads((APPDATA / b["file"]).read_text(encoding="utf-8")):
                app_full.setdefault(norm_e(q.get("e", "")), q)
    except Exception:
        pass
    ya |= set(app_full)
    conjuntos = {"oficiales-tai-acidclaw.json": qs}
    rep = repaso_portable({}, ya)
    conjuntos["repaso-tai.json"] = rep
    (SALIDA / "repaso-tai.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    ptai = preparadortai(ya)
    conjuntos["preparadortai.json"] = ptai
    (SALIDA / "preparadortai.json").write_text(json.dumps(ptai, ensure_ascii=False), encoding="utf-8")
    ank = anki_todos_mazos(ya)
    conjuntos["anki-mazos.json"] = ank
    (SALIDA / "anki-mazos.json").write_text(json.dumps(ank, ensure_ascii=False), encoding="utf-8")
    cotejadas = SALIDA / "anki-cotejadas.json"
    if cotejadas.is_file():
        conjuntos[cotejadas.name] = json.loads(cotejadas.read_text(encoding="utf-8"))
    # explicaciones redactadas en la biblioteca (explicaciones/*.json: {id: {x, notas, refs}})
    expl = {}
    for f in sorted((BIB / "explicaciones").glob("*.json")):
        expl.update(json.loads(f.read_text(encoding="utf-8")))
    for nombre, lista in conjuntos.items():
        cambiado = False
        for q in lista:
            e = expl.get(q["id"])
            if e:
                q.update({k: v for k, v in e.items() if v})
                q["clave"] = e.get("clave", q.get("clave"))
                cambiado = True
        if cambiado:
            (SALIDA / nombre).write_text(json.dumps(lista, ensure_ascii=False), encoding="utf-8")
    por_tema = {}
    fuentes = []
    for nombre, lista in conjuntos.items():
        for q in lista:
            por_tema[q["t"] or "sin tema"] = por_tema.get(q["t"] or "sin tema", 0) + 1
        fuentes.append({"fichero": nombre, "preguntas": len(lista),
                        "con_explicacion": sum(1 for q in lista if q["x"]),
                        "con_notas_por_opcion": sum(1 for q in lista if any(q["notas"])),
                        "ya_en_app": sum(1 for q in lista if q.get("enApp")),
                        "nuevas_para_app": sum(1 for q in lista if not q.get("enApp")),
                        "obsoletas": sum(1 for q in lista if q.get("obsoleta"))})
    resumen = {"fuentes": fuentes, "por_tema": dict(sorted(por_tema.items()))}
    (SALIDA / "indice.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
