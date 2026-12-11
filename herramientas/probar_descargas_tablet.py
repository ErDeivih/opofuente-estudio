"""Prueba en Edge las descargas, el visor, la corrección y el borrado en modo avión."""

import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urljoin

from playwright.sync_api import expect, sync_playwright

from servir_tablet import PublishedFiles


class TestServer(PublishedFiles):
    unavailable = set()

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path.split("?", 1)[0] in self.unavailable:
            self.send_error(503)
            return
        super().do_GET()


def open_downloads(page):
    expect(page.locator("main h1").first).to_be_visible(timeout=20000)
    page.get_by_role("button", name="Descargas", exact=True).first.click()
    expect(page.get_by_role("heading", name="Descargas", exact=True)).to_be_visible()


def tab(page, kind):
    section = "caso" if kind == "escrito" else kind
    page.locator(f'[data-download-tab="{section}"]').click()
    if section == "caso":
        page.locator("#download-kind").select_option(kind)


def save(page, pack_id, kind, query=""):
    page.locator("#show-catalog").click()
    tab(page, kind)
    page.locator("#download-query").fill(query)
    before = page.locator(f'#download-results [data-pack-card="{pack_id}"]')
    before.locator('[data-pack-action="download"]').click()
    expect(before.get_by_text("Listo sin conexión")).to_be_visible(timeout=30000)
    return before


def gestures(page, context):
    viewer = page.locator("#question-pdf study-pdf")
    viewport = viewer.locator(".pdf-paper")
    start = viewer.get_attribute("data-start")
    expect(viewer.locator(f'canvas[aria-label="Página {start}"]')).to_be_visible(timeout=20000)
    bounds = viewport.bounding_box()
    page.mouse.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2)
    page.mouse.wheel(0, 900)
    expect(viewer).not_to_have_attribute("data-current-page", start)
    expect(viewer).to_have_attribute("data-controls-hidden", "")
    bounds = viewport.bounding_box()
    zoom = viewer.evaluate("node => node.zoom")
    position = viewer.evaluate("node => { const p=node.paper; return node.anchorAt(p.clientWidth/2,80); }")
    cdp = context.new_cdp_session(page)
    center_x = int(bounds["x"] + bounds["width"] / 2)
    center_y = int(bounds["y"] + 80)
    def touch(stage, spacing):
        points = [] if stage == "touchEnd" else [{"x": center_x - spacing, "y": center_y, "id": 1},
                                                        {"x": center_x + spacing, "y": center_y, "id": 2}]
        cdp.send("Input.dispatchTouchEvent", {"type": stage, "touchPoints": points})
    touch("touchStart", 50)
    for spacing in (60, 75, 90):
        touch("touchMove", spacing)
    touch("touchEnd", 0)
    assert viewer.evaluate("node => node.zoom") > zoom * 1.5
    anchor = viewer.evaluate("node => { const p=node.paper; return node.anchorAt(p.clientWidth/2,80); }")
    assert position["page"] == anchor["page"] and abs(position["fraction"] - anchor["fraction"]) < .1, (position, anchor)
    assert page.evaluate("visualViewport.scale") == 1
    page.mouse.click(center_x, center_y)
    expect(viewer).not_to_have_attribute("data-controls-hidden", "")
    viewer.locator(".pdf-menu summary").click()
    viewer.get_by_role("button", name="Ajustar página").click()
    assert viewer.evaluate("node => node.zoom") <= 1
    expect(viewer).to_have_attribute("data-current-page", str(anchor["page"]))
    assert viewer.evaluate("node => node.anchorAt(0, 0).fraction") < .02
    assert viewer.locator("canvas").count() < 7


def run(browser, url, output):
    context = browser.new_context(viewport={"width": 1024, "height": 768}, has_touch=True, reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    manifest = context.request.get(urljoin(url, "estudio-datos/indice.json")).json()
    theme_pack = next(pack for pack in manifest["downloads"] if pack["id"] == "tema-b1-t01")
    theme_count = theme_pack["count"]
    rows = context.request.get(urljoin(url, f'estudio-datos/{theme_pack["file"]}')).json()["rows"]
    question = rows[0]
    assert any(q.get("collectionAuthor") == "haddouche" for q in rows)
    page.goto(url)
    open_downloads(page)
    page.locator("#show-saved").click()
    expect(page.get_by_text("Aún no tienes descargas.")).to_be_visible()
    topic = save(page, "tema-b1-t01", "tema", "constitución")
    expect(topic.get_by_text(f"{theme_count} preguntas", exact=False)).to_be_visible()
    save(page, "bloque-b2", "bloque")
    save(page, "caso-sup4-supuesto-06", "caso", "recuperar el servicio")
    save(page, "escrito-csic-ciencia-datos-2026-buque", "escrito", "oceanográficos")
    context.set_offline(True)
    page.reload()
    open_downloads(page)
    expect(page.locator("#download-catalog")).to_be_hidden()
    expect(page.locator("#download-saved .download-row")).to_have_count(1)
    topic = page.locator('#download-saved [data-pack-card="tema-b1-t01"]')
    if output:
        page.screenshot(path=str(output / "descargas-tablet.png"))
    topic.locator('[data-pack-action="read"]').click()
    expect(page.locator("dialog study-pdf canvas").first).to_be_visible(timeout=20000)
    page.locator("dialog [data-next]").click()
    expect(page.locator('dialog input[type="number"]')).to_have_value("2")
    page.locator("dialog [data-close]").click()
    topic.locator('[data-pack-action="open"]').click()
    expect(page.locator(".session-position")).to_have_text(f"1 / {theme_count}")
    page.locator(f'[data-choice="{(question["c"] + 1) % len(question["o"])}"]').click()
    expect(page.locator(".answer-key-idea")).to_be_visible()
    if not page.locator("#question-pdf").is_visible():
        page.locator("#answer-pdf").click()
    expect(page.locator("#question-pdf canvas").first).to_be_visible(timeout=20000)
    left = page.locator("#question-flow").bounding_box()
    right = page.locator("#question-pdf").bounding_box()
    assert left["x"] < right["x"] and right["width"] > left["width"]
    if output:
        page.screenshot(path=str(output / "correccion-sin-red-tablet.png"))
    gestures(page, context)
    page.locator("#question-pdf .pdf-menu summary").click()
    page.locator("#question-pdf [data-text-mode]").click()
    expect(page.locator("#question-pdf .pdf-reflow")).to_be_visible()
    page.locator("#question-pdf .pdf-menu summary").click()
    page.locator("#question-pdf [data-text-mode]").click()
    expect(page.locator("#question-pdf canvas").first).to_be_visible(timeout=20000)
    page.locator("#next").click()
    expect(page.locator(".session-position")).to_have_text(f"2 / {theme_count}")
    page.reload()
    expect(page.locator("#resume-practice")).to_contain_text("pregunta 2")
    page.locator("#resume-practice").click()
    expect(page.locator(".session-position")).to_have_text(f"2 / {theme_count}")
    open_downloads(page)
    tab(page, "tema")
    page.locator("#show-saved").click()
    topic.locator('[data-pack-action="short"]').click()
    expect(page.locator(".session-position")).to_have_text("1 / 15")
    open_downloads(page)
    expect(topic.locator('[data-pack-action="open"]')).to_contain_text("2")
    for _ in range(2):
        topic.get_by_text("Gestionar", exact=True).click()
        topic.locator('[data-pack-action="missed"]').click()
        expect(page.locator(".session-position")).to_have_text("1 / 1")
        page.locator(f'[data-choice="{question["c"]}"]').click()
        expect(page.locator(".answer-key-idea")).to_be_visible()
        expect(page.locator("#next")).to_be_visible()
        open_downloads(page)
    expect(topic.locator('[data-pack-action="missed"]')).to_have_count(0)
    tab(page, "bloque")
    pack = page.locator('[data-pack-card="bloque-b2"]')
    pack.locator('[data-pack-action="open"]').click()
    expect(page.locator(".session-position")).not_to_have_text("1 / 15")
    expect(page.locator('[data-choice="0"]')).to_be_visible()
    open_downloads(page)
    tab(page, "caso")
    page.locator('[data-pack-card="caso-sup4-supuesto-06"] [data-pack-action="open"]').click()
    expect(page.locator(".case-guide")).to_contain_text("diferencial")
    page.locator("#start-case").click()
    expect(page.locator(".session-position")).to_have_text("1 / 36")
    page.locator("#show-case-context").click()
    expect(page.locator("#case-inline")).to_have_attribute("open", "")
    expect(page.locator("#question-flow")).to_contain_text("Cómo plantear el supuesto")
    page.locator('[data-choice="0"]').click()
    page.locator("#next").click()
    page.locator("#exit-case").click()
    expect(page.get_by_role("heading", name="Descargas", exact=True)).to_be_visible()
    page.locator('[data-pack-card="caso-sup4-supuesto-06"] [data-pack-action="open"]').click()
    page.locator("#start-case").click()
    expect(page.locator(".session-position")).to_have_text("2 / 36")
    open_downloads(page)
    tab(page, "escrito")
    page.locator('[data-pack-card="escrito-csic-ciencia-datos-2026-buque"] [data-pack-action="open"]').click()
    page.locator(".case-solution summary").first.click()
    expect(page.locator(".case-solution[open] .reading").first).to_be_visible()
    open_downloads(page)
    tab(page, "tema")
    topic.get_by_text("Gestionar", exact=True).click()
    topic.locator('[data-pack-action="delete"]').click()
    expect(topic).to_have_count(0)
    remaining = page.evaluate('''async () => (await (await caches.open("opofuente-descargas-v1")).keys()).map(item => item.url)''')
    assert not any("b1-t01" in path for path in remaining)
    assert page.evaluate('''() => Boolean(JSON.parse(localStorage.getItem("opofuente-practicas-descargables-v1"))["tema-b1-t01"])''')
    expect(page.locator("#download-saved .download-row")).to_have_count(0)
    tab(page, "bloque")
    expect(page.locator("#download-saved .download-row")).to_have_count(1)
    assert not errors, errors
    context.close()


def interrupted(browser, url):
    context = browser.new_context()
    page = context.new_page()
    page.goto(url)
    open_downloads(page)
    page.locator("#show-saved").click()
    expect(page.get_by_text("Aún no tienes descargas.")).to_be_visible()
    TestServer.unavailable.add("/biblioteca/pdf/lecturas/b1-t01.pdf")
    try:
        page.locator("#show-catalog").click()
        page.locator("#download-query").fill("constitución")
        pack = page.locator('[data-pack-card="tema-b1-t01"]')
        pack.locator('[data-pack-action="download"]').click()
        expect(pack.locator(".pack-feedback")).to_contain_text("No se pudo guardar todo el material")
        expect(page.locator("#download-saved .download-row")).to_have_count(0)
        assert page.evaluate('''async () => (await (await caches.open("opofuente-descargas-v1")).keys()).length''') == 0
    finally:
        TestServer.unavailable.clear()
    save(page, "tema-b1-t01", "tema", "constitución")
    context.close()


def leave_exam(browser, url):
    page = browser.new_page(viewport={"width": 1100, "height": 680})
    page.goto(url)
    expect(page.get_by_role("heading", name="Estudio", exact=True)).to_be_visible()
    page.locator('[data-view="exam"]').click()
    page.locator('#exam-form select[name="count"]').select_option("15")
    page.get_by_role("button", name="Iniciar simulacro").click()
    page.locator('[data-choice="0"]').click()
    page.locator("#next").click()
    expect(page.locator(".session-position")).to_contain_text("2 / 15")
    page.locator("#exit-exam").click()
    expect(page.locator("#resume-exam")).to_be_visible()
    page.reload()
    page.locator("#resume-exam").click()
    expect(page.locator(".session-position")).to_contain_text("2 / 15")
    expect(page.locator('[data-index="0"]')).to_have_attribute("data-answered", "true")
    expect(page.locator("#answer-pdf")).to_have_count(0)
    page.close()


def repository_case(browser, url):
    context = browser.new_context(viewport={"width": 1100, "height": 680}, has_touch=True)
    page = context.new_page()
    page.goto(url)
    open_downloads(page)
    case_id = "caso-telegram-tai-2026-caso-01-enunciado"
    save(page, case_id, "caso", "diseño relacional y desarrollo sql")
    context.set_offline(True)
    page.reload()
    open_downloads(page)
    tab(page, "caso")
    selector = f'#download-saved [data-pack-card="{case_id}"] [data-pack-action="open"]'
    page.locator(selector).click()
    expect(page.locator("main h1")).to_contain_text("Diseño relacional y desarrollo SQL")
    expect(page.locator("#case-edition")).to_have_count(0)
    page.locator("#start-case").click()
    expect(page.locator(".session-position")).to_have_text("1 / 20")
    page.locator("#answer-pdf").click()
    expect(page.locator("#question-pdf canvas").first).to_be_visible(timeout=20000)
    page.locator('[data-choice="0"]').click()
    expect(page.locator(".answer-key-idea")).to_contain_text("optimiza")
    page.locator("#next").click()
    page.locator("#exit-case").click()
    page.locator(selector).click()
    expect(page.locator("#start-case")).to_have_text("Continuar · pregunta 2")
    context.close()


def guided_study(browser, url, output):
    context = browser.new_context(viewport={"width": 1097, "height": 650}, has_touch=True, reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator("main h1")).to_have_text("Estudio", timeout=20000)
    page.locator('[data-view="library"]').click()
    page.locator('[data-pdf-block="2"]').click()
    expect(page.locator(".pdf-block-heading")).to_contain_text("Desarrollo")
    assert len(page.locator(".pdf-rows").evaluate("node => getComputedStyle(node).gridTemplateColumns.split(' ')")) >= 3
    if output:
        page.screenshot(path=str(output / "temario-por-bloques.png"))
    page.locator('[data-practice="b3-t03"]').click()
    page.get_by_role("button", name="15 nuevas", exact=True).click()
    expect(page.locator(".session-position")).to_have_text("1 / 15")
    stem = page.locator(".question-title").inner_text()
    expect(page.locator("#question-pdf")).to_be_hidden()
    page.locator("#answer-pdf").click()
    viewer = page.locator("#question-pdf study-pdf")
    expect(viewer.locator("canvas").first).to_be_visible(timeout=20000)
    viewer.locator(".pdf-menu summary").tap()
    expect(viewer.locator(".pdf-menu")).to_have_attribute("open", "")
    viewer.locator(".pdf-paper").tap(position={"x": 40, "y": 170})
    expect(viewer.locator(".pdf-menu")).not_to_have_attribute("open", "")
    expect(viewer).not_to_have_attribute("data-controls-hidden", "")
    viewer.locator(".pdf-menu summary").tap()
    page.locator(".question-title").tap()
    expect(viewer.locator(".pdf-menu")).not_to_have_attribute("open", "")
    if output:
        page.screenshot(path=str(output / "consulta-antes-de-responder.png"))
    page.locator('[data-choice="0"]').click()
    expect(page.locator("#feedback-title")).to_be_visible()
    expect(viewer).to_be_visible()
    page.locator("#next").click()
    expect(page.locator("#question-pdf")).to_be_hidden()
    page.locator('[data-view="home"]').click()
    page.locator("#resume-practice").click()
    expect(page.locator(".session-position")).to_have_text("2 / 15")
    page.locator('[data-view="library"]').click()
    page.locator('[data-practice="b3-t03"]').click()
    page.get_by_role("button", name="15 nuevas", exact=True).click()
    expect(page.locator(".question-title")).not_to_have_text(stem)
    page.locator('[data-view="study"]').click()
    expect(page.locator("#bank-coverage")).to_contain_text("con apartado enlazado", timeout=15000)
    page.locator('[data-view="priorities"]').click()
    page.locator("#priority-sort").select_option("changes")
    expect(page.locator(".program-change")).to_have_count(6)
    page.locator('[data-roadmap-track="desarrollo"]').click()
    expect(page.locator("#case-track")).to_have_value("desarrollo")
    page.locator("#cases-written").click()
    written = page.locator("[data-case]").first
    identifier = written.get_attribute("data-case")
    written.click()
    page.locator("#written-complete").click()
    expect(page.locator("#written-complete")).to_have_attribute("aria-pressed", "true")
    page.locator("#open-practice-back").click()
    page.locator("#case-status").select_option("done")
    expect(page.locator(f'[data-case="{identifier}"]')).to_contain_text("resuelto")
    assert not errors, errors
    context.close()


def guided_topic(browser, url, output):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        index = context.request.get(urljoin(url, "estudio-datos/indice.json")).json()
        pack = next(item for item in index["downloads"] if item["id"] == "tema-b3-t07")
        route = context.request.get(urljoin(url, "estudio-datos/" + pack["file"])).json()["guided"]
        chapter = next(s for s in route["sections"] if s["title"] == "HTML para reconocer la intención")
        page.goto(url)
        open_downloads(page)
        save(page, pack["id"], "tema", "aplicaciones web")
        context.set_offline(True)
        page.reload()
        page.locator('main [data-go="guided"]').tap()
        page.locator('[data-guided="open"][data-value="b3-t07"]').tap()
        page.locator(f'.guided-section-index [data-value="{chapter["id"]}"]').tap()
        checkpoint = page.locator("#guided-checkpoint")
        expect(checkpoint).to_contain_text("5 preguntas")
        if output:
            checkpoint.scroll_into_view_if_needed()
            page.screenshot(path=str(output / "lectura-movil-sin-red.png"))
        checkpoint.locator('[data-guided="start"]').tap()
        page.locator(".guided-question [data-choice]").first.tap()
        expect(page.locator(".guided-correction")).to_be_visible()
        expect(page.get_by_role("heading", name="Por qué las otras no")).to_be_visible()
        for button in page.locator(".guided button:visible").all():
            assert button.bounding_box()["height"] >= 44
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if output:
            page.locator(".guided-correction").scroll_into_view_if_needed()
            page.screenshot(path=str(output / "control-movil-sin-red.png"))
        page.locator('[data-guided="pause"]').tap()
        expect(checkpoint).to_contain_text("1/5 respondidas")
        checkpoint.locator('[data-guided="start"]').tap()
        expect(page.locator(".guided-quiz-header")).to_contain_text("Pregunta 2 de 5")
        assert not errors, errors
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url")
    parser.add_argument("--capturas", type=Path)
    args = parser.parse_args()
    if args.capturas:
        args.capturas.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), TestServer) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        local = f"http://127.0.0.1:{server.server_port}/estudio.html"
        browser = pw.chromium.launch(channel="msedge")
        try:
            run(browser, args.url or local, args.capturas)
            interrupted(browser, local)
            leave_exam(browser, local)
            repository_case(browser, local)
            guided_study(browser, local, args.capturas)
            guided_topic(browser, args.url or local, args.capturas)
        finally:
            browser.close()
            server.shutdown()
    print("Descargas, PDF continuo, tandas, supuestos, simulacros y recorrido móvil sin conexión verificados.")


if __name__ == "__main__":
    main()
