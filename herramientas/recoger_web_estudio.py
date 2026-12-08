"""Contrasta Baquedano con la copia local y extrae los tests visibles de Astrocuestión."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import re
import unicodedata
from collections import defaultdict
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
import pymupdf

from publicar_estudio import D, ROOT, atomic_json, encode, load, normalize, options_valid

OUT = D / "fondo"
BAQUEDANO = "https://www.baquedano.es/grupo_C.html"
ASTRO = "https://artulance.github.io/astrocuestion/"


def get(url):
    if urlsplit(url).hostname in {"www.baquedano.es", "baquedano.es"} and url.startswith("http://"):
        url = "https://" + url[7:]
    address = quote(url, safe="%:/?&=#@+")
    with urlopen(Request(address, headers={"User-Agent": "Opofuente/1.0 (catalogo local)"}), timeout=35) as response:
        return response.read()


def soup(url):
    return BeautifulSoup(get(url), "html.parser")


def text(node):
    return " ".join(node.stripped_strings)


def pdf_ok(path):
    if not path.is_file():
        return False
    try:
        with pymupdf.open(path) as document:
            return document.is_pdf and document.page_count > 0
    except RuntimeError:
        return False


def baquedano(download):
    tree = soup(BAQUEDANO)
    local = {path.name.casefold(): path for folder in (ROOT / "entrada" / "baquedano", D / "c_all", OUT / "baquedano")
             for path in folder.rglob("*.pdf") if pdf_ok(path)}
    rows = {}
    for anchor in tree.find_all("a", href=True):
        url = urljoin(BAQUEDANO, anchor["href"])
        parts = urlsplit(url)
        if parts.hostname not in {"www.baquedano.es", "baquedano.es"} or not parts.path.lower().endswith(".pdf"):
            continue
        tr = anchor.find_parent("tr")
        if not tr:
            continue
        cells = [text(cell) for cell in tr.find_all("td", recursive=False)]
        if len(cells) < 3 or not re.fullmatch(r"\d{4}", cells[0]):
            continue
        title = cells[1]
        name = Path(unquote(parts.path)).name
        old_name = re.sub(r"[^\w.-]+", "_", parts.path.rsplit("/", 1)[-1])[:90]
        safe_name = re.sub(r"[^\w.-]+", "_", name)
        existing = local.get(name.casefold()) or local.get(old_name.casefold()) or local.get(safe_name.casefold())
        checksum = sha256(url.encode()).hexdigest()[:10]
        staged = OUT / "baquedano" / f"{Path(safe_name).stem[:100]}-{checksum}.pdf"
        if pdf_ok(staged):
            existing = staged
        solution = re.search(r"\bsoluci|\bplantilla|_sol(?:_|\d)", title + " " + name, re.I)
        if re.search(r"ejercicio\s+y\s+soluci|_ejer_sol_", title + " " + name, re.I):
            role = "ejercicio y solución"
        else:
            role = "solución" if solution else "ejercicio"
        generated = bool(re.search(r"\bIA\b|\bGemini\b|\bChatGPT\b", title + " " + name, re.I))
        rows[url] = {"url": url, "title": title, "year": int(cells[0]), "listed": cells[3] if len(cells) > 3 else "",
                     "role": role, "generated_key_hint": generated, "name": name, "existing": str(existing or ""),
                     "destination": str(staged), "status": "local" if existing else "pendiente"}
    def pull(row):
        if row["existing"] or not download:
            return row
        try:
            body = get(row["url"])
            with pymupdf.open(stream=body, filetype="pdf") as document:
                if not document.is_pdf or not document.page_count:
                    raise ValueError("El servidor no devolvió un PDF legible.")
            path = Path(row["destination"])
            atomic_json(path, body)
            return row | {"existing": str(path), "status": "descargado"}
        except (OSError, RuntimeError, ValueError) as exc:
            return row | {"status": "error", "error": str(exc)}
    with ThreadPoolExecutor(max_workers=4) as pool:
        result = list(pool.map(pull, rows.values()))
    atomic_json(OUT / "baquedano.json", encode(result))
    return result


def pair_key(name):
    plain = "".join(c for c in unicodedata.normalize("NFD", Path(name).stem.casefold())
                    if not unicodedata.combining(c))
    parts = re.split(r"[^a-z0-9]+", plain)
    tokens = [re.sub(r"^(?:ejer|ejercicio|sol|solucion|plantilla)(?=$|\d)", "", token) for token in parts]
    modifiers = {"", "def", "definitiva", "prov", "provisional", "ia", "gemini", "chatgpt", "anexo"}
    return tuple(token for token in tokens if token not in modifiers)


def oficiales_cotejadas():
    fuentes = OUT / "aportes" / "examenes"
    referencias = {
        "C_ejer_1_libre_CSI_2026.pdf": "csic-ciencia-datos-2026-tecnologia",
        "C_ejer_1_libre_DZA_2026.pdf": "diputacion-zaragoza-tai-2026",
        "C_ejer_1_libre_RMU_2026.pdf": "murcia-te-informatica-2026",
    }
    resultado = {}
    for nombre, identificador in referencias.items():
        ruta = fuentes / f"{identificador}.json"
        if not ruta.exists():
            continue
        registro = load(ruta)
        plantilla = registro.get("answer_key") or {}
        url = plantilla.get("definitive_url") or plantilla.get("url")
        if registro.get("status") != "cotejado" or not str(url).startswith("https://"):
            continue
        resultado[nombre] = {
            "registro": identificador,
            "url": url,
            "documento": plantilla.get("document"),
            "estado_clave": registro.get("key_status"),
        }
    return resultado


def catalogar_pares(rows):
    keys = defaultdict(list)
    for row in rows:
        if row["role"] == "solución":
            keys[pair_key(row["name"])].append(row)
    pares = []
    verificados = oficiales_cotejadas()
    for row in rows:
        if row["role"] == "solución":
            continue
        identity = pair_key(row["name"])
        candidates = [row] if row["role"] == "ejercicio y solución" else keys.get(identity, [])
        candidates = [candidate for candidate in candidates if candidate["year"] == row["year"]]
        candidates.sort(key=lambda entry: (entry["generated_key_hint"], not bool(re.search(
            r"\bdefinitiv|_def_", entry["title"] + " " + entry["name"], re.I)), entry["name"].casefold()))
        candidates = [{"nombre": key["name"], "url": key["url"], "archivo": key["existing"],
                       "sugerida_por_ia": key["generated_key_hint"]} for key in candidates]
        pair = {"examen": row["name"], "titulo": row["title"], "anio": row["year"], "url": row["url"],
                "archivo": row["existing"], "soluciones_candidatas": candidates,
                "con_solucion_local": any(key["archivo"] and not key["sugerida_por_ia"] for key in candidates)}
        if oficial := verificados.get(row["name"]):
            pair["fuente_oficial_cotejada"] = oficial
        pares.append(pair)
    summary = {"documentos_del_indice": len(rows), "copias_locales": sum(bool(row["existing"]) for row in rows),
               "cuadernillos": len(pares), "con_solucion_local": sum(row["con_solucion_local"] for row in pares),
               "solo_ia": sum(bool(row["soluciones_candidatas"]) and all(key["sugerida_por_ia"] for key in row["soluciones_candidatas"])
                              for row in pares), "sin_candidata_por_nombre": sum(not row["soluciones_candidatas"] for row in pares),
               "fuentes_oficiales_cotejadas_anotadas": sum("fuente_oficial_cotejada" in row for row in pares)}
    atomic_json(ROOT / "informes" / "pares-baquedano.json", encode({"resumen": summary, "pares": pares}))
    return summary


def source_key(q):
    return normalize(q["e"]), tuple(sorted(normalize(o) for o in q["o"]))


def astrocuestion():
    root = soup(ASTRO)
    listings = {}
    for link in root.select("a.quiz-link[href]"):
        url = urljoin(ASTRO, link["href"])
        if urlsplit(url).hostname == "artulance.github.io" and urlsplit(url).path.startswith("/astrocuestion/test/"):
            heading = link.find_previous("h2")
            listings[url] = {"url": url, "title": text(link), "section": text(heading) if heading else ""}
    bank = {source_key(q): q["id"] for q in load(D / "preguntas.js") if options_valid(q)}

    def pull(entry):
        try:
            page = soup(entry["url"])
        except OSError as exc:
            return entry | {"status": "error", "error": str(exc), "questions": []}
        questions, rejected = [], []
        for number, part in enumerate(page.select(".zona_cuestionario > div"), 1):
            title = part.find("h2")
            alternatives = part.select("[data-correct]")
            if not title or not alternatives:
                continue
            e = re.sub(r"^\s*\d+[.)]\s*", "", text(title))
            options = [text(a) for a in alternatives]
            marked = [i for i, a in enumerate(alternatives) if a.get("data-correct") == "true"]
            question = {"e": e, "o": options}
            if not e or not options_valid(question) or len(marked) != 1:
                rejected.append(question | {"number": number, "marked": marked})
                continue
            locator = f"{entry['url']}#{number}"
            identifier = sha256(locator.encode()).hexdigest()[:16]
            questions.append(question | {"id": f"astro-{identifier}", "number": number,
                                          "source_key": marked[0], "matching_bank_id": bank.get(source_key(question)),
                                          "hints": [a.get("data-hint", "") for a in alternatives]})
        status = "leído" if questions else "sin preguntas reconocidas"
        return entry | {"status": status, "questions": questions, "rejected": len(rejected), "rejected_items": rejected}
    with ThreadPoolExecutor(max_workers=4) as pool:
        result = list(pool.map(pull, listings.values()))
    atomic_json(OUT / "astrocuestion.json", encode(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--descargar", action="store_true")
    parser.add_argument("--solo-baquedano", action="store_true")
    args = parser.parse_args()
    a = baquedano(args.descargar)
    pares = catalogar_pares(a)
    if args.solo_baquedano:
        print(pares)
        return
    b = astrocuestion()
    summary = {
        "baquedano": {"links": len(a), "present": sum(bool(row["existing"]) for row in a),
                      "downloaded_this_run": sum(row["status"] == "descargado" for row in a),
                      "pending": sum(not row["existing"] for row in a),
                      "site_generated_key_labels": sum(row["generated_key_hint"] for row in a)},
        "astrocuestion": {"tests": len(b), "read": sum(row["status"] == "leído" for row in b),
                          "questions": sum(len(row["questions"]) for row in b),
                          "matching_bank": sum(bool(q["matching_bank_id"]) for row in b for q in row["questions"]),
                          "rejected": sum(row.get("rejected", 0) for row in b)},
    }
    atomic_json(ROOT / "informes" / "fondo-web.json", encode(summary))
    print(summary)


if __name__ == "__main__":
    main()
