"""Vincula el banco a material publicado y registra los casos que requieren revisión."""
from collections import Counter, defaultdict
import re


CYL_EQUIVALENTES = {
    "cyl-comun-t01": "cyl-c01",
    "cyl-especifico-t02": "cyl-e03",
}

# Señales explícitas del enunciado. Las preguntas con varias señales se revisan aparte.
MATERIAS = {
    "b1-t01": r"estatutos? de autonomia de las comunidades autonomas|reserva de ley organica|reforma(?:s)? de la constitucion|articulo 155 de la constitucion|regencia del reino|sucesion en el trono",
    "b1-t02": r"tribunal constitucional|defensor del pueblo|cortes generales|congreso de los diputados|eleccion de senadores",
    "b1-t03": r"ley 50 1997|mocion de censura|cuestion de confianza|comisiones delegadas del gobierno",
    "b1-t04": r"estatuto basico del empleado publico|trebep|real decreto legislativo 5 2015|regimen disciplinario de los funcionarios",
    "b1-t05": r"ley organica 3 2007|ley organica 1 2004|ley 4 2023|violencia de genero|dependencia personal",
    "b1-t06": r"agenda (?:espana )?digital|dni electronico|servicios de confianza para las transacciones electronicas|eidas",
    "b1-t07": r"reglamento general de proteccion de datos|reglamento 2016 679|delegado de proteccion de datos|reglamento europeo de inteligencia artificial",
    "b1-t08": r"ley 39 2015|procedimiento administrativo comun|real decreto 203 2021|real decreto 311 2022|normas? tecnicas? de interoperabilidad|resoluciones administrativas que vulneren|nulidad de pleno derecho de (?:los )?actos",
    "b1-t09": r"carpeta ciudadana|punto de acceso general|sistema cl ve|directorio comun de unidades|red sara",
    "b2-t01": r"jerarquia de memoria|arquitectura (?:von neumann|harvard|arm)|unidad aritmetico logica|arm es una arquitectura",
    "b2-t02": r"conector usb|pantallas tactiles|impresora laser|velocidad del (?:usb|thunderbolt)",
    "b2-t04": r"kernel de linux|windows server|planificacion de procesos|sistema de archivos ntfs",
    "b2-t06": r"inteligencia de negocio|aprendizaje supervisado|aprendizaje no supervisado|alucinacion de un modelo|\bolap\b",
    "b3-t07": r"elemento html|etiqueta html|validador html",
    "cyl-e09": r"cpd donde se encuentren localizados nuestros servidores",
}


def asignar_pdf(banco, casos, catalogo, firma, normalizar):
    por_id = {key: tema for tema in catalogo for key in (tema["id"], tema["studyTopic"])}
    reglas = {key: re.compile(pattern) for key, pattern in MATERIAS.items() if key in por_id}
    referencias = defaultdict(set)

    def directo(q):
        return next((por_id[key] for key in (q.get("t"), q.get("theory")) if key in por_id), None)

    def candidata(q):
        alias = CYL_EQUIVALENTES.get(q.get("t"))
        if alias in por_id:
            return por_id[alias]
        texto = normalizar(q["e"])
        grupo = q["b"] if q["b"] in {"b1", "b2", "b3", "b4", "cyl"} else None
        matches = [por_id[key] for key, pattern in reglas.items()
                   if (not grupo or key.startswith(grupo + "-")) and pattern.search(texto)]
        return matches[0] if len(matches) == 1 else None

    for q in banco:
        if not q.get("outsideProgram") and (tema := directo(q)):
            referencias[firma(q)].add(tema["id"])
    resumen = {"tests": Counter(), "supuestos": Counter()}
    pendientes = []
    for grupo, preguntas in (("tests", banco), ("supuestos", casos)):
        for q in preguntas:
            if type(q.get("c")) is not int or q.get("keyState") == "sin_verificar":
                resumen[grupo]["sin_clave_para_estudiar"] += 1
                continue
            if q.get("outsideProgram"):
                resumen[grupo]["fuera_de_programa"] += 1
                continue
            tema = directo(q)
            if not tema:
                copias = referencias.get(firma(q), set())
                tema = por_id[next(iter(copias))] if len(copias) == 1 else candidata(q)
                if tema:
                    q["pdfTopic"] = tema["id"]
                    resumen[grupo]["vinculos_recuperados"] += 1
                    if not q.get("t") or q["t"] in CYL_EQUIVALENTES:
                        q["t"] = tema["studyTopic"]
            if not tema:
                estado = "sin_pdf_del_tema"
            elif any(s["heading"] == q.get("pdfSection") for s in tema.get("sections", [])):
                estado = "apartado_enlazado"
            else:
                estado = "pdf_del_tema"
            resumen[grupo][estado] += 1
            if estado == "sin_pdf_del_tema":
                pendientes.append({"id": q["id"], "grupo": grupo, "bloque": q["b"], "tema": q.get("t"),
                                   "fuente": q.get("f"), "anio": q.get("year"), "clave": q.get("keyState"),
                                   "con_explicacion": bool(q.get("x")), "enunciado": q["e"]})
    return resumen, pendientes
