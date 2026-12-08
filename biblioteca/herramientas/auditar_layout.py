"""Revisa páginas fuera de margen, marcadores y fichas de los PDF de estudio."""

import json
import pymupdf

from archivo_fuentes import BIB, guardar_json


def auditar_tema(tema):
    incidencias = []
    laminas = []
    blancas = []
    overview = tema.get("pagina_repaso")
    with pymupdf.open(BIB / tema["pdf"]) as documento:
        marcadores = documento.get_toc()
        for pagina in documento:
            datos = pagina.get_text("dict", clip=pymupdf.INFINITE_RECT(),
                                    flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
            tramos = [t for b in datos["blocks"] if b["type"] == 0 for linea in b["lines"]
                      for t in linea["spans"] if t["text"].strip()]
            fuera = [t["text"] for t in tramos if t["bbox"][0] < -1 or t["bbox"][1] < -1
                     or t["bbox"][2] > pagina.rect.width + 1 or t["bbox"][3] > pagina.rect.height + 1]
            numero = pagina.number + 1
            if fuera:
                incidencias.append({"pagina": numero, "fragmentos": fuera[:5]})
            if sum(c.isalnum() for t in tramos for c in t["text"]) < 12:
                (laminas if pagina.get_image_info() else blancas).append(numero)
        pagina_repaso = (bool(overview) and 1 <= overview <= len(documento)
                         and "Repaso de un vistazo" in documento[overview - 1].get_text())
        return {"id": tema["id"], "programa": tema["programa"], "paginas": len(documento),
                "marcadores": len(marcadores), "marcadores_invalidos": [m for m in marcadores if not 1 <= m[2] <= len(documento)],
                "repaso": bool(pagina_repaso), "desbordes": incidencias, "laminas": laminas, "paginas_sin_contenido": blancas}


def main():
    indice = json.loads((BIB / "pdf" / "indice.json").read_text(encoding="utf-8"))
    temas = [auditar_tema(tema) for tema in indice["temas"].values()]
    resumen = {"temas": len(temas), "paginas": sum(t["paginas"] for t in temas),
               "con_ficha": sum(t["repaso"] for t in temas),
               "paginas_desbordadas": sum(len(t["desbordes"]) for t in temas),
               "laminas": sum(len(t["laminas"]) for t in temas),
               "paginas_sin_contenido": sum(len(t["paginas_sin_contenido"]) for t in temas),
               "marcadores_invalidos": sum(len(t["marcadores_invalidos"]) for t in temas)}
    guardar_json(BIB.parent / "informes" / "auditoria-formato-temarios.json", {"resumen": resumen, "temas": temas}, indent=2)
    print(json.dumps(resumen, ensure_ascii=False))


if __name__ == "__main__":
    main()
