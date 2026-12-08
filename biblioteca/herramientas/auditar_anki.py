"""Coteja enunciados, opciones y clave de Todos los mazos con las preguntas que ya se sirven."""
from __future__ import annotations

import argparse
import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from archivo_fuentes import BIB, guardar_json, huella, resolver_original
from importar_preguntas import APPDATA, filas_anki, norm_e

INFORME = BIB.parent / "informes" / "cotejo-anki-todos-los-mazos.json"


def cargar(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))


def normalizar(texto):
    return " ".join(unicodedata.normalize("NFC", texto).split())


def alternativas(q):
    ops = [normalizar(o) for o in q["o"]]
    return tuple(sorted(ops)), ops[q["c"]]


def cotejar_coleccion(origen, exportadas):
    import zstandard

    p = resolver_original(origen)
    def limpiar(campo):
        return normalizar(html.unescape(re.sub(r"<[^>]+>", " ", campo)))

    esperadas = Counter((normalizar(q["e"]), *alternativas(q)) for q in exportadas)
    leidas = Counter()
    total = 0
    with TemporaryDirectory() as tmp, ZipFile(p) as z:
        db = Path(tmp) / "collection.sqlite"
        with z.open("collection.anki21b") as origen_db, db.open("wb") as destino_db:
            zstandard.ZstdDecompressor().copy_stream(origen_db, destino_db)
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
            for mid, conta in con.execute("SELECT mid, count(*) FROM notes GROUP BY mid"):
                total += conta
                nombres = [n for n, in con.execute("SELECT name FROM fields WHERE ntid=? ORDER BY ord", (mid,))]
                tipos = (["Question"] + [f"option_{i} ({c})" for i, c in enumerate("ABCDEFGH", 1)] +
                         ["Ans", "Explanation"])
                if nombres != tipos:
                    continue
                for flds, in con.execute("SELECT flds FROM notes WHERE mid=?", (mid,)):
                    campos = list(map(limpiar, flds.split(chr(31))))
                    clave = campos[9].upper()
                    indice = "ABCDEFGH".index(clave) if len(clave) == 1 and clave in "ABCDEFGH" else -1
                    opciones = campos[1:9]
                    if campos[0] and indice >= 0 and opciones[indice]:
                        leidas[campos[0], tuple(sorted(o for o in opciones if o)), opciones[indice]] += 1
    return {"origen": str(origen), "sha256": huella(p), "notas_totales": total,
            "notas_parseadas": leidas.total(), "equivalentes_al_txt": (leidas & esperadas).total(),
            "solo_en_coleccion": (leidas - esperadas).total(), "solo_en_txt": (esperadas - leidas).total()}


def cotejar(coleccion=None):
    origen = Path.home() / "Downloads" / "12-11" / "Todos los mazos.txt"
    p = resolver_original(origen)
    bancos = [
        BIB / "preguntas" / nombre
        for nombre in ("anki-mazos.json", "anki-cotejadas.json", "repaso-tai.json", "preparadortai.json", "oficiales-tai-acidclaw.json")
    ]
    bancos += [APPDATA / b["file"] for b in cargar(APPDATA / "indice.json")["blocks"]]
    mapa = defaultdict(list)
    for banco in bancos:
        if not banco.is_file():
            continue
        for q in cargar(banco):
            if q.get("e") and q.get("o") and type(q.get("c")) is int and 0 <= q["c"] < len(q["o"]):
                mapa[norm_e(q["e"])].append((normalizar(q["e"]), *alternativas(q), q["id"]))
    pendientes, cuenta = [], Counter()
    exportadas = list(filas_anki(p))
    for q in exportadas:
        enunciado = normalizar(q["e"])
        opciones, correcta = alternativas(q)
        similares = mapa[norm_e(q["e"])]
        exactos = [t for t in similares if t[0] == enunciado]
        mismas_opciones = [t for t in exactos if t[1] == opciones]
        if any(t[2] == correcta for t in mismas_opciones):
            cuenta["coincidencia completa"] += 1
            continue
        if mismas_opciones:
            estado, candidatos = "clave distinta", mismas_opciones
        elif exactos:
            estado, candidatos = "opciones distintas", exactos
        elif similares:
            estado, candidatos = "variante de enunciado", similares
        else:
            estado, candidatos = "sin coincidencia", []
        cuenta[estado] += 1
        pendientes.append({"id": q["id"], "estado": estado, "candidatos": sorted({t[3] for t in candidatos}),
                           **{k: q[k] for k in ("e", "o", "c", "x")}})
    ficha = {"origen": str(origen), "sha256": huella(p), "filas_parseadas": sum(cuenta.values()),
             "por_estado": dict(cuenta), "pendientes": pendientes}
    if coleccion:
        ficha["coleccion"] = cotejar_coleccion(coleccion, exportadas)
    guardar_json(INFORME, ficha, indent=2)
    print(json.dumps({"filas": ficha["filas_parseadas"], **cuenta,
                      **({"coleccion": ficha["coleccion"]} if coleccion else {})}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--coleccion", type=Path, help="Ruta del .colpkg moderno, requiere el paquete zstandard")
    cotejar(ap.parse_args().coleccion)
