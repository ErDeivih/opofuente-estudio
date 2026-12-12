"""Recompila los temas editados a mano (marcados con `tema.editado`) y actualiza PDF e índice.

`construir_temario.py` respeta estos temas y no los regenera, pero tampoco recompila su PDF.
Este script hace dos pasadas de XeLaTeX sobre cada `tema.tex`, copia el PDF a `biblioteca/pdf`
y refresca páginas, tamaño y marcadores en `biblioteca/lector/indice.json` e `indice.js`.

Uso: python biblioteca/herramientas/reconstruir_ediciones.py [tema ...] [--hilos 4]
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import time

from archivo_fuentes import guardar_json
import construir_temario as ct


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("temas", nargs="*")
    ap.add_argument("--hilos", type=int, default=4)
    args = ap.parse_args()

    indice_p = ct.PDF / "indice.json"
    indice = json.loads(indice_p.read_text(encoding="utf-8"))
    trabajos = []
    for marca in sorted(ct.TEX.glob("*/*/tema.editado")):
        dirt = marca.parent
        if args.temas and dirt.name not in args.temas:
            continue
        trabajos.append((dirt.parent.name, dirt.name, dirt))

    def hacer(trabajo):
        pid, tid, dirt = trabajo
        ok, log = ct.compilar(dirt, "tema")
        if not ok:
            return pid, tid, {"estado": "error", "error": log}
        destino = ct.PDF / pid / f"{tid}.pdf"
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dirt / "tema.pdf", destino)
        return pid, tid, {"estado": "ok", "kb": destino.stat().st_size // 1024, **ct.datos_pdf(destino)}

    errores = []
    with ThreadPoolExecutor(max_workers=args.hilos) as ex:
        for pid, tid, res in ex.map(hacer, trabajos):
            key = f"{pid}/{tid}"
            if res["estado"] == "ok":
                previo = indice["temas"].get(key, {})
                for campo in ("pagina_repaso", "pagina_esquema"):
                    previo.pop(campo, None)
                previo.update(res)
                previo["construido"] = time.strftime("%Y-%m-%d %H:%M")
                indice["temas"][key] = previo
                print(f"ok    {key} {res.get('paginas')} pág", flush=True)
            else:
                errores.append(key)
                print(f"ERROR {key} {res['error'][:300]}", flush=True)

    indice["actualizado"] = time.strftime("%Y-%m-%d %H:%M")
    guardar_json(indice_p, indice, indent=1)
    (ct.BIB / "lector" / "indice.js").write_text(
        "window.OPO_INDICE = " + json.dumps(indice, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"Hecho. {len(trabajos) - len(errores)} temas recompilados, {len(errores)} con error: {errores}")
    if errores:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
