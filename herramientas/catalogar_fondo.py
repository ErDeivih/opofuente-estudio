"""Cataloga los originales y enlaza el trabajo previo por tamaño y CRC32."""

from collections import Counter, defaultdict
from pathlib import Path
import ctypes
import hashlib
import re
import sys
import zipfile
import zlib

from publicar_estudio import D, ROOT, atomic_json, encode, load, normalize

sys.path.insert(0, str(ROOT / "biblioteca" / "herramientas"))
from archivo_fuentes import FUENTES_LOCALES, resolver_original

BRUTO = Path("E:/bruto")
BRUTO_RECOGIDO = FUENTES_LOCALES / "bruto"
FONDO = D / "fondo"
DESKTOP_DIRS = {"1. TAI_2026", "ANKI", "Apuntes TAI", "BLOQUE 1", "BLOQUE 2",
                "BLOQUE 3", "BLOQUE 4", "preguntas sueltas", "TEST", "TESTCSS"}
DESKTOP_FILES = re.compile(
    r"^(?:000 - TESTS|@viclomu|B_sol_|Image_20251020|Simulacro|Soluciones (?:Abril|simulacro)|"
    r"Subconsultas\.txt|Unidades\.informaci|terminal-cheatsheet|USB 80G PHY|Versiones Andorid|"
    r"JAVA-DE-UN-VISTAZO|EstudiaTAI)", re.I)
EXTENSIONS = {
    "documento": ".pdf .doc .docx .odt .rtf .txt .md .epub",
    "tabla": ".csv .tsv .xls .xlsx .ods",
    "presentacion": ".ppt .pptx .odp",
    "imagen": ".jpg .jpeg .png .webp .heic .tif .tiff .bmp .gif .svg",
    "video": ".mp4 .mov .mkv .avi .webm",
    "audio": ".ogg .opus .m4a .mp3 .wav",
    "mazo": ".apkg .colpkg",
    "archivo": ".zip .rar .7z .tar .gz",
    "web": ".html .htm .url",
    "datos": ".json .xml",
    "software": ".js .css .apk .exe .ova .vdi .iso .msi",
}
TYPE = {ext: kind for kind, values in EXTENSIONS.items() for ext in values.split()}
ROLE = [(re.compile(pattern), tag) for pattern, tag in [
    (r"\bplantilla\b|\bsoluciones?\b|\bsolucionari\w*\b|\bsol\b", "plantilla o solución"),
    (r"\bsupuestos?\b|\bcasos practicos?\b|\bcaso practico\b", "supuesto"),
    (r"\btest\w*\b|\bexamen\w*\b|\bsimulacro\w*\b|\bcuestionario\w*\b|\bpreguntas?\b|\bejer\b", "cuestionario"),
    (r"\bglosario\w*\b|\bcomandos?\b|\bcheat\s*sheet\b|\bchuleta\w*\b", "referencia"),
    (r"\bresumen\w*\b|\besquema\w*\b|\bmapas? mentales?\b", "resumen o esquema"),
    (r"\btema\s*\d|\btemario\b|\bapuntes\b", "temario"),
]]


def desktop_path():
    path = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, path) != 0:
        raise OSError("No se pudo resolver la ubicación del Escritorio.")
    return Path(path.value)


def identify(name):
    path = Path(name)
    text = normalize(path.stem.replace("_", " "))
    role = next((tag for regex, tag in ROLE if regex.search(text)), None)
    if role is None and path.parent.name:
        role = next((tag for regex, tag in ROLE if regex.search(normalize(path.parent.name))), None)
    return TYPE.get(path.suffix.lower(), "otro"), role or "por clasificar"


def stream_crc(path):
    crc = 0
    with path.open("rb") as fp:
        while data := fp.read(1024 * 1024):
            crc = zlib.crc32(data, crc)
    return crc


def make_key(size, crc):
    return f"{size:x}-{crc:08x}" if crc is not None and size else None


def collect_loose(path, origin, cache, errors, name=None):
    name = name or path.name
    kind, role = identify(name)
    try:
        stat = path.stat()
        saved = cache.get(str(path), {})
        crc = None
        if kind not in {"otro", "software", "video", "archivo"} and stat.st_size <= 160 * 1024 * 1024:
            if saved.get("modified") == stat.st_mtime_ns and saved.get("size") == stat.st_size:
                crc = saved["crc"]
            else:
                crc = stream_crc(path)
                cache[str(path)] = {"modified": stat.st_mtime_ns, "size": stat.st_size, "crc": crc}
    except OSError as exc:
        errors.append({"path": str(path), "error": str(exc)})
        return None
    return {"origin": origin, "path": str(path), "name": name, "size": stat.st_size,
            "identity": make_key(stat.st_size, crc), "type": kind, "role_hint": role}


def zip_contents(path):
    rows = []
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            kind, role = identify(info.filename)
            rows.append({"origin": "drive", "path": str(path), "name": info.filename,
                         "member_offset": info.header_offset, "identity": make_key(info.file_size, info.CRC),
                         "size": info.file_size, "type": kind, "role_hint": role})
    return rows


def discover_chats(errors):
    chats = {}
    for base in (BRUTO_RECOGIDO, BRUTO):
        for main in base.rglob("messages.html"):
            folder = main.parent
            if (folder / "photos").is_dir() or (folder / "files").is_dir():
                chats[folder.relative_to(base)] = folder
    if not chats:
        errors.append({"path": str(BRUTO), "error": "No se encontraron exportaciones HTML de Telegram."})
    return [chats[k] for k in sorted(chats)]


def zips_bruto():
    zips = {p.name: p for base in (BRUTO_RECOGIDO, BRUTO) for p in base.glob("*.zip")}
    return [zips[nombre] for nombre in sorted(zips)]


def desktop_sources(desktop):
    for path in desktop.iterdir():
        if path.is_dir() and path.name in DESKTOP_DIRS:
            yield from (p for p in path.rglob("*") if p.is_file() and not p.name.startswith("~$"))
        elif path.is_file() and DESKTOP_FILES.match(path.name):
            yield path


def text_evidence(path):
    candidates = []
    if path.parent == D / "bruto-docs":
        candidates.append(D / "bruto-texto" / (path.stem + ".txt"))
    if path.parent == D / "c_all":
        candidates.extend([path.with_name(path.name + ".txt"), D / "estudio-c1-ocr" / (path.name + ".txt")])
    if path.suffix.lower() in {".txt", ".md"}:
        candidates.append(path)
    return [str(p) for p in candidates if p.is_file() and p.stat().st_size > 150]


def main():
    cache_path = FONDO / "crc-cache.json"
    cache = load(cache_path) if cache_path.exists() else {}
    errors = []
    items = []
    archive_groups = defaultdict(list)
    for archive in zips_bruto():
        try:
            children = zip_contents(archive)
            items.extend(children)
            inventory = sorted((row["name"], row["identity"] or "", row["size"]) for row in children)
            archive_groups[hashlib.sha256(encode(inventory)).hexdigest()].append(archive.name)
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append({"path": str(archive), "error": str(exc)})
    chats = discover_chats(errors)
    for index, chat in enumerate(chats, 1):
        origin = f"telegram-{index}"
        local = [*sorted(chat.glob("messages*.html"))]
        for name in ("files", "photos", "images", "video_files", "voice_messages", "stickers", "round_video_messages"):
            local.extend(p for p in (chat / name).rglob("*") if p.is_file())
        items.extend(collect_loose(p, origin, cache, errors, p.relative_to(chat).as_posix()) for p in local)
    desktop = desktop_path()
    items.extend(collect_loose(path, "escritorio", cache, errors, path.relative_to(desktop).as_posix())
                 for path in desktop_sources(desktop))
    items = [row for row in items if row is not None]

    previous = defaultdict(list)
    imported = [D / "bruto", D / "bruto-docs", D / "c_all", D / "cyl", D / "anki-apkg", ROOT / "entrada"]
    for folder in imported:
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or not TYPE.get(path.suffix.lower()) in {"documento", "mazo", "imagen", "tabla", "presentacion"}:
                continue
            row = collect_loose(path, "proyecto", cache, errors)
            if row and row["identity"]:
                previous[row["identity"]].append({"path": row["path"], "text": text_evidence(path)})

    groups = defaultdict(list)
    for index, row in enumerate(items):
        identity = row["identity"]
        if identity:
            groups[identity].append(index)
    queue = []
    for identity, offsets in groups.items():
        first = min((items[i] for i in offsets), key=lambda row: (
            row["origin"] != "escritorio", row["origin"] == "drive", row["origin"], row["name"]))
        old = previous.get(identity, [])
        if first["type"] in {"documento", "imagen", "mazo", "tabla", "presentacion"}:
            queue.append({"id": identity, "type": first["type"], "role_hint": first["role_hint"],
                          "read_from": first, "occurrences": offsets, "existing": old,
                          "state": "texto localizado" if any(p["text"] for p in old) else
                                   "copia localizada" if old else "pendiente"})
    queue.sort(key=lambda row: (row["state"] == "texto localizado", row["type"] != "documento", row["id"]))
    summary = {"archives": sum(map(len, archive_groups.values())),
               "matching_archive_manifests": [names for names in archive_groups.values() if len(names) > 1],
               "chats": [{"id": f"telegram-{i}", "path": str(p), "html_pages": len(list(p.glob("messages*.html")))}
                         for i, p in enumerate(chats, 1)],
               "entries": len(items), "by_origin": dict(Counter(p["origin"] for p in items)),
               "by_type": dict(Counter(p["type"] for p in items)),
               "initial_queue": dict(Counter(q["state"] for q in queue)),
               "crc_groups_across_origins": sum(len({items[i]["origin"] for i in ids}) > 1 for ids in groups.values()),
               "without_crc": sum(not row["identity"] for row in items), "errors": errors}
    atomic_json(FONDO / "catalogo.json", encode(items))
    atomic_json(FONDO / "cola.json", encode(queue))
    atomic_json(FONDO / "crc-cache.json", encode(cache))
    atomic_json(ROOT / "informes" / "fondo-inventario.json", encode(summary))
    print(f"{summary['archives']} ZIP · {len(chats)} chats · {len(items)} entradas · {len(queue)} recursos en cola")
    print(summary["initial_queue"])


if __name__ == "__main__":
    main()
