"""La APK solo sirve a su WebView los ficheros que casan con la lista blanca de MainActivity."""

from pathlib import Path
import re

from empaquetar_estudio import ASSETS

JAVA = Path(__file__).resolve().parents[1] / "android" / "MainActivity.java"


def test_every_packaged_web_asset_is_served_by_the_apk():
    fuente = JAVA.read_text(encoding="utf-8")
    patron = re.search(r'resource\.matches\("(\(\?:estudio[^"]+)"\)', fuente).group(1).replace("\\\\", "\\")
    sin_servir = [name for name in ASSETS if not name.startswith("vendor/") and not re.fullmatch(patron, name)]
    assert sin_servir == []
