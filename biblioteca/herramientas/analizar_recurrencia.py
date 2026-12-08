"""Cruza los enunciados de bancos históricos con los conceptos del programa vigente."""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from archivo_fuentes import BIB, guardar_json

ROOT = BIB.parent
PROGRAMAS = BIB / "programas"
PREGUNTAS = BIB / "preguntas"
APORTES = ROOT / "datos" / "fondo" / "aportes"
APP = ROOT / "app" / "estudio-datos"
GRUPOS = {
    "tai_test": "TAI test",
    "tai_casos": "TAI supuestos",
    "cyl_test": "CyL test",
    "cyl_casos": "CyL supuestos",
    "adams": "ADAMS",
    "otros_c1": "Otros C1",
}

TAI_RECIENTE = {
    "tai-li-2024": {
        "tai_test": ("tai-li-2024-modelo-a",),
        "tai_casos": ("tai-li-2024-p2-s1", "tai-li-2024-p2-s2"),
    },
    "tai-li-2025": {
        "tai_test": ("tai-age-2025-modelo-a", "acid-tai-li-2025-ext"),
        "tai_casos": ("tai-age-2025-modelo-a-supuesto-1", "tai-age-2025-modelo-a-supuesto-2",
                      "tai-li-2025-ext-p2-s1", "tai-li-2025-ext-p2-s2"),
    },
}
OTROS_C1 = {
    "asamblea-madrid-c1-2022-teoria", "c1-ja-2025-informatica", "csic-ciencia-datos-2026-tecnologia",
    "diputacion-leon-tai-2026-ej1", "granada-bolsa-informatica-2023", "ivap-desarrollo-aplicaciones-2012-a",
    "madrid-aux-tic-2026-practico", "madrid-aux-tic-2026-seleccion-tecnica", "navarra-oficial-sistemas-2025",
    "parlamento-andalucia-ati-2026", "sacyl-informatica-2025", "sas-tecnico-especialista-informatica-2025-libre",
    "sescam-tecnologias-informacion-2026", "uc3m-informatica-2023-teoria", "uc3m-c1-2023-sistemas",
    "uah-tai-2026", "uc3m-c1-2023-desarrollo", "universidad-sevilla-informatica-c1-2025", "zaragoza-ayto-tai-2026-ej1",
    "uva-operador-2026", "zaragoza-ayto-tai-2026-ej2",
}
CYL_SOPORTE_2016 = {"web:TSI_ejer_1_libre_jcyl_2016", "web:TSI_ejer_1_promo_jcyl_2016"}
OTROS_C1_FIRMADOS = {"web:C_ejer_1_libre_UZA_2024"}
OTROS_C1_COTEJADOS = ("cartagena-c1-2026-ej1", "cartagena-c1-2026-ej2", "cartagena-c1-2026-ej3",
                     "ua-c11-25-2026-ej1")

def leer(ruta):
    return json.loads(ruta.read_text(encoding="utf-8-sig"))


def normalizar(texto):
    plegado = unicodedata.normalize("NFKD", texto.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in plegado if not unicodedata.combining(c))).strip()


@dataclass(frozen=True)
class Evidencia:
    enunciado: str
    serie: str
    id: str
    archivo: str
    anio: int | None
    oficial: bool


def admisible(q):
    clave = q.get("c")
    return (
        isinstance(q.get("e"), str)
        and bool(q["e"].strip())
        and type(clave) is int
        and 0 <= clave < len(q.get("o", []))
        and not any(q.get(k) for k in ("anulada", "obsoleta", "revisar", "reserva", "outsideProgram"))
    )


def cargar_evidencia():
    grupos = {k: [] for k in GRUPOS}

    def agregar(grupo, q, serie, archivo, oficial=True, fecha=""):
        if admisible(q):
            anio = re.search(r"(?<!\d)20\d{2}(?!\d)", fecha or serie)
            grupos[grupo].append(Evidencia(normalizar(q["e"]), serie, q["id"],
                                            archivo.relative_to(ROOT).as_posix(),
                                            int(anio[0]) if anio else None, oficial))

    teoria = PREGUNTAS / "oficiales-tai-acidclaw.json"
    for q in leer(teoria):
        if q["parte"] == 1 and q.get("clave") == "oficial" and q["examen"].removesuffix("-ext") not in TAI_RECIENTE:
            agregar("tai_test", q, q["examen"].removesuffix("-ext"), teoria)

    casos = PREGUNTAS / "supuestos-oficiales.json"
    for caso in leer(casos):
        serie = caso["id"].split("-p2-")[0].removesuffix("-ext")
        if serie in TAI_RECIENTE:
            continue
        if serie != "tai-li-2018-ej2" or caso.get("clave") == "definitiva":
            for q in caso["preguntas"]:
                agregar("tai_casos", q, serie, casos)

    for serie, apartados in TAI_RECIENTE.items():
        for grupo, identificadores in apartados.items():
            for identificador in identificadores:
                ruta = APORTES / "examenes" / f"{identificador}.json"
                examen = leer(ruta)
                if examen.get("key_status") != "definitiva":
                    raise ValueError(f"Falta la plantilla definitiva de {identificador}")
                fecha = examen["exercise"]["date"]
                anuladas = set(examen["answer_key"].get("annulled") or [])
                reservas = set(examen["answer_key"].get("reserve_used") or [])
                for q in examen["questions"]:
                    if q["number"] not in anuladas and (not q.get("reserve") or q["number"] in reservas):
                        agregar(grupo, {**q, "reserva": False}, serie, ruta, fecha=fecha)

    for subdir in ("cyl", "examenes"):
        for ruta in sorted((APORTES / subdir).glob("cyl-soporte-*.json")):
            examen = leer(ruta)
            if examen.get("status") != "cotejado" or examen.get("key_status") not in ("definitiva", "fuente"):
                continue
            grupo = "cyl_casos" if "-ej2" in examen["id"] else "cyl_test"
            anuladas = set(examen.get("answer_key", {}).get("annulled") or [])
            for q in examen["questions"]:
                if q.get("number") not in anuladas:
                    agregar(grupo, q, examen["id"], ruta, oficial=examen["key_status"] == "definitiva",
                            fecha=str(examen.get("exercise", {}).get("date") or ""))

    for identificador in OTROS_C1_COTEJADOS:
        ruta = APORTES / "examenes" / f"{identificador}.json"
        examen = leer(ruta)
        if examen.get("status") != "cotejado" or examen.get("key_status") not in ("definitiva", "fuente"):
            continue
        anuladas = set(examen["answer_key"].get("annulled") or [])
        reservas = set(examen["answer_key"].get("reserve_used") or [])
        for q in examen["questions"]:
            if q["number"] not in anuladas and (not q.get("reserve") or q["number"] in reservas):
                agregar("otros_c1", {**q, "reserva": False}, identificador, ruta, fecha=examen["exercise"]["date"])

    publicado = leer(APP / "indice.json")
    fechas = {examen["id"]: examen.get("date") or "" for examen in publicado["exams"]}
    for bloque in publicado["blocks"]:
        ruta = APP / bloque["file"]
        for q in leer(ruta):
            examen = q.get("exam", "")
            if not isinstance(examen, str):
                continue
            if examen.startswith(("adams-cuestionarios-", "sup4-supuesto-")) and q.get("keyStatus") == "fuente":
                agregar("adams", q, examen, ruta, oficial=False)
            if examen == "oficial-cyl-soporte-2026-06-06" and q.get("keyStatus") == "definitiva":
                agregar("cyl_test", q, examen, ruta, fecha="2026-06-06")
            if examen in CYL_SOPORTE_2016 and q.get("keyState") == "cotejada_fuente":
                agregar("cyl_test", q, examen, ruta, fecha=fechas[examen])
            if examen in OTROS_C1 and q.get("keyStatus") == "definitiva":
                agregar("otros_c1", q, examen, ruta, fecha=fechas.get(examen, ""))
            if examen in OTROS_C1_FIRMADOS and q.get("keyState") == "cotejada_fuente":
                agregar("otros_c1", q, examen, ruta, fecha=fechas[examen])
    return grupos


def contar(evidencias):
    return {
        "preguntas": len({ev.enunciado for ev in evidencias}),
        "series": len({ev.serie for ev in evidencias}),
    }


def analizar(temas, grupos):
    origen = PROGRAMAS / "conceptos-recurrentes.tsv"
    resultados = {tema: [] for tema in temas}
    coincidencias_tema = {tema: set() for tema in temas}
    anios = [ev.anio for grupo in grupos.values() for ev in grupo if ev.oficial and ev.anio]
    desde = max(anios, default=2026) - 3

    def evidencia(tid, matches):
        prefijo = "cyl_" if tid.startswith("cyl-") else "tai_"
        oficial = [ev for grupo, ev in matches if grupo.startswith(prefijo) and ev.oficial]
        reciente = [ev for ev in oficial if ev.anio is not None and ev.anio >= desde]
        complementaria = [ev for grupo, ev in matches if not (grupo.startswith(prefijo) and ev.oficial)]
        return {"own": contar(oficial), "recent": contar(reciente), "extra": contar(complementaria)}

    for linea in origen.read_text(encoding="utf-8-sig").splitlines():
        if not linea.strip() or linea.startswith("#"):
            continue
        ids, nombre, expresion = linea.split("\t")
        patron = re.compile(expresion)
        por_fuente = {}
        encajes = []
        for grupo, evidencias in grupos.items():
            coincidencias = [ev for ev in evidencias if patron.search(ev.enunciado)]
            if not coincidencias:
                continue
            encajes.extend((grupo, ev) for ev in coincidencias)
            ejemplos = {}
            for ev in coincidencias:
                ejemplos.setdefault(ev.serie, {"id": ev.id, "archivo": ev.archivo, "serie": ev.serie})
            por_fuente[grupo] = {**contar(coincidencias), "ejemplos": list(ejemplos.values())[:4]}
        for tid in ids.split(","):
            resultados[tid].append({"nombre": nombre, "por_fuente": por_fuente, "impacto": evidencia(tid, encajes)})
            coincidencias_tema[tid].update(encajes)

    def prioridad(tid, concepto):
        fuentes = concepto["por_fuente"]
        def suma(dimension, prefijo):
            return sum(v[dimension] for k, v in fuentes.items() if k.startswith(prefijo))
        propia, cruzada = ("cyl", "tai") if tid.startswith("cyl-") else ("tai", "cyl")
        return (-suma("series", propia), -suma("preguntas", propia), -suma("series", cruzada),
                -suma("preguntas", cruzada), -suma("preguntas", "adams"), concepto["nombre"])

    for tid, conceptos in resultados.items():
        if not conceptos:
            raise ValueError(f"El tema {tid} carece de conceptos para el esquema.")
        conceptos.sort(key=lambda c: prioridad(tid, c))
    panel = {}
    for tid, matches in coincidencias_tema.items():
        conceptos = [{"name": c["nombre"], **c["impacto"]} for c in resultados[tid]]
        conceptos.sort(key=lambda c: (-c["own"]["series"], -c["recent"]["series"], -c["own"]["preguntas"],
                                      -c["extra"]["series"], c["name"]))
        panel[tid] = {**evidencia(tid, matches), "since": desde, "concepts": conceptos}
    return resultados, panel


def escribir_informe(temas, resumen, resultados):
    lineas = [
        "# Prioridades de repaso a partir de preguntas históricas", "",
        "Recuento de enunciados distintos en cada grupo, con coincidencias por vocabulario del programa vigente.",
        "Una pregunta puede tocar varios conceptos. La ausencia de coincidencias puede deberse al vocabulario o a la muestra.",
        "El PDF ordena primero las coincidencias de la propia oposición. El programa completo sigue siendo la guía de cobertura.", "",
        "Se excluyen anuladas, reservas sin activar, preguntas obsoletas o marcadas para revisión y supuestos TAI de 2018 con claves propuestas.",
        "En CyL se incluyen los solucionarios parciales de 2007 y 2009, los dos ejercicios cotejados de 2016 y la definitiva de junio de 2026.",
        "En TAI se usa el modelo A definitivo de ingreso libre de 2024. Los llamamientos de la convocatoria 2025 forman una sola serie, con un solo modelo del ordinario.",
        "Para el factor reciente se usa el año de celebración cuando consta. ADAMS y los otros C1 aportan práctica complementaria.", "",
        "| Grupo | Enunciados distintos | Series |", "| --- | ---: | ---: |",
    ]
    lineas += [f"| {GRUPOS[k]} | {v['preguntas']} | {v['series']} |" for k, v in resumen.items()]
    for tid, conceptos in resultados.items():
        lineas += ["", f"## {tid} · {temas[tid]}", "", "| Concepto | Coincidencias | Ejemplos |", "| --- | --- | --- |"]
        for concepto in conceptos:
            fuentes = concepto["por_fuente"]
            cuentas = ", ".join(f"{GRUPOS[k]} {v['preguntas']} ({v['series']} series)" for k, v in fuentes.items()) or "Sin coincidencias en la muestra"
            ejemplos = [v["ejemplos"][0] for v in fuentes.values()]
            referencias = ", ".join(f"[{ev['id']}](../{ev['archivo']})" for ev in ejemplos) or "—"
            lineas.append(f"| {concepto['nombre']} | {cuentas} | {referencias} |")
    (ROOT / "informes" / "recurrencia-preguntas.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")


def main():
    temas = {
        tema["id"]: tema["epigrafe"]
        for pid in ("tai-2026", "cyl-soporte-2026")
        for tema in leer(PROGRAMAS / f"{pid}.json")["temas"]
    }
    grupos = cargar_evidencia()
    if not all(grupos.values()):
        raise ValueError("Cada grupo debe tener datos antes de actualizar el análisis.")
    resumen = {g: contar(evidencias) for g, evidencias in grupos.items()}
    resultados, panel = analizar(temas, grupos)
    guardar_json(BIB / "recursos" / "recurrencia.json",
                 {"grupos": GRUPOS, "muestra": resumen, "temas": resultados, "panel": panel}, indent=2)
    escribir_informe(temas, resumen, resultados)
    for g, v in resumen.items():
        print(f"{GRUPOS[g]} | preguntas distintas {v['preguntas']} | series {v['series']}")
    print(f"{len(resultados)} temas")


if __name__ == "__main__":
    main()
