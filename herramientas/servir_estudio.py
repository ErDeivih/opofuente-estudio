"""Abre la academia en localhost, con la interfaz anterior disponible desde el menú."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import subprocess
import sys
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

ROOT = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".webmanifest": "application/manifest+json",
    }

    def end_headers(self):
        if "estudio" in self.path:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        ruta = Path(self.translate_path(self.path)).resolve()
        privadas = (ROOT / "borrar", ROOT / ".ocr", ROOT / "datos" / "fondo" / "originales-locales")
        if any(ruta.is_relative_to(p.resolve()) for p in privadas):
            self.send_error(404)
            return None
        return super().send_head()


def open_browser(url):
    try:
        if os.name == "nt":
            os.startfile(url)
        else:
            webbrowser.open(url)
    except OSError:
        print(f"Abre esta dirección en tu navegador: {url}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puerto", type=int, default=8765)
    parser.add_argument("--sin-abrir", action="store_true")
    args = parser.parse_args()
    if not (ROOT / "app" / "estudio-datos" / "indice.json").is_file():
        subprocess.run([sys.executable, "-B", str(ROOT / "herramientas" / "publicar_estudio.py")],
                       cwd=ROOT, check=True)
    path = f"http://127.0.0.1:{args.puerto}/app/estudio.html"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.puerto), partial(Handler, directory=str(ROOT)))
    except OSError:
        try:
            with urlopen(path, timeout=3) as response:
                same_app = b"./estudio.mjs" in response.read(4096)
        except (URLError, TimeoutError):
            same_app = False
        if not same_app:
            raise SystemExit(f"No se puede usar el puerto {args.puerto}. Indica otro con --puerto.")
        print(path, flush=True)
        if not args.sin_abrir:
            open_browser(path)
        return
    with server:
        print(path, flush=True)
        if not args.sin_abrir:
            open_browser(path)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
