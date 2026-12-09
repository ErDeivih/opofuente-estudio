import { searchKey } from "./estudio-orientacion.mjs";

let library;

async function pageParagraphs(page) {
  const { items } = await page.getTextContent();
  const height = page.view[3] - page.view[1];
  const lines = [];
  for (const item of items) {
    if (!item.str) {
      if (item.hasEOL && lines.length) lines.at(-1).end = true;
      continue;
    }
    const y = page.view[3] - item.transform[5];
    const previous = lines.at(-1);
    if (previous && Math.abs(previous.y - y) < 2 && !previous.end) {
      previous.text += item.str;
      previous.end = item.hasEOL;
    } else {
      lines.push({ y, text: item.str, size: Math.abs(item.transform[3]), end: item.hasEOL });
    }
  }
  const paragraphs = [];
  let previous;
  for (const line of lines) {
    if (line.y > height * .9 && /^\s*\d+\s*$/.test(line.text)) continue;
    const text = line.text.trim().replace(/ϐ(?=[il])/g, "f").replace(/ı\u0301/g, "í").normalize("NFC");
    const gap = previous ? line.y - previous.y : 0;
    if (!text) continue;
    const paragraph = paragraphs.at(-1);
    if (!previous || gap < 0 || gap > Math.max(11, previous.size * 1.75) ||
        Math.abs(line.size - previous.size) > 1.2) {
      paragraphs.push({ text, offset: line.y / height });
    } else if (/[\u2010\u2011\u00ad]$/.test(paragraph.text) && /^\p{Ll}/u.test(text)) {
      paragraph.text = paragraph.text.slice(0, -1) + text;
    } else paragraph.text += " " + text;
    previous = line;
  }
  return paragraphs;
}

function loadLibrary() {
  library ??= import("./vendor/pdfjs/pdf.min.mjs").then(pdf => {
    pdf.GlobalWorkerOptions.workerSrc = new URL("./vendor/pdfjs/pdf.worker.min.mjs", import.meta.url).href;
    return pdf;
  }).catch(error => {
    library = undefined;
    throw error;
  });
  return library;
}

class StudyPdf extends HTMLElement {
  connectedCallback() {
    this.page = Math.max(1, Number(this.dataset.start) || 1);
    this.zoom = Number(this.dataset.zoom) || 1;
    this.showText = this.hasAttribute("data-text");
    this.offset = Number(this.dataset.offset) || 0;
    this.version = 0;
    this.navigation = 0;
    this.searchVersion = 0;
    this.paragraphCache = new Map();
    this.inFlight = new Map();
    this.innerHTML = `<div class="pdf-toolbar"><form class="pdf-controls pdf-main-controls" aria-label="Controles del PDF">
      <button type="button" data-back aria-label="Página anterior">‹</button>
      <label><input type="number" inputmode="numeric" aria-label="Número de página" min="1" required disabled></label>
      <button type="submit" data-pdf-go class="sr-only" tabindex="-1" disabled>Ir</button>
      <button type="button" data-next aria-label="Página siguiente">›</button>
      <output aria-live="polite">Cargando…</output>
      <button type="button" data-exams class="pdf-exams-toggle" aria-pressed="false" title="Preguntas de examen de este apartado" hidden>Examen<span data-exam-count></span></button>
      <button type="button" data-search aria-label="Buscar en el PDF" title="Buscar en el PDF">⌕</button>
      <details class="pdf-menu"><summary aria-label="Opciones del PDF" title="Opciones del PDF">⋯</summary><div>
        <select data-outline aria-label="Índice del PDF" hidden><option value="">Índice</option></select>
        <button type="button" data-fit aria-label="Ajustar página">Ajustar página</button>
        <span class="pdf-zoom"><button type="button" data-less aria-label="Reducir tamaño">−</button>
          <button type="button" data-more aria-label="Ampliar tamaño">+</button></span>
        <button type="button" data-section hidden>Apartado</button>
        <button type="button" data-overview hidden>Repaso</button>
        <button type="button" data-text-mode>Leer texto</button>
        <button type="button" data-expand hidden>Ampliar visor</button>
      </div></details>
      <button type="button" data-close aria-label="Cerrar PDF" title="Cerrar PDF">×</button>
    </form><section class="pdf-find" aria-label="Buscar en el PDF" hidden>
      <form class="pdf-controls" role="search">
        <input type="search" name="term" aria-label="Buscar palabra o frase en el PDF" minlength="2" maxlength="120" required>
        <button type="submit">Buscar</button>
        <button type="button" data-close-find>Cerrar</button>
      </form>
      <div class="pdf-results"><p role="status"></p><select aria-label="Coincidencias del PDF" hidden></select></div>
    </section></div><div class="pdf-paper" tabindex="0" aria-label="Página del documento. Toca para mostrar los controles"><p>Cargando PDF…</p></div>
    <div class="pdf-rail" role="scrollbar" aria-orientation="vertical" aria-label="Posición en el documento" tabindex="0" hidden>
      <span class="pdf-rail-thumb"></span><output class="pdf-rail-label" aria-hidden="true"></output></div>
    <aside class="pdf-exams" aria-label="Preguntas de examen de las últimas convocatorias" hidden></aside>`;
    this.paper = this.querySelector(".pdf-paper");
    this.rail = this.querySelector(".pdf-rail");
    this.thumb = this.rail.querySelector(".pdf-rail-thumb");
    this.railLabel = this.rail.querySelector(".pdf-rail-label");
    this.examPanel = this.querySelector(".pdf-exams");
    this.examButton = this.querySelector("[data-exams]");
    this.bindRail();
    this.examButton.onclick = () => this.toggleExams();
    this.addEventListener("pdf-page", () => this.renderExams());
    this.input = this.querySelector("input");
    this.output = this.querySelector("output");
    this.back = this.querySelector("[data-back]");
    this.next = this.querySelector("[data-next]");
    this.less = this.querySelector("[data-less]");
    this.more = this.querySelector("[data-more]");
    this.outline = this.querySelector("[data-outline]");
    this.find = this.querySelector(".pdf-find");
    this.menu = this.querySelector(".pdf-menu");
    this.toolbar = this.querySelector(".pdf-toolbar");
    this.dismissMenu = event => {
      if (!this.menu.open || event.composedPath().includes(this.menu)) return;
      this.menu.open = false;
      if (event.composedPath().includes(this.paper)) this.menuDismissal = event;
    };
    this.ownerDocument.addEventListener("click", this.dismissMenu, true);
    this.querySelector("[data-search]").onclick = () => this.toggleSearch(true);
    this.querySelector("[data-text-mode]").onclick = () => { this.toggleText(); this.menu.open = false; };
    this.querySelector("form").onsubmit = event => {
      event.preventDefault();
      this.go(this.input.valueAsNumber);
    };
    this.back.onclick = () => this.go(this.page - 1);
    this.next.onclick = () => this.go(this.page + 1);
    this.less.onclick = () => this.changeZoom(-0.25);
    this.more.onclick = () => this.changeZoom(0.25);
    this.querySelector("[data-fit]").onclick = () => {
      if (!this.document || this.showText) return;
      const full = Math.min(1, (this.paper.clientHeight - 24) / ((this.paper.clientWidth - 24) * this.ratio));
      const alreadyFits = Math.abs(this.zoom - full) < .02;
      const anchor = alreadyFits ? this.anchorAt(0, 0) : { page: this.page, fraction: 0, x: .5 };
      this.resizePages(alreadyFits ? 1 : full, anchor);
      this.menu.open = false;
    };
    this.find.querySelector("[data-close-find]").onclick = () => this.toggleSearch(false);
    this.find.querySelector("form").onsubmit = event => {
      event.preventDefault();
      this.findPages(event.currentTarget.elements.term.value);
    };
    this.find.querySelector("select").onchange = event => {
      if (!event.currentTarget.value) return;
      const [page, offset] = event.currentTarget.value.split(":").map(Number);
      this.go(page, offset);
    };
    this.onkeydown = event => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "f") {
        event.preventDefault();
        this.toggleSearch(true);
      }
      if (event.key === "Escape" && !this.find.hidden) {
        event.preventDefault();
        event.stopPropagation();
        this.toggleSearch(false);
      }
      if (event.key === "Escape" && this.menu.open) {
        event.stopPropagation();
        this.menu.open = false;
        this.menu.querySelector("summary").focus();
      }
    };
    this.paper.onkeydown = event => {
      if (event.altKey || event.ctrlKey || event.metaKey || (event.key !== "PageUp" && event.key !== "PageDown")) return;
      const direction = event.key === "PageUp" ? -1 : 1;
      const max = this.paper.scrollHeight - this.paper.clientHeight;
      if (!this.showText || !this.document || this.page + direction < 1 || this.page + direction > this.document.numPages) return;
      if (direction < 0 ? this.paper.scrollTop > 1 : this.paper.scrollTop < max - 1) return;
      event.preventDefault();
      this.go(this.page + direction);
    };
    this.paper.addEventListener("scroll", () => {
      const top = this.paper.scrollTop;
      if (this.manualScroll > performance.now() && Math.abs(top - (this.controlScroll ?? 0)) > 16 && !this.pinching) {
        if (top > (this.controlScroll ?? 0)) this.showControls(false);
        else this.showControls(true);
      }
      this.controlScroll = top;
      this.syncRail();
      if (!this.stack || this.pinching || this.pendingScroll) return;
      this.pendingScroll = requestAnimationFrame(() => { this.pendingScroll = 0; this.visiblePages(); });
    });
    this.paper.addEventListener("touchstart", event => this.pinch(event), { passive: false });
    this.paper.addEventListener("touchmove", event => {
      if (event.touches.length === 1) this.manualScroll = performance.now() + 1500;
      this.pinch(event);
    }, { passive: false });
    this.paper.addEventListener("wheel", () => { this.manualScroll = performance.now() + 500; }, { passive: true });
    this.paper.addEventListener("click", event => {
      if (event === this.menuDismissal || event.target.closest("a,button") || getSelection()?.toString()) return;
      this.showControls(this.hasAttribute("data-controls-hidden"));
    });
    this.paper.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        this.showControls(true);
        this.querySelector("[data-close]").focus();
      }
    });
    for (const name of ["touchend", "touchcancel"]) this.paper.addEventListener(name, () => {
      if (!this.pinching) return;
      this.pinching = null;
      this.visiblePages(true);
    });
    this.updateControls();
    this.observer = new ResizeObserver(() => {
      this.syncRail();
      const width = this.paper.clientWidth;
      if (this.document && this.ratio && width && Math.abs(width - this.width) > 2) {
        if (this.stack) this.resizePages(this.zoom, this.anchorAt(0, 0));
        else this.renderText(this.readingPosition());
      }
    });
    this.observer.observe(this.paper);
    this.open();
  }

  showControls(visible) {
    if (!visible && (!this.find.hidden || this.menu.open)) return;
    this.toggleAttribute("data-controls-hidden", !visible);
    this.toolbar.inert = !visible;
  }

  configure({ title, close, expand, section, overview, closeId, exams }) {
    this.setAttribute("aria-label", title);
    const closeButton = this.querySelector("[data-close]");
    if (closeId) closeButton.id = closeId;
    closeButton.onclick = close;
    if (exams) this.loadExams(exams);
    for (const [name, action] of [["expand", expand], ["section", section], ["overview", overview]]) {
      if (!action) continue;
      const control = this.querySelector(`[data-${name}]`);
      control.hidden = false;
      control.onclick = () => { this.menu.open = false; action(); };
    }
  }

  bindRail() {
    const rail = this.rail;
    let drag = null;
    const range = () => {
      const max = this.paper.scrollHeight - this.paper.clientHeight;
      const size = this.thumb.offsetHeight;
      return { max, size, travel: Math.max(1, rail.clientHeight - size) };
    };
    const move = event => {
      if (!drag) return;
      const { max, travel } = range();
      const fraction = Math.min(1, Math.max(0, (event.clientY - rail.getBoundingClientRect().top - drag.grab) / travel));
      this.paper.scrollTop = fraction * max;
      this.railLabel.textContent = this.document ? `p. ${this.page} / ${this.document.numPages}` : "";
      this.railLabel.style.top = `${fraction * travel + range().size / 2}px`;
    };
    rail.addEventListener("pointerdown", event => {
      if (event.button > 0 || !this.document) return;
      event.preventDefault();
      const { size } = range();
      const thumb = this.thumb.getBoundingClientRect();
      const onThumb = event.clientY >= thumb.top && event.clientY <= thumb.bottom;
      drag = { grab: onThumb ? event.clientY - thumb.top : size / 2 };
      rail.setPointerCapture(event.pointerId);
      rail.dataset.dragging = "";
      move(event);
    });
    rail.addEventListener("pointermove", move);
    for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) rail.addEventListener(name, () => {
      drag = null;
      delete rail.dataset.dragging;
    });
    rail.addEventListener("keydown", event => {
      const step = { ArrowUp: -80, ArrowDown: 80, PageUp: -this.paper.clientHeight * .9, PageDown: this.paper.clientHeight * .9 }[event.key];
      if (step !== undefined) this.paper.scrollBy({ top: step });
      else if (event.key === "Home") this.paper.scrollTop = 0;
      else if (event.key === "End") this.paper.scrollTop = this.paper.scrollHeight;
      else return;
      event.preventDefault();
    });
  }

  syncRail() {
    const max = this.paper.scrollHeight - this.paper.clientHeight;
    const track = this.rail.clientHeight;
    const visible = Boolean(this.document) && max > 8;
    this.rail.hidden = !visible;
    if (!visible) return;
    const size = Math.min(track, Math.max(48, track * this.paper.clientHeight / this.paper.scrollHeight));
    this.thumb.style.height = `${size}px`;
    this.thumb.style.transform = `translateY(${(track - size) * Math.min(1, Math.max(0, this.paper.scrollTop / max))}px)`;
    this.rail.setAttribute("aria-valuemin", "1");
    this.rail.setAttribute("aria-valuemax", this.document.numPages);
    this.rail.setAttribute("aria-valuenow", this.page);
  }

  async loadExams(source) {
    try {
      this.examEntries = (await source()) ?? [];
    } catch {
      this.examEntries = [];
    }
    if (!this.isConnected) return;
    this.examButton.hidden = !this.examEntries.length;
    this.renderExams();
  }

  toggleExams(open = this.examPanel.hidden) {
    this.examPanel.hidden = !open;
    this.toggleAttribute("data-exams-open", open);
    this.examButton.setAttribute("aria-pressed", String(open));
    this.renderExams();
    if (open) this.examPanel.focus({ preventScroll: true });
  }

  renderExams() {
    const entries = this.examEntries;
    if (!entries?.length) return;
    const page = this.page;
    const here = entries.filter(entry => entry[0] === page);
    const count = this.examButton.querySelector("[data-exam-count]");
    count.textContent = here.length ? String(here.length) : "";
    this.examButton.toggleAttribute("data-has-exams", here.length > 0);
    if (this.examPanel.hidden) return;
    const pages = [...new Set(entries.map(entry => entry[0]))];
    const before = pages.filter(number => number < page).at(-1);
    const after = pages.find(number => number > page);
    const escape = value => String(value).replace(/[&<>"]/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[character]);
    this.examPanel.tabIndex = -1;
    this.examPanel.innerHTML = `<header><strong>En examen · p. ${page}</strong>
      <span><button type="button" data-exam-page="${before ?? ""}" aria-label="Página anterior con preguntas de examen" ${before ? "" : "disabled"}>‹</button>
      <button type="button" data-exam-page="${after ?? ""}" aria-label="Página siguiente con preguntas de examen" ${after ? "" : "disabled"}>›</button></span></header>
      ${here.length ? `<ul>${here.map(([, label, stem, answer]) => `<li><span class="exam-tag">${escape(label)}</span>
        <p>${escape(stem)}</p><p class="exam-answer"><b>Resp.</b> ${escape(answer)}</p></li>`).join("")}</ul>`
        : `<p class="exam-empty">Sin preguntas de las últimas convocatorias en esta página.${before || after ? " Usa ‹ y › para ir a la página anterior o siguiente que sí las tiene." : ""}</p>`}`;
    for (const control of this.examPanel.querySelectorAll("[data-exam-page]")) {
      control.onclick = () => this.go(Number(control.dataset.examPage));
    }
  }

  disconnectedCallback() {
    this.ownerDocument.removeEventListener("click", this.dismissMenu, true);
    this.version++;
    this.searchVersion++;
    this.observer?.disconnect();
    this.cancelCanvas();
    cancelAnimationFrame(this.pendingScroll);
    this.pendingScroll = 0;
    this.loading?.destroy().catch(() => {});
    this.document = undefined;
  }

  async open() {
    try {
      const pdf = await loadLibrary();
      if (!this.isConnected) return;
      this.loading = pdf.getDocument({ url: this.dataset.pdf, isEvalSupported: false, useWasm: false });
      this.document = await this.loading.promise;
      if (!this.isConnected) return;
      this.input.disabled = this.querySelector("[data-pdf-go]").disabled = false;
      this.input.max = this.document.numPages;
      const first = await this.document.getPage(1);
      const view = first.getViewport({ scale: 1 });
      this.ratio = view.height / view.width;
      if (!this.isConnected) return;
      this.switchLayout(this.initialPosition);
      this.loadOutline().catch(() => {});
    } catch {
      if (!this.isConnected) return;
      this.output.textContent = "PDF no disponible";
      this.paper.innerHTML = `<p>El lector no pudo abrir la página ${this.page}.</p>
        <button type="button" class="button" data-pdf-original>Abrir el PDF original</button>`;
      const button = this.paper.querySelector("[data-pdf-original]");
      button.onclick = async () => {
        button.disabled = true;
        try {
          const response = await fetch(this.dataset.pdf);
          if (!response.ok) throw Error();
          const file = URL.createObjectURL(await response.blob());
          const link = document.createElement("a");
          link.href = `${file}#page=${this.page}`;
          link.textContent = `Ver documento · página ${this.page}`;
          link.target = "_blank";
          link.rel = "noopener";
          button.replaceWith(link);
          link.focus();
          setTimeout(() => URL.revokeObjectURL(file), 120000);
        } catch {
          button.disabled = false;
          button.textContent = "Reintentar abrir el PDF";
          this.output.textContent = "El PDF no se pudo cargar";
        }
      };
    }
  }

  go(number, offset = 0) {
    if (!Number.isInteger(number)) return;
    this.navigation++;
    this.page = Math.max(1, Math.min(this.document?.numPages ?? number, number));
    this.offset = offset;
    if (this.stack) {
      this.jump(this.page, this.offset);
      this.visiblePages(true);
      this.dispatchEvent(new Event("pdf-page"));
    } else if (this.document) this.renderText();
  }

  async loadOutline() {
    const entries = await this.document.getOutline();
    if (!entries?.length || !this.isConnected) return;
    const destinations = [];
    const add = (items, depth) => {
      for (const item of items) {
        if (item.dest) {
          const option = document.createElement("option");
          option.value = destinations.push(item.dest) - 1;
          option.textContent = "— ".repeat(Math.min(depth, 2)) + item.title;
          this.outline.append(option);
        }
        if (item.items?.length) add(item.items, depth + 1);
      }
    };
    add(entries, 0);
    this.outline.hidden = !destinations.length;
    this.outline.onchange = async () => {
      if (this.outline.value === "") return;
      const selected = destinations[this.outline.value];
      this.outline.value = "";
      const navigation = ++this.navigation;
      try {
        const destination = typeof selected === "string" ? await this.document.getDestination(selected) : selected;
        if (!destination) return;
        const [reference, view, leftOrTop, top] = destination;
        const index = Number.isInteger(reference) ? reference : await this.document.getPageIndex(reference);
        const page = await this.document.getPage(index + 1);
        if (navigation !== this.navigation || !this.isConnected) return;
        const y = view.name === "XYZ" ? top : view.name === "FitH" || view.name === "FitBH" ? leftOrTop : null;
        const offset = Number.isFinite(y) ? Math.max(0, Math.min(1, (page.view[3] - y) / (page.view[3] - page.view[1]))) : 0;
        this.go(index + 1, offset);
      this.menu.open = false;
      } catch {
        if (this.isConnected && navigation === this.navigation) this.output.textContent = "Apartado no disponible";
      }
    };
  }

  readingPosition() {
    const anchor = this.stack && this.anchorAt(0, 0);
    return { page: this.page, offset: this.offset, zoom: this.zoom, text: this.showText,
      ...(anchor ? { anchor } : { top: this.paper.scrollTop / (this.paper.scrollHeight || 1) }) };
  }

  restorePosition(position) {
    if (!position) return;
    this.navigation++;
    this.page = position.page;
    this.offset = position.offset;
    this.zoom = position.zoom;
    this.showText = position.text;
    if (this.document && this.ratio) this.switchLayout(position);
    else this.initialPosition = position;
  }

  changeZoom(delta) {
    if (!this.document) return;
    const zoom = Math.min(3, Math.max(.3, this.zoom + delta));
    if (this.stack) this.resizePages(zoom, this.anchorAt(this.paper.clientWidth / 2, this.paper.clientHeight / 2));
    else {
      this.zoom = Math.max(.8, zoom);
      this.renderText();
    }
  }

  toggleSearch(open = this.find.hidden) {
    if (open && this.find.hidden) this.findFocus = document.activeElement;
    this.find.hidden = !open;
    this.querySelector(".pdf-main-controls").hidden = open;
    if (open) this.showControls(true);
    if (open) this.find.querySelector("input").focus();
    else {
      this.searchVersion++;
      (this.findFocus?.isConnected ? this.findFocus : this.paper).focus({ preventScroll: true });
      if (this.find.querySelector("[role=status]").textContent === "Buscando…") {
        this.find.querySelector("[role=status]").textContent = "";
      }
    }
    return open;
  }

  paragraphs(page) {
    if (!this.paragraphCache.has(page.pageNumber)) {
      this.paragraphCache.set(page.pageNumber, pageParagraphs(page).catch(() => []));
    }
    return this.paragraphCache.get(page.pageNumber);
  }

  async findPages(value) {
    const query = searchKey(value);
    const revision = ++this.searchVersion;
    const output = this.find.querySelector("[role=status]");
    const results = this.find.querySelector("select");
    results.hidden = true;
    results.replaceChildren(new Option("Ir a una coincidencia", ""));
    if (!this.document || query.length < 2) {
      output.textContent = this.document ? "Escribe dos caracteres como mínimo." : "El PDF todavía se está abriendo.";
      return;
    }
    output.textContent = "Buscando…";
    const pdf = this.document;
    let found = 0;
    try {
      for (let number = 1; number <= pdf.numPages && found < 30; number++) {
        if (!this.isConnected || revision !== this.searchVersion) return;
        const page = await pdf.getPage(number);
        const paragraphs = await this.paragraphs(page);
        if (!this.isConnected || revision !== this.searchVersion) return;
        const match = paragraphs.find(paragraph => searchKey(paragraph.text).includes(query));
        if (!match) continue;
        const start = Math.max(0, searchKey(match.text).indexOf(query) - 24);
        const excerpt = (start ? "…" : "") + match.text.slice(start, start + 100);
        results.append(new Option(`p. ${number} · ${excerpt}`, `${number}:${match.offset}`));
        results.hidden = false;
        found++;
      }
      output.textContent = found === 30 ? "Primeras 30 páginas con coincidencia." : found === 1
        ? "Una página con coincidencia." : found ? `${found} páginas con coincidencias.` : "Sin coincidencias en el texto del PDF.";
    } catch {
      if (this.isConnected && revision === this.searchVersion) output.textContent = "No se pudo terminar la búsqueda.";
    }
  }

  toggleText() {
    const position = this.readingPosition();
    this.showText = !this.showText;
    if (this.document) this.switchLayout({ page: position.page, offset: position.anchor?.fraction ?? position.offset });
    return this.showText;
  }

  updateControls() {
    const total = this.document?.numPages;
    this.back.disabled = !total || this.page <= 1;
    this.next.disabled = !total || this.page >= total;
    this.less.disabled = !total || this.zoom <= (this.showText ? .8 : .3);
    this.more.disabled = !total || this.zoom >= 3;
    this.querySelector("[data-fit]").hidden = this.showText;
    this.querySelector("[data-text-mode]").textContent = this.showText ? "Ver página" : "Leer texto";
    if (total) {
      if (document.activeElement !== this.input) this.input.value = this.page;
      this.output.textContent = `/ ${total}`;
    }
    this.syncRail();
  }

  switchLayout(position) {
    this.version++;
    this.cancelCanvas();
    this.stack = null;
    this.paper.classList.toggle("continuous-pdf", !this.showText);
    if (this.showText) { this.renderText(position); return; }
    this.stack = document.createElement("div");
    this.stack.className = "pdf-stack";
    for (let number = 1; number <= this.document.numPages; number++) {
      const holder = document.createElement("figure");
      holder.dataset.pdfPage = number;
      this.stack.append(holder);
    }
    this.paper.replaceChildren(this.stack);
    const anchor = position?.anchor ?? { page: position?.page ?? this.page, fraction: position?.offset ?? this.offset, x: .5 };
    this.resizePages(this.zoom, anchor);
  }

  anchorAt(x, y) {
    if (!this.stack) return null;
    const top = this.paper.scrollTop + y - this.stack.offsetTop;
    const page = Math.max(1, Math.min(this.document.numPages, Math.floor(top / this.stride) + 1));
    const first = this.stack.firstElementChild;
    const centered = x === 0;
    return { page, fraction: Math.min(1, Math.max(0, (top - (page - 1) * this.stride) / this.pageHeight)),
      x: centered ? (this.paper.scrollLeft + this.paper.clientWidth / 2 - this.stack.offsetLeft) / first.clientWidth :
        (this.paper.scrollLeft + x - this.stack.offsetLeft) / first.clientWidth };
  }

  resizePages(zoom, anchor, x = this.paper.clientWidth / 2, y = 0, render = true) {
    this.zoom = zoom;
    this.width = this.paper.clientWidth;
    const width = Math.max(100, (this.width - 24) * this.zoom);
    this.pageHeight = width * this.ratio;
    this.stride = this.pageHeight + 12;
    this.stack.style.setProperty("--pdf-page-width", `${width}px`);
    this.stack.style.setProperty("--pdf-page-height", `${this.pageHeight}px`);
    this.paper.scrollTop = this.stack.offsetTop + (anchor.page - 1) * this.stride + anchor.fraction * this.pageHeight - y;
    this.paper.scrollLeft = this.stack.offsetLeft + anchor.x * width - x;
    if (render) this.visiblePages(true);
  }

  jump(page, fraction) {
    this.paper.scrollTop = this.stack.offsetTop + (page - 1) * this.stride + fraction * this.pageHeight;
  }

  pinch(event) {
    if (!this.stack || event.touches.length !== 2) return;
    if (event.cancelable) event.preventDefault();
    const [first, second] = event.touches;
    const rect = this.paper.getBoundingClientRect();
    const x = (first.clientX + second.clientX) / 2 - rect.left;
    const y = (first.clientY + second.clientY) / 2 - rect.top;
    const distance = Math.hypot(first.clientX - second.clientX, first.clientY - second.clientY);
    if (!this.pinching) {
      this.pinching = { distance: Math.max(distance, 1), zoom: this.zoom, anchor: this.anchorAt(x, y) };
      return;
    }
    const zoom = Math.min(3, Math.max(.3, this.pinching.zoom * distance / this.pinching.distance));
    this.resizePages(zoom, this.pinching.anchor, x, y, false);
  }

  cancelCanvas() {
    for (const state of this.inFlight.values()) state.task?.cancel();
    this.inFlight.clear();
  }

  visiblePages(sharp = false) {
    if (!this.stack || !this.isConnected) return;
    const first = this.anchorAt(0, 0);
    const last = this.anchorAt(0, this.paper.clientHeight);
    const page = this.anchorAt(0, Math.min(50, this.paper.clientHeight / 4)).page;
    const changed = page !== Number(this.dataset.currentPage);
    this.page = page;
    this.offset = page === first.page ? first.fraction : 0;
    this.dataset.currentPage = page;
    this.updateControls();
    if (changed) this.dispatchEvent(new Event("pdf-page"));
    const keep = new Set();
    for (let n = Math.max(1, first.page - 1); n <= Math.min(this.document.numPages, last.page + 1); n++) keep.add(n);
    for (const n of this.rendered ?? []) if (!keep.has(n)) this.stack.children[n - 1].replaceChildren();
    for (const [n, state] of this.inFlight) if (!keep.has(n) || (sharp && state.zoom !== this.zoom)) {
      state.task?.cancel();
      this.inFlight.delete(n);
    }
    this.rendered = keep;
    for (const n of keep) this.drawPage(n);
  }

  async drawPage(number) {
    const holder = this.stack.children[number - 1], zoom = this.zoom;
    const width = holder.clientWidth;
    if (this.inFlight.has(number) || holder.firstChild?.dataset.width === String(width)) return;
    const state = { zoom };
    this.inFlight.set(number, state);
    try {
      const page = await this.document.getPage(number);
      if (this.inFlight.get(number) !== state) return;
      const original = page.getViewport({ scale: 1 });
      const view = page.getViewport({ scale: Math.min(width / original.width, this.pageHeight / original.height) });
      const scale = Math.min(devicePixelRatio || 1, 2, Math.sqrt(4200000 / (view.width * view.height)));
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil(view.width * scale);
      canvas.height = Math.ceil(view.height * scale);
      canvas.dataset.width = width;
      canvas.setAttribute("aria-label", `Página ${number}`);
      state.task = page.render({ canvas, viewport: view, transform: [scale, 0, 0, scale, 0, 0] });
      await state.task.promise;
      if (this.inFlight.get(number) === state) holder.replaceChildren(canvas);
    } catch (error) {
      if (error.name !== "RenderingCancelledException" && this.inFlight.get(number) === state) {
        holder.textContent = `No se pudo mostrar la página ${number}.`;
      }
    } finally {
      if (this.inFlight.get(number) === state) this.inFlight.delete(number);
    }
  }

  async renderText(position) {
    this.updateControls();
    const version = ++this.version, pageNumber = this.page;
    this.width = this.paper.clientWidth;
    try {
      const page = await this.document.getPage(pageNumber);
      const paragraphs = await this.paragraphs(page);
      if (this.version !== version || !this.isConnected) return;
      if (paragraphs.map(paragraph => paragraph.text).join(" ").length < 40) {
        this.showText = false;
        this.switchLayout();
        return;
      }
      const reading = document.createElement("div");
      reading.className = "pdf-reflow";
      reading.style.fontSize = `${this.zoom}rem`;
      let target;
      for (const paragraph of paragraphs) {
        const p = document.createElement("p");
        p.textContent = paragraph.text;
        reading.append(p);
        if (paragraph.offset <= this.offset + .005) target = p;
      }
      this.dataset.currentPage = this.page;
      this.paper.replaceChildren(reading);
      this.paper.scrollTop = position?.top === undefined ? target?.offsetTop ?? 0 : position.top * this.paper.scrollHeight;
      this.dispatchEvent(new Event("pdf-page"));
    } catch {
      if (this.version === version && this.isConnected) {
        this.showText = false;
        this.switchLayout();
      }
    }
  }

}

customElements.define("study-pdf", StudyPdf);
