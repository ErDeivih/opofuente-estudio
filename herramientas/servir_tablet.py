"""Sirve la edición publicada por Tailscale o mediante la conexión privada de la APK."""

import argparse
from hashlib import file_digest
from functools import lru_cache
import hmac
import ipaddress
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
import shutil
import socket
import ssl
import sys
from threading import Thread
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile


PACKAGE = Path(__file__).resolve().parents[1] / "publicacion" / "opofuente-estudio.zip"
PAIRING = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Opofuente" / "tablet"
LAN_PORT = 8767
HOME_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in ("192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8"))


def private_address(host):
    address = ipaddress.ip_address(host)
    return any(address in network for network in HOME_NETWORKS)


@lru_cache(maxsize=3)
def edition_sha(version):
    with PACKAGE.open("rb") as content:
        stat = os.fstat(content.fileno())
        if (stat.st_mtime_ns, stat.st_size) != version:
            return None
        return file_digest(content, "sha256").hexdigest()


class PublishedFiles(BaseHTTPRequestHandler):
    def log_message(self, message, *args):
        if sys.stderr is not None:
            super().log_message(message, *args)

    def serve(self, body):
        name = unquote(urlsplit(self.path).path).lstrip("/") or "estudio.html"
        try:
            with ZipFile(PACKAGE) as package:
                try:
                    info = package.getinfo(name)
                except KeyError:
                    self.send_error(404)
                    return
                mime = "text/javascript" if name.endswith(".mjs") else guess_type(name)[0]
                self.send_response(200)
                self.send_header("Content-Type", mime or "application/octet-stream")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(info.file_size))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                if body:
                    with package.open(info) as content:
                        shutil.copyfileobj(content, self.wfile)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
            pass
        except FileNotFoundError:
            self.send_error(503, "La edición se está preparando")

    def do_GET(self):
        self.serve(True)

    def do_HEAD(self):
        self.serve(False)


class TabletFiles(PublishedFiles):
    def serve(self, body):
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        expected = f"Bearer {self.server.tablet_token}".encode("ascii")
        if not private_address(self.client_address[0]) or not hmac.compare_digest(supplied, expected):
            self.send_error(403)
            return
        path = urlsplit(self.path).path
        if path == "/biblioteca-completa.zip":
            try:
                with PACKAGE.open("rb") as package:
                    stat = os.fstat(package.fileno())
                    digest = edition_sha((stat.st_mtime_ns, stat.st_size))
                    if not digest:
                        self.send_error(503)
                        return
                    tag = f'"{digest}"'
                    unchanged = self.headers.get("If-None-Match") == tag
                    self.send_response(304 if unchanged else 200)
                    self.send_header("ETag", tag)
                    self.send_header("Cache-Control", "no-store")
                    if not unchanged:
                        self.send_header("Content-Type", "application/zip")
                        self.send_header("Content-Length", str(stat.st_size))
                    self.end_headers()
                    if body and not unchanged:
                        shutil.copyfileobj(package, self.wfile, length=262144)
            except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
                pass
            except FileNotFoundError:
                self.send_error(503)
            return
        if path == "/conexion-tablet.json":
            content = json.dumps({"connected": PACKAGE.is_file()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if body:
                self.wfile.write(content)
            return
        super().serve(body)


class TabletServer(ThreadingHTTPServer):
    def process_request_thread(self, request, address):
        connection = request
        try:
            request.settimeout(8)
            connection = self.tls.wrap_socket(request, server_side=True)
        except (OSError, ValueError):
            self.shutdown_request(request)
            return
        super().process_request_thread(connection, address)


def announce(discovery):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("0.0.0.0", LAN_PORT))
        while True:
            request, address = receiver.recvfrom(128)
            if private_address(address[0]) and hmac.compare_digest(request, discovery):
                receiver.sendto(discovery, address)


def serve_lan():
    config = json.loads((PAIRING / "conexion.json").read_text(encoding="utf-8"))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(PAIRING / "servidor.pem", PAIRING / "clave.pem")
    with TabletServer(("0.0.0.0", LAN_PORT), TabletFiles) as server:
        server.tablet_token = config["token"]
        server.tls = tls
        Thread(target=announce, args=(config["discovery"].encode("ascii"),), daemon=True).start()
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wifi", action="store_true", help="Activa el servidor privado de la APK.")
    if parser.parse_args().wifi:
        serve_lan()
    else:
        with ThreadingHTTPServer(("127.0.0.1", 8766), PublishedFiles) as server:
            server.serve_forever()
