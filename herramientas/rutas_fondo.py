"""Localización del proyecto externo de escaneo de ADAMS."""

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def ruta_escaneo():
    if configured := os.environ.get("OPOFUENTE_ESCANEO_LIBROS"):
        return Path(configured).expanduser().resolve()
    sibling = ROOT.parent / "escaneo-libros"
    legacy = ROOT.parent.parent / "Armadanzas" / "escaneo-libros"
    return sibling if sibling.is_dir() or not legacy.is_dir() else legacy
