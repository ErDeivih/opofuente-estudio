"""Comprueba la conexión al PC y la biblioteca local en el WebView de una APK de prueba."""

import argparse
import os
from pathlib import Path
import subprocess

from playwright.sync_api import expect, sync_playwright


PACKAGE = "es.opofuente.tablet"


def verify(adb, serial, output):
    command = [str(adb), "-s", serial]

    def device(*args):
        return subprocess.check_output([*command, *args], timeout=20)

    def launch():
        device("shell", "am", "start", "-W", "-n", f"{PACKAGE}/.MainActivity")
        pid = device("shell", "pidof", PACKAGE).decode().strip()
        return device("forward", "tcp:0", f"localabstract:webview_devtools_remote_{pid}").decode().strip()

    def picture(name):
        if output:
            (output / name).write_bytes(device("exec-out", "screencap", "-p"))

    with sync_playwright() as pw:
        port = launch()
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", no_defaults=True, timeout=15000)
        page = browser.contexts[0].pages[0]
        try:
            expect(page.get_by_role("heading", name="Estudio", exact=True)).to_be_visible(timeout=20000)
            page.get_by_role("button", name="Biblioteca sin conexión", exact=True).click()
            expect(page.locator("#library-status")).to_contain_text("Biblioteca completa disponible sin conexión", timeout=90000)
            picture("android-biblioteca-completa.png")

        finally:
            browser.close()
            device("forward", "--remove", f"tcp:{port}")

        airplane = device("shell", "settings", "get", "global", "airplane_mode_on").strip() == b"1"
        try:
            device("shell", "cmd", "connectivity", "airplane-mode", "enable")
            device("shell", "am", "force-stop", PACKAGE)
            port = launch()
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", no_defaults=True, timeout=15000)
            page = browser.contexts[0].pages[0]
            try:
                expect(page.get_by_role("heading", name="Estudio", exact=True)).to_be_visible(timeout=20000)
                page.locator('[data-view="library"]').click()
                page.locator('[data-pdf="b1-t01"]:not([data-reading]):not([data-quick])').click()
                viewer = page.locator("dialog study-pdf")
                expect(viewer.locator("canvas").first).to_be_visible(timeout=20000)
                expect(viewer.locator(".pdf-controls:visible")).to_have_count(1)
                paper = viewer.locator(".pdf-paper")
                paper.hover()
                page.mouse.wheel(0, 900)
                expect(viewer).to_have_attribute("data-controls-hidden", "")
                picture("android-pdf-sin-barra.png")
                paper.click(position={"x": 40, "y": 45})
                expect(viewer).not_to_have_attribute("data-controls-hidden", "")
                viewer.get_by_role("button", name="Cerrar PDF").click()
                page.locator('[data-view="cases"]').click()
                expect(page.locator('#case-results [data-case]').first).to_contain_text("Supuesto 1")
                page.locator("#cases-written").click()
                expect(page.locator('#case-results [data-case]').first).to_contain_text("ejercicios")

            finally:
                browser.close()
                device("forward", "--remove", f"tcp:{port}")
        finally:
            if not airplane:
                device("shell", "cmd", "connectivity", "airplane-mode", "disable")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--adb", type=Path, default=Path(os.environ["LOCALAPPDATA"]) / "Android/platform-tools/adb.exe")
    cli.add_argument("--serial", required=True)
    cli.add_argument("--capturas", type=Path)
    args = cli.parse_args()
    if args.capturas:
        args.capturas.mkdir(parents=True, exist_ok=True)
    verify(args.adb, args.serial, args.capturas)
    print("APK comprobada en modo avión: biblioteca completa, visor de una barra y supuestos numerados.")
