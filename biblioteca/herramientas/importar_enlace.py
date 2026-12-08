"""Descarga una copia de un recurso público para la bandeja local."""
from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

MAX_ENLACE = 20 * 1024 * 1024
MIME = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "text/markdown": ".txt",
    "text/html": ".txt",
}


class TextoWeb(HTMLParser):
    OMITIR = {"script", "style", "noscript", "template", "svg", "nav", "form"}
    BLOQUES = {"p", "li", "tr", "article", "section", "div", "br", "pre",
               "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.partes = []
        self.ocultos = []
        self.titulo = ""
        self.en_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag in self.OMITIR:
            self.ocultos.append(tag)
        elif tag == "title":
            self.en_titulo = True
        elif not self.ocultos and tag in self.BLOQUES:
            self.partes.append("\n")
        elif not self.ocultos and tag in {"td", "th"}:
            self.partes.append(" | ")

    def handle_endtag(self, tag):
        if self.ocultos:
            if self.ocultos[-1] == tag:
                self.ocultos.pop()
        elif tag == "title":
            self.en_titulo = False
        elif tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_data(self, data):
        if self.ocultos:
            return
        if self.en_titulo:
            self.titulo += data
        else:
            self.partes.append(data)

    def texto(self):
        return "\n".join(" ".join(linea.split()) for linea in "".join(self.partes).splitlines()
                         if linea.strip())


def destino_publico(url):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 33 for c in url) or "\\" in url:
        raise ValueError("Introduce una URL HTTP o HTTPS válida.")
    p = urlsplit(url)
    if p.scheme not in {"http", "https"} or not p.hostname or p.username is not None:
        raise ValueError("Solo se admiten enlaces web públicos sin credenciales.")
    puerto = 443 if p.scheme == "https" else 80
    if p.port not in (None, puerto):
        raise ValueError("El enlace debe usar el puerto web estándar.")
    host = p.hostname.encode("idna").decode("ascii")
    respuestas = socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)
    direcciones = list(dict.fromkeys(fila[4][0] for fila in respuestas))
    if not direcciones or any(not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast
                             for ip in direcciones):
        raise ValueError("El enlace debe resolver a una dirección pública.")
    return p, host, puerto, direcciones


def conexion(p, host, puerto, direcciones):
    cls = http.client.HTTPSConnection if p.scheme == "https" else http.client.HTTPConnection
    con = cls(host, puerto, timeout=8)

    def abrir():
        ultimo = None
        for ip in direcciones:
            try:
                sock = socket.create_connection((ip, puerto), con.timeout)
                if p.scheme == "https":
                    try:
                        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
                    except Exception:
                        sock.close()
                        raise
                con.sock = sock
                return
            except OSError as error:
                ultimo = error
        raise ultimo

    con.connect = abrir
    return con


def descargar_enlace(url):
    for _ in range(5):
        p, host, puerto, direcciones = destino_publico(url)
        con = conexion(p, host, puerto, direcciones)
        ruta = quote(p.path or "/", safe="/%!*'();:@&=+$,~-._")
        if p.query:
            ruta += "?" + quote(p.query, safe="/%?&=+$,;:@!*'()~-._")
        try:
            con.request("GET", ruta, headers={"User-Agent": "Opofuente/1.0",
                        "Accept": "application/pdf,text/html,text/plain,text/markdown",
                        "Accept-Encoding": "identity"})
            with con.getresponse() as r:
                if r.status in {301, 302, 303, 307, 308} and r.getheader("Location"):
                    url = urljoin(url, r.getheader("Location"))
                    continue
                if r.status != 200:
                    raise ValueError(f"El sitio respondió HTTP {r.status}.")
                mime = r.headers.get_content_type()
                if mime not in MIME or r.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise ValueError("El enlace debe devolver un PDF, texto o una página HTML pública.")
                if r.length is not None and r.length > MAX_ENLACE:
                    raise ValueError("El enlace supera el límite de 20 MB.")
                datos = r.read(MAX_ENLACE + 1)
                charset = r.headers.get_content_charset() or "utf-8"
        finally:
            con.close()
        if not datos or len(datos) > MAX_ENLACE:
            raise ValueError("El enlace está vacío o supera el límite de 20 MB.")
        nombre = p.path.rsplit("/", 1)[-1].rsplit(".", 1)[0] or host
        if mime == "application/pdf" and not datos.startswith(b"%PDF-"):
            raise ValueError("El contenido recibido no es un PDF.")
        if mime != "application/pdf":
            try:
                texto = datos.decode(charset, errors="replace")
            except LookupError:
                texto = datos.decode("utf-8", errors="replace")
            if mime == "text/html":
                parser = TextoWeb()
                parser.feed(texto)
                nombre = parser.titulo.strip() or nombre
                texto = parser.texto()
            if not texto.strip():
                raise ValueError("No se encontró texto legible. Puedes subir una copia del recurso.")
            datos = texto.encode("utf-8")
        nombre = re.sub(r'[^\w .-]', "_", nombre).strip(" .")[:72] or "recurso"
        return nombre + MIME[mime], datos, p._replace(fragment="").geturl()
    raise ValueError("El enlace tiene demasiadas redirecciones.")
