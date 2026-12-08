"""Reúne por programa y tema las fuentes, el texto reutilizable y los huecos de lectura."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from archivo_fuentes import BIB, clave_ruta, guardar_json, resolver_original
from inventario_maestro import SALIDA

DESTINO = BIB / "recursos" / "por-tema"
CACHE = BIB / "cache" / "texto"
APORTES = BIB.parent / "datos" / "fondo" / "aportes" / "temario"
PAGINAS_VIDEO = BIB.parent / "datos" / "fondo" / "ocr-cotejo-capturas" / "tema-01-03" / "recuperadas" / "indice.json"


def leer(p):
    return json.loads(p.read_text(encoding="utf-8"))


def fuentes_tema(inventario, codigo):
    fichas = {}
    for f in inventario["archivos"]:
        directo = any(u["destino"] == codigo for u in f["usos"])
        sugerencias = [s for s in f["temas_sugeridos"] if s["tema"] == codigo]
        if not directo and not sugerencias:
            continue
        identificador = f.get("sha256") or (clave_ruta(f["ruta"]), f.get("miembro"))
        item = fichas.setdefault(identificador, {"nombre": f["nombre"], "rutas": [], "integrado": False, "afinidad": 0,
                                                "lectura": f["lectura"], "identidad_crc32": f.get("identidad_crc32")})
        if f.get("lectura_local"):
            item["lectura_local"] = f["lectura_local"]
        item["rutas"].append(f["ruta"] + ("::" + f["miembro"] if f.get("miembro") else ""))
        item["integrado"] |= directo
        for s in sugerencias:
            item["afinidad"] = max(item["afinidad"], s.get("p", 0))
    return sorted(fichas.values(), key=lambda f: (not f["integrado"], -f["afinidad"], f["nombre"].casefold()))


def extraer_ley(p):
    import pymupdf

    with pymupdf.open(p) as d:
        return "\n\n".join(f"--- página del PDF {i + 1} ---\n{pg.get_text().strip()}" for i, pg in enumerate(d))


def reunir(inventario, codigo):
    programa, tid = codigo.split("/", 1)
    if programa not in {"tai-2026", "cyl-soporte-2026"}:
        raise ValueError(f"Programa desconocido: {programa}")
    info = leer(BIB / "programas" / (programa + ".json"))
    tema = next((t for t in info["temas"] if t["id"] == tid), None)
    if not tema:
        raise ValueError(f"Tema desconocido: {codigo}")
    origenes = fuentes_tema(inventario, codigo)
    enlaces = [r for r in inventario["fuentes_web"] if codigo in r.get("temas", [])]
    texto = [f"{codigo}\n{tema['epigrafe']}", "Programa: " + info["url"],
             "Corpus de trabajo. Las fuentes sugeridas requieren cotejo antes de usarse en el temario o las claves."]
    propio = BIB / "propio" / (tid + ".tex")
    if propio.exists():
        texto.extend(["[Desarrollo LaTeX]", str(propio), propio.read_text(encoding="utf-8")])
    aporte = APORTES / (tid + ".json")
    material_anterior = None
    # Los demás identificadores del bloque I anterior se refieren a epígrafes distintos.
    if programa == "tai-2026" and (not tid.startswith("b1-") or tid in {"b1-t01", "b1-t04"}) and aporte.is_file():
        previo = leer(aporte)
        material_anterior = {"ruta": str(aporte), "titulo": previo.get("title"), "estado": previo.get("status"),
                             "fuentes": previo.get("sources", []), "pendientes": previo.get("pending", [])}
        if previo.get("text"):
            texto.extend(["[Aporte anterior del fondo con alcance parcial del epígrafe]", str(aporte), previo["text"]])
            for fuente in material_anterior["fuentes"]:
                texto.append(f"{fuente.get('label')} · {fuente.get('locator')} · {fuente.get('pages')}")
            texto.extend(f"Pendiente en el aporte: {n}" for n in material_anterior["pendientes"])
    for web in enlaces:
        texto.extend([f"[Fuente de origen] {web['nombre']}", web["url"], web["estado"]])
        if web.get("ruta"):
            p = resolver_original(web["ruta"])
            if p.suffix.lower() == ".pdf" and p.is_file() and web["fuente"] in {"BOE", "BOCyL"}:
                texto.append(extraer_ley(p))
    for f in origenes:
        if not f["integrado"]:
            continue
        texto.append(f"[Material asignado] {f['nombre']}\n" + "\n".join(f["rutas"]))
        if f.get("lectura_local"):
            nota = leer(Path(f["lectura_local"]))
            if nota["texto"]:
                texto.append("Lectura íntegra de la fuente de consulta:\n" + nota["texto"])
            continue
        id_crc = f.get("identidad_crc32")
        p = CACHE / (str(id_crc) + ".json")
        if id_crc and p.is_file():
            fragmento = leer(p).get("texto", "").strip()
            if fragmento:
                texto.append("Texto extraído disponible en caché, con el alcance del extractor:\n" + fragmento)
    paginas_video = [
        pagina for pagina in leer(PAGINAS_VIDEO)
        if codigo == f"tai-2026/b4-t{pagina['tema']:02d}"
    ] if PAGINAS_VIDEO.is_file() else []
    for pagina in paginas_video:
        recorte = Path(pagina["recorte"])
        transcripcion = recorte.with_suffix(".txt")
        if transcripcion.is_file():
            texto.extend([f"[Vídeo ADAMS, página impresa {pagina['pagina_impresa']}]",
                          str(recorte), transcripcion.read_text(encoding="utf-8")])
    texto.append("[Recursos candidatos para revisión]")
    texto.extend(f"{f['afinidad']:.2f} · {f['lectura']} · {' | '.join(f['rutas'])}" for f in origenes if not f["integrado"])
    base = DESTINO / programa
    base.mkdir(parents=True, exist_ok=True)
    (base / (tid + ".txt")).write_text("\n\n".join(texto) + "\n", encoding="utf-8")
    guardar_json(base / (tid + ".json"), {"tema": codigo, "epigrafe": tema["epigrafe"], "aporte_anterior": material_anterior,
                                         "fuentes_web": enlaces, "fuentes_locales": origenes,
                                         "paginas_recuperadas_del_video": paginas_video}, indent=2)
    return len(origenes), len(enlaces)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("temas", nargs="*", help="Identificadores programa/tema")
    ap.add_argument("--todo", action="store_true", help="Reúne todos los temas de los dos programas")
    a = ap.parse_args()
    if not a.temas and not a.todo:
        ap.error("especifica los temas o usa --todo")
    if a.todo:
        for programa in ("tai-2026", "cyl-soporte-2026"):
            info = leer(BIB / "programas" / (programa + ".json"))
            a.temas.extend(f"{programa}/{t['id']}" for t in info["temas"])
    i = leer(SALIDA)
    for t in dict.fromkeys(a.temas):
        n, w = reunir(i, t)
        print(f"{t}: {n} fuentes o candidatas locales, {w} fuentes web")
