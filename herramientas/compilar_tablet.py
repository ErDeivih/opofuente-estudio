"""Prepara una APK firmada para el PC y la tablet del propietario."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from empaquetar_estudio import ASSETS
from servir_tablet import PACKAGE, PAIRING, private_address


ROOT = Path(__file__).resolve().parents[1]
APK = ROOT / "publicacion" / "opofuente-tablet.apk"


def prepare_pairing():
    PAIRING.mkdir(parents=True, exist_ok=True)
    config = PAIRING / "conexion.json"
    cert = PAIRING / "servidor.pem"
    key = PAIRING / "clave.pem"
    if not any(path.exists() for path in (config, cert, key)):
        secret = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Opofuente en casa")])
        now = datetime.now(timezone.utc)
        certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(secret.public_key())
                       .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
                       .not_valid_after(now + timedelta(days=3650)).sign(secret, hashes.SHA256()))
        key.write_bytes(secret.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                             serialization.NoEncryption()))
        cert.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        config.write_text(json.dumps({"token": secrets.token_urlsafe(32), "discovery": secrets.token_hex(16)}),
                          encoding="utf-8")
    return json.loads(config.read_text(encoding="utf-8"))


def build(host, verify_webview=False):
    config = {**prepare_pairing(), "host": host}
    sdk = Path(os.environ["ANDROID_HOME"])
    jdk = Path(os.environ["JAVA_HOME"])
    build_tools = sdk / "build-tools" / "35.0.0"
    android_jar = sdk / "platforms" / "android-35" / "android.jar"

    def run(*command):
        subprocess.run([str(part) for part in command], check=True)

    signing_key = PAIRING / "tablet.p12"
    password = PAIRING / "firma.txt"
    if not signing_key.exists():
        if not password.exists():
            password.write_text(secrets.token_hex(24), encoding="ascii")
        run(jdk / "bin/keytool.exe", "-genkeypair", "-keystore", signing_key, "-storetype", "PKCS12",
            "-storepass:file", password, "-alias", "opofuente", "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000", "-dname", "CN=Opofuente Tablet")

    with TemporaryDirectory(prefix="opofuente-apk-") as temporary:
        stage = Path(temporary)
        web = stage / "assets" / "web"
        web.mkdir(parents=True)
        (web.parent / "conexion.json").write_text(json.dumps(config), encoding="utf-8")
        shutil.copy(PAIRING / "servidor.pem", web.parent)
        with ZipFile(PACKAGE) as edition:
            for name in (*ASSETS, "estudio-datos/indice.json"):
                target = web / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(edition.read(name))
        icon = stage / "res/mipmap-xxhdpi/ic_launcher.png"
        icon.parent.mkdir(parents=True)
        shutil.copy(web / "estudio-icon-192.png", icon)
        manifest = ROOT / "android" / "AndroidManifest.xml"
        source = ROOT / "android" / "MainActivity.java"
        if verify_webview:
            manifest = stage / "AndroidManifest.xml"
            manifest.write_text((ROOT / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
                                .replace('android:allowBackup="false"', 'android:allowBackup="false" android:debuggable="true"'),
                                encoding="utf-8")
        run(build_tools / "aapt2.exe", "compile", "--dir", stage / "res", "-o", stage / "res.zip")
        resources = stage / "resources.apk"
        run(build_tools / "aapt2.exe", "link", "-o", resources, "-I", android_jar,
            "--manifest", manifest, "-A", web.parent, stage / "res.zip")
        classes = stage / "classes"
        classes.mkdir()
        run(jdk / "bin/javac.exe", "--release", "8", "-encoding", "UTF-8", "-cp", android_jar, "-d", classes, source)
        run(build_tools / "d8.bat", "--lib", android_jar, "--min-api", "26", "--output", stage,
            *sorted(classes.rglob("*.class")))
        unsigned = stage / "unsigned.apk"
        with ZipFile(resources) as archive, ZipFile(unsigned, "w") as output:
            for entry in archive.infolist():
                output.writestr(entry.filename, archive.read(entry), compress_type=entry.compress_type)
            output.write(stage / "classes.dex", "classes.dex")
        aligned = stage / "aligned.apk"
        run(build_tools / "zipalign.exe", "-f", "4", unsigned, aligned)
        target = stage / "signed.apk"
        run(build_tools / "apksigner.bat", "sign", "--ks", signing_key, "--ks-pass", f"file:{password}",
            "--out", target, aligned)
        run(build_tools / "apksigner.bat", "verify", target)
        shutil.copy(target, APK)
    print(APK)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", help="IP privada actual del PC. Se usa junto al descubrimiento automático.")
    parser.add_argument("--configurar", action="store_true", help="Prepara la conexión Wi-Fi sin compilar la APK.")
    parser.add_argument("--verificar-webview", action="store_true", help="Genera una compilación con depuración para pruebas USB.")
    args = parser.parse_args()
    if args.configurar:
        prepare_pairing()
    else:
        if not args.host or not private_address(args.host):
            parser.error("Indica la dirección privada del PC con --host.")
        build(args.host, args.verificar_webview)
