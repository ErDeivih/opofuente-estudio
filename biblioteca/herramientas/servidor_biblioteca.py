"""Servidor local de la biblioteca: lector de temario, test por tema y bandeja de recursos nuevos.

  python -B biblioteca/herramientas/servidor_biblioteca.py      ->  http://127.0.0.1:8766/biblioteca/lector/

Sirve en solo lectura todo el proyecto (para leer los PDF y el banco publicado de la app) y añade
una pequeña API que solo escribe dentro de biblioteca/:
  GET  /api/bandeja            registro de lo subido
  POST /api/subir              sube un fichero (cuerpo crudo; nombre en la cabecera X-Nombre)
  POST /api/enlace             {"url"} descarga un recurso público a la bandeja
  POST /api/asignar            {"id", "tema", "rol"}  añade la fuente al tema y lo reconstruye
  POST /api/descartar          {"id"}
  GET  /api/construccion       estado de la última reconstrucción
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from zipfile import BadZipFile, ZipFile

from archivo_fuentes import ARCHIVO, FUENTES_LOCALES, resolver_original
from importar_enlace import descargar_enlace

BIB = Path(__file__).resolve().parents[1]
ROOT = BIB.parent
BANDEJA = BIB / "bandeja"
ENTRADA = BANDEJA / "entrada"
REGISTRO = BANDEJA / "registro.json"
EXTRA = BIB / "programas" / "fuentes-extra.json"
FUENTES_BANDEJA = BIB / "fuentes" / "bandeja"
CATALOGO = ROOT / "datos" / "fondo" / "catalogo.json"
INVENTARIO = BIB / "recursos" / "inventario-maestro.json"
MAX_BYTES = 400 * 1024 * 1024
ROLES = {"resumen", "desarrollo", "test", "extra", "anexo"}
EXT_TEXTO = {".docx", ".md", ".txt", ".tex", ".pdf", ".html", ".htm"}
EXT_IMAGEN = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

candado = threading.Lock()
construccion = {"estado": "inactiva", "temas": [], "salida": "", "inicio": None, "fin": None}


def leer(p, defecto):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def guardar(p, datos):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


_identidades = None
_inventario = {"mtime": None, "datos": {}}


def inventario_actual():
    if not INVENTARIO.is_file():
        return {}
    mtime = INVENTARIO.stat().st_mtime_ns
    if _inventario["mtime"] != mtime:
        datos = leer(INVENTARIO, {})
        copias = {}
        for f in datos.get("archivos", []):
            sha = f.get("sha256")
            if sha and f.get("disponible") and (sha not in copias or len(f["usos"]) > len(copias[sha]["usos"])):
                copias[sha] = f
        _inventario.update(mtime=mtime, datos={"resumen": datos.get("resumen", {}),
                                                "fecha": datos.get("fecha"), "copias": copias,
                                                "archivos": datos.get("archivos", []),
                                                "fuentes_web": datos.get("fuentes_web", [])})
    return _inventario["datos"]


def identidades_catalogo() -> dict:
    """identity (tamaño-crc32) -> ruta, del catálogo del fondo que mantienen los otros carriles."""
    global _identidades
    if _identidades is None:
        _identidades = {}
        for e in leer(CATALOGO, []):
            _identidades.setdefault(e.get("identity"), e.get("name") or e.get("path"))
    return _identidades


_rutas = {"mtime": None, "mapa": {}}


def rutas_recursos() -> dict:
    f = BIB / "recursos" / "recursos.json"
    if not f.exists():
        return {}
    m = f.stat().st_mtime_ns
    if _rutas["mtime"] != m:
        datos = leer(f, {"recursos": []})
        _rutas["mapa"] = {r["id"]: (r["ruta"], r.get("miembro"), r.get("nombre"))
                         for r in datos.get("recursos", []) if r.get("ruta")}
        _rutas["mtime"] = m
    return _rutas["mapa"]


def texto_de(p: Path, limite=60000) -> str:
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            import fitz
            with fitz.open(p) as d:
                return "\n".join(pg.get_text() for pg in list(d)[:40])[:limite]
        if ext == ".docx":
            r = subprocess.run(["pandoc", "-f", "docx", "-t", "plain", str(p)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
            return r.stdout[:limite]
        if ext in (".md", ".txt", ".tex", ".html", ".htm"):
            t = p.read_text(encoding="utf-8", errors="replace")[:limite * 2]
            return re.sub(r"<[^>]+>", " ", t)[:limite]
    except Exception as e:
        return f"[no se pudo leer: {e}]"
    return ""


_modelo = None


def modelo_temas():
    """TF-IDF sobre epígrafe + títulos y texto ya construido de cada tema."""
    global _modelo
    if _modelo is None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        docs, ids = [], []
        for prog in ("tai-2026", "cyl-soporte-2026"):
            for t in leer(BIB / "programas" / f"{prog}.json", {}).get("temas", []):
                extra = ""
                f = BIB / "tex" / prog / t["id"] / "tema.tex"
                if f.exists():
                    extra = re.sub(r"\\[a-zA-Z]+|[{}\[\]]", " ", f.read_text(encoding="utf-8", errors="replace")[:150000])
                docs.append((t["epigrafe"] + " ") * 8 + extra)
                ids.append(f"{prog}/{t['id']}")
        v = TfidfVectorizer(strip_accents="unicode", lowercase=True, max_features=60000, sublinear_tf=True,
                            ngram_range=(1, 2), min_df=1)
        _modelo = (v, v.fit_transform(docs), ids)
    return _modelo


def sugerir(texto: str, nombre: str, n=3):
    if not texto.strip() and not nombre:
        return []
    from sklearn.metrics.pairwise import linear_kernel
    v, X, ids = modelo_temas()
    q = v.transform([(nombre + " ") * 5 + texto])
    s = linear_kernel(q, X).ravel()
    orden = s.argsort()[::-1][:n]
    return [{"tema": ids[i], "puntuacion": round(float(s[i]), 3)} for i in orden if s[i] > 0]


def tipo_de(nombre: str) -> str:
    ext = Path(nombre).suffix.lower()
    if ext in EXT_IMAGEN:
        return "imagen"
    if ext in (".zip", ".rar", ".7z"):
        return "archivo"
    if ext in (".apkg", ".colpkg"):
        return "mazo"
    if ext in EXT_TEXTO:
        return "documento"
    return "otro"


def registrar(nombre: str, datos: bytes, url: str | None = None) -> dict:
    nombre = re.sub(r'[\\/:*?"<>|]+', "_", nombre).strip() or "sin-nombre"
    sha = hashlib.sha256(datos).hexdigest()
    ident = f"{len(datos):x}-{zlib.crc32(datos) & 0xffffffff:08x}"
    with candado:
        reg = leer(REGISTRO, {"entradas": []})
        for e in reg["entradas"]:
            if e["sha256"] == sha:
                if url and url not in e.get("urls", []):
                    e.setdefault("urls", []).append(url)
                    guardar(REGISTRO, reg)
                return {**e, "repetido": True}
        ENTRADA.mkdir(parents=True, exist_ok=True)
        rid = time.strftime("%Y%m%d-%H%M%S") + "-" + sha[:6]
        dest = ENTRADA / f"{rid}__{nombre}"
        dest.write_bytes(datos)
        entrada = {"id": rid, "nombre": nombre, "ruta": dest.relative_to(BIB).as_posix(), "sha256": sha,
                   "identity": ident, "bytes": len(datos), "tipo": tipo_de(nombre), "subido": time.strftime("%Y-%m-%d %H:%M"),
                   "estado": "nuevo", "en_fondo": identidades_catalogo().get(ident)}
        anterior = inventario_actual().get("copias", {}).get(sha)
        if anterior:
            entrada["duplicado_exacto"] = {"nombre": anterior["nombre"],
                                            "usos": [uso["destino"] for uso in anterior["usos"]],
                                            "asignaciones": anterior["usos"]}
        if url:
            entrada["urls"] = [url]
        reg["entradas"].append(entrada)
        guardar(REGISTRO, reg)
    # análisis (fuera del candado, puede tardar)
    if anterior and (anterior["temas_sugeridos"] or anterior["usos"] or anterior.get("archivo")):
        lista = [s for s in anterior["temas_sugeridos"] if "tema" in s]
        if not lista:
            lista = [{"tema": u["destino"]} for u in anterior["usos"] if u["destino"].startswith(("tai-2026/", "cyl-soporte-2026/"))]
        entrada.update(caracteres=0, sugerencias=lista, parece_test=anterior["clase"] == "test")
    else:
        txt = texto_de(dest) if entrada["tipo"] == "documento" else ""
        entrada["caracteres"] = len(txt)
        entrada["sugerencias"] = sugerir(txt, Path(nombre).stem.replace("_", " "))
        entrada["parece_test"] = bool(re.search(r"(?m)^\s*(?:\d{1,3}[.)-])\s+.+\n\s*a[).]\s", txt))
    entrada["estado"] = "por asignar"
    with candado:
        reg = leer(REGISTRO, {"entradas": []})
        for e in reg["entradas"]:
            if e["id"] == entrada["id"]:
                e.update({k: entrada[k] for k in ("caracteres", "sugerencias", "parece_test")})
                if e["estado"] == "nuevo":
                    e["estado"] = "por asignar"
                entrada = e
                break
        guardar(REGISTRO, reg)
    return entrada


def asignar(rid: str, tema: str, rol: str) -> dict:
    if rol not in ROLES:
        raise ValueError(f"rol no válido: {rol}")
    prog, tid = tema.split("/", 1)
    if not any(t["id"] == tid for t in leer(BIB / "programas" / f"{prog}.json", {}).get("temas", [])):
        raise ValueError(f"tema desconocido: {tema}")
    with candado:
        reg = leer(REGISTRO, {"entradas": []})
        e = next(x for x in reg["entradas"] if x["id"] == rid)
        if any(a["destino"] == tema and a["rol"] == rol
               for a in e.get("duplicado_exacto", {}).get("asignaciones", [])):
            return {**e, "ya_asignado": True}
        origen = BIB / e["ruta"]
        FUENTES_BANDEJA.mkdir(parents=True, exist_ok=True)
        destino = FUENTES_BANDEJA / f"{rid}__{e['nombre']}"
        if not destino.exists():
            shutil.copyfile(origen, destino)
        rel = destino.relative_to(BIB / "fuentes").as_posix()
        extra = leer(EXTRA, {})
        lista = extra.setdefault(prog, {}).setdefault(tid, {}).setdefault(rol, [])
        if rel in lista:
            return {**e, "ya_asignado": True}
        lista.append(rel)
        guardar(EXTRA, extra)
        e.setdefault("asignado", [])
        if {"tema": tema, "rol": rol} not in e["asignado"]:
            e["asignado"].append({"tema": tema, "rol": rol})
        e["estado"] = "asignado"
        guardar(REGISTRO, reg)
    reconstruir([tid])
    return e


def reconstruir(temas):
    def run():
        construccion.update(estado="en curso", temas=temas, inicio=time.strftime("%H:%M:%S"), fin=None, salida="")
        r = subprocess.run([sys.executable, "-B", "-W", "ignore", str(BIB / "herramientas" / "construir_temario.py"), *temas],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        construccion.update(estado="hecha" if r.returncode == 0 else "error", salida=(r.stdout + r.stderr)[-4000:],
                            fin=time.strftime("%H:%M:%S"))
    threading.Thread(target=run, daemon=True).start()


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript",
                      ".webmanifest": "application/manifest+json", ".pdf": "application/pdf"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *a):
        pass

    def send_head(self):
        ruta = Path(self.translate_path(self.path)).resolve()
        if ruta.is_relative_to(ARCHIVO.resolve()) or ruta.is_relative_to(FUENTES_LOCALES.resolve()):
            self.send_error(404)
            return None
        return super().send_head()

    def responder(self, datos, codigo=200):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path == "/":
            self.send_response(302)
            self.send_header("Location", "/biblioteca/lector/")
            self.end_headers()
            return
        if self.path.startswith("/api/bandeja"):
            return self.responder(leer(REGISTRO, {"entradas": []}))
        if self.path.startswith("/api/construccion"):
            return self.responder(construccion)
        if urlsplit(self.path).path == "/api/inventario":
            return self.consultar_inventario()
        if self.path.startswith("/api/fichero"):
            return self.servir_recurso()
        return super().do_GET()

    def consultar_inventario(self):
        inv = inventario_actual()
        parametros = parse_qs(urlsplit(self.path).query)
        consulta = (parametros.get("q", [""])[0][:120]).casefold().split()
        base = {"resumen": inv.get("resumen", {}), "fecha": inv.get("fecha")}
        if not consulta:
            return self.responder(base)
        encontradas = []
        for f in inv.get("archivos", []):
            texto = " ".join([f["ruta"], f.get("miembro", ""), f["clase"], f["lectura"], f["integracion"]]
                             + f["origenes"] + [t["tema"] for t in f["temas_sugeridos"]]
                             + [u["destino"] for u in f["usos"]]).casefold()
            if all(p in texto for p in consulta):
                encontradas.append({k: f.get(k) for k in
                                    ("nombre", "origenes", "clase", "lectura", "integracion", "miembro", "ruta")})
        for f in inv.get("fuentes_web", []):
            texto = " ".join(str(f.get(k) or "") for k in ("url", "nombre", "fuente", "estado")).casefold()
            if all(p in texto for p in consulta):
                encontradas.append({"nombre": f.get("nombre") or f["url"], "ruta": f["url"],
                                    "origenes": [f["fuente"]], "integracion": f["estado"], "clase": "web"})
        return self.responder({**base, "total": len(encontradas), "resultados": encontradas[:50]})

    def servir_recurso(self):
        """Abre un recurso catalogado (solo los que figuran en recursos.json, por su identidad)."""
        rid = (parse_qs(urlsplit(self.path).query).get("id") or [""])[0]
        ruta, miembro, nombre = rutas_recursos().get(rid, (None, None, None))
        if not ruta or not (p := resolver_original(ruta)).is_file():
            return self.responder({"error": "recurso no disponible"}, 404)
        if miembro:
            try:
                with ZipFile(p) as z:
                    info = z.getinfo(miembro)
                    with z.open(info) as f:
                        return self.enviar_recurso(Path(miembro).name, info.file_size, f)
            except (KeyError, BadZipFile):
                return self.responder({"error": "documento no disponible en el ZIP"}, 404)
        with p.open("rb") as f:
            return self.enviar_recurso(nombre or Path(ruta).name, p.stat().st_size, f)

    def enviar_recurso(self, nombre, bytes_totales, fichero):
        import mimetypes
        from urllib.parse import quote

        tipo = mimetypes.guess_type(nombre)[0] or "application/octet-stream"
        muestra = tipo in {"application/pdf", "text/plain", "image/png", "image/jpeg", "image/webp"}
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(bytes_totales))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Disposition", ("inline" if muestra else "attachment") + "; filename*=UTF-8''" + quote(nombre))
        self.end_headers()
        shutil.copyfileobj(fichero, self.wfile)

    def do_POST(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return self.responder({"error": "solo local"}, 403)
        puerto = self.server.server_port
        origen = self.headers.get("Origin")
        if origen and origen not in {f"http://127.0.0.1:{puerto}", f"http://localhost:{puerto}"}:
            return self.responder({"error": "origen no admitido"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0:
                raise ValueError
        except ValueError:
            return self.responder({"error": "longitud de solicitud no válida"}, 400)
        if self.path == "/api/enlace" and (n > 8192 or self.headers.get_content_type() != "application/json"):
            return self.responder({"error": "envía una URL en formato JSON"}, 400)
        if n > MAX_BYTES:
            return self.responder({"error": "fichero demasiado grande"}, 413)
        cuerpo = self.rfile.read(n)
        try:
            if self.path == "/api/subir":
                nombre = unquote(self.headers.get("X-Nombre") or "sin-nombre")
                return self.responder(registrar(nombre, cuerpo))
            datos = json.loads(cuerpo or b"{}")
            if self.path == "/api/enlace":
                nombre, contenido, url = descargar_enlace(datos.get("url"))
                return self.responder(registrar("web-" + nombre, contenido, url))
            if self.path == "/api/asignar":
                return self.responder(asignar(datos["id"], datos["tema"], datos.get("rol", "extra")))
            if self.path == "/api/descartar":
                with candado:
                    reg = leer(REGISTRO, {"entradas": []})
                    for e in reg["entradas"]:
                        if e["id"] == datos["id"]:
                            e["estado"] = "descartado"
                    guardar(REGISTRO, reg)
                return self.responder({"ok": True})
            if self.path == "/api/reconstruir":
                reconstruir(datos.get("temas", []))
                return self.responder({"ok": True})
        except Exception as e:
            return self.responder({"error": str(e)}, 400)
        return self.responder({"error": "ruta desconocida"}, 404)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puerto", type=int, default=8766)
    ap.add_argument("--sin-abrir", action="store_true")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.puerto}/biblioteca/lector/"
    srv = ThreadingHTTPServer(("127.0.0.1", a.puerto), partial(Handler, directory=str(ROOT)))
    print(url, flush=True)
    if not a.sin_abrir and os.name == "nt":
        os.startfile(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
