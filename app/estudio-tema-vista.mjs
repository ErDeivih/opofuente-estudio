import * as progress from "./estudio-progreso.mjs";
import { guidedQuestions, sampleGuided, guidedAttemptKey, makeGuidedAttempt,
  sectionReadingHtml, routeNodeState, percentOf, weakestGroup, termPattern } from "./estudio-tema.mjs";
import { searchKey, glossaryLookup } from "./estudio-orientacion.mjs";
import { questionKey } from "./estudio-recorrido.mjs";

// La hoja de estilos de esta vista la carga este módulo (el shell es de U2a):
// se añade una sola vez al <head> y se retira igual de fácil si U2a la enlaza.
if (typeof document !== "undefined" && !document.querySelector('link[data-gt-css="estudio-tema"]')) {
  const sheet = document.createElement("link");
  sheet.rel = "stylesheet"; sheet.dataset.gtCss = "estudio-tema";
  sheet.href = new URL("./estudio-tema.css", import.meta.url).href;
  document.head.appendChild(sheet);
}

export function createGuidedView({ main, render, directory, loadPack, packAvailable, esc, inline, reading,
  questionPrompt, questionOptions, whyNot, questionCode, questionSource, figureMarkup, openPdf, pdfAvailable, notify, refreshCards }) {
  const formatScore = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 });
  const date = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short" });
  const programs = [["tai-2026", "TAI"], ["cyl-soporte-2026", "Soporte Informático CyL"]];
  let version = 0, observer = null, scrollTimer, program = programs[0][0];

  const button = (label, action, value = "", primary = false, extra = "") =>
    `<button type="button" class="button action ${primary ? "primary" : ""} ${extra}" data-guided="${action}" data-value="${esc(value)}">${esc(label)}</button>`;
  const actions = (...buttons) => `<div class="actions">${buttons.join("")}</div>`;
  // Botón-fila de la ruta/desglose: ya lleva su HTML, no se escapa la etiqueta.
  const tileButton = (inner, action, value = "", classes = "") =>
    `<button type="button" class="gt-tile ${classes}" data-guided="${action}" data-value="${esc(value)}">${inner}</button>`;
  const chev = '<span class="chev" aria-hidden="true">›</span>';

  // Glosario perezoso desde los datos del directorio (misma fuente que
  // estudio.mjs); la definición la elige glossaryLookup de orientacion.
  let glossCache = { entries: null, lookup: null, pattern: null };
  function glossary() {
    const entries = directory()?.glossary ?? [];
    if (glossCache.entries !== entries) {
      glossCache = { entries, lookup: glossaryLookup(entries), pattern: termPattern(entries) };
    }
    return glossCache;
  }

  // El HTML de U1 viene escapado y sin scripts por contrato; aun así se
  // retiran elementos y atributos ejecutables antes de insertarlo.
  function sanitizeReading(html) {
    const template = document.createElement("template");
    template.innerHTML = html;
    const blocked = "script, iframe, object, embed, form, base, link, meta, style, title";
    template.content.querySelectorAll(blocked).forEach(node => node.remove());
    template.content.querySelectorAll("*").forEach(node => {
      for (const attr of [...node.attributes]) {
        const name = attr.name.toLowerCase(), value = attr.value.trim().toLowerCase();
        const linkAttr = name === "href" || name === "src" || name === "xlink:href";
        const dangerous = name.startsWith("on") || name === "srcdoc" ||
          (linkAttr && (value.startsWith("javascript:") || value.startsWith("data:text/html")));
        if (dangerous) node.removeAttribute(attr.name);
      }
    });
    return template.innerHTML;
  }

  // Prepara el cuerpo de lectura ya insertado: tablas con scroll horizontal y
  // siglas pulsables (máx. 30 términos distintos por apartado).
  function prepareReading(container, topicId) {
    container.querySelectorAll("table").forEach(table => {
      if (table.parentElement?.classList.contains("gt-scroll")) return;
      const wrap = document.createElement("div");
      wrap.className = "gt-scroll";
      wrap.tabIndex = 0;
      wrap.setAttribute("aria-label", "Tabla con desplazamiento horizontal");
      table.parentElement.insertBefore(wrap, table);
      wrap.appendChild(table);
    });
    const { lookup, pattern } = glossary();
    if (!pattern) return;
    const seen = new Set();
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, node => {
      const parent = node.parentElement;
      if (!parent || parent.closest("a, button, code, pre, script, h1, h2, h3, h4, .term, .gloss")) return NodeFilter.FILTER_REJECT;
      return node.nodeValue.trim().length > 1 ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (seen.size >= 30) break;
      pattern.lastIndex = 0;
      let match, builds = null;
      while ((match = pattern.exec(node.nodeValue))) {
        const term = match[1];
        if (term.length < 2) continue;
        const start = match.index + match[0].indexOf(term), end = start + term.length;
        if (!lookup(term, topicId).length) continue;
        (builds ??= []).push({ start, end, term });
        seen.add(term);
        if (seen.size >= 30) break;
      }
      if (!builds?.length) continue;
      const fragment = document.createDocumentFragment();
      let cursor = 0;
      for (const { start, end, term } of builds) {
        if (start < cursor) continue;
        fragment.append(document.createTextNode(node.nodeValue.slice(cursor, start)));
        const btn = document.createElement("button");
        btn.type = "button"; btn.className = "term"; btn.dataset.term = term;
        btn.setAttribute("aria-expanded", "false");
        btn.setAttribute("aria-label", `Definición de ${term}`);
        btn.textContent = term;
        fragment.append(btn);
        cursor = end;
      }
      fragment.append(document.createTextNode(node.nodeValue.slice(cursor)));
      node.replaceWith(fragment);
    }
  }

  function glossPanel(buttonEl, topicId) {
    const article = buttonEl.closest(".gt-prose");
    article?.querySelectorAll(".gt-gloss").forEach(panel => panel.remove());
    article?.querySelectorAll(".term[aria-expanded='true']").forEach(el => el.setAttribute("aria-expanded", "false"));
    const term = buttonEl.dataset.term;
    const [row] = glossary().lookup(term, topicId);
    if (!row) return;
    buttonEl.setAttribute("aria-expanded", "true");
    const panel = document.createElement("aside");
    panel.className = "gloss gt-gloss";
    panel.setAttribute("role", "region");
    panel.setAttribute("aria-label", `Glosario: ${term}`);
    const body = document.createElement("div");
    body.className = "grow";
    const eyebrow = document.createElement("p");
    eyebrow.className = "eyebrow"; eyebrow.textContent = `Glosario · ${term}`;
    const title = document.createElement("strong"); title.textContent = row[1];
    const meaning = document.createElement("span"); meaning.className = "sub"; meaning.textContent = row[2] ? ` · ${row[2]}` : "";
    body.append(eyebrow, title, meaning);
    const close = document.createElement("button");
    close.type = "button"; close.setAttribute("aria-label", "Cerrar definición"); close.textContent = "×";
    close.onclick = () => { panel.remove(); buttonEl.setAttribute("aria-expanded", "false"); buttonEl.focus(); };
    panel.append(body, close);
    const block = buttonEl.closest("p, li, td, h4, section, div") ?? buttonEl;
    block.after(panel);
  }
  function latest(state, kind, section) {
    const history = state?.history ?? [];
    for (let i = history.length - 1; i >= 0; i--) {
      const run = history[i];
      if (run.kind === kind && (section === undefined || run.section === section)) return run;
    }
  }
  const readCount = (state, route) => route.sections.filter(s => state?.read.includes(s.id)).length;

  function display(html, onAction, scroll = true) {
    render(`<div class="guided gt">${html}</div>`);
    const host = main.querySelector(".guided");
    host.addEventListener("click", async event => {
      const button = event.target.closest("[data-guided]");
      if (!button || !host.contains(button) || button.disabled) return;
      button.disabled = true;
      try { await onAction?.(button.dataset.guided, button.dataset.value); }
      catch (error) { notify(error.message); }
      finally { button.disabled = false; }
    });
    if (scroll) window.scrollTo(0, 0);
    return host;
  }

  function flush() {
    clearTimeout(scrollTimer);
    const tracked = observer;
    if (!tracked) return Promise.resolve();
    const offset = Math.max(0, Math.round(window.scrollY - tracked.top));
    return offset === tracked.offset ? Promise.resolve() :
      progress.storeGuidedPosition(tracked.topic, tracked.section, offset, false, false).then(() => { tracked.offset = offset; });
  }

  function leave() {
    version++;
    flush().catch(error => notify(error.message));
    observer = null;
  }

  let pctFrame = 0;
  function updateReadProgress() {
    pctFrame = 0;
    if (!observer?.el?.isConnected) return;
    const height = observer.el.offsetHeight - window.innerHeight;
    const pct = height > 0 ? Math.min(100, Math.max(0, Math.round(100 * (window.scrollY - observer.top) / height))) : 0;
    const bar = main.querySelector("[data-gt-readbar]");
    const label = main.querySelector("[data-gt-readpct]");
    if (bar) bar.value = pct;
    if (label) label.textContent = `${pct} %`;
  }

  window.addEventListener("scroll", () => {
    if (!observer) return;
    if (!pctFrame) pctFrame = requestAnimationFrame(updateReadProgress);
    clearTimeout(scrollTimer);
    scrollTimer = setTimeout(() => flush().catch(error => notify(error.message)), 220);
  }, { passive: true });
  window.addEventListener("pagehide", () => flush().catch(() => {}));

  function essentials(items) {
    return items.length ? `<section class="guided-essentials" aria-label="Con qué me quedo">
      <h2>Con qué me quedo</h2><ul>${items.map(item => `<li><strong>${esc(item.type)}</strong>
        <span>${inline(item.text)}</span></li>`).join("")}</ul></section>` : "";
  }

  function context(q, route) {
    const shared = route.cases[q.guidedCase];
    const parts = [shared?.context, q.context].filter(Boolean);
    return `${parts.length || shared?.figure ? `<details class="guided-context" open>
      <summary>${shared ? `Enunciado del supuesto${shared.studyTitle ? " · " + esc(shared.studyTitle) : ""}` : "Contexto de la pregunta"}</summary>
      ${[...new Set(parts)].map(text => reading(text)).join("")}
      ${shared?.figure?.src ? figureMarkup(shared.figure) : ""}
      </details>` : ""}${questionCode(q, true)}`;
  }

  function correction(q, answer) {
    const distractors = whyNot(q, answer?.choice);
    return `<section class="guided-correction correction panel pad" ${answer ? `data-correct="${answer.correct}"` : ""}>
      ${answer ? `<div class="row"><span class="node ${answer.correct ? "done" : ""}" ${answer.correct ? "" : 'style="background:var(--of-pink);color:var(--of-red)"'} aria-hidden="true">${answer.correct ? "✓" : "×"}</span>
        <h2>${answer.correct ? "¡Correcta!" : "Incorrecta."}</h2></div>` : ""}
      <p class="space"><b>Respuesta correcta</b> ${inline(q.o[q.c])}</p>
      <div class="space" style="font:1.16rem/1.58 var(--of-book)">${reading(q.x)}</div>
      ${distractors}
      </section>`;
  }

  function source(q) {
    const exam = directory().exams.find(row => row.id === q.exam);
    const origin = q.f || exam?.title || q.exam;
    return origin ? questionSource({ ...q, f: origin, sourceUrl: q.sourceUrl ?? exam?.sourceUrl }) : "";
  }

  function sourceText(q) {
    const exam = directory().exams.find(row => row.id === q.exam);
    return q.f || exam?.title || q.exam || "";
  }

  function examples(items, bank, route) {
    const rows = items.filter(item => bank.has(item.id));
    if (!rows.length) return "";
    return `<section class="guided-examples" aria-label="Cómo preguntan"><h2>Cómo preguntan</h2>
      ${rows.map(item => {
        const q = bank.get(item.id);
        const wrong = q.w?.findIndex((reason, i) => reason && i !== q.c) ?? -1;
        return `<details class="guided-example"><summary class="gt-tile tilelike"><strong class="grow">${questionPrompt(q.e)}</strong>${chev}</summary>
          <div class="guided-example-body">${source(q)}
          <p><b>Patrón</b> ${esc(item.pattern)}</p>
          ${context(q, route)}<ol type="A">${q.o.map(text => `<li>${inline(text)}</li>`).join("")}</ol>
          <p><b>Respuesta correcta</b> ${inline(q.o[q.c])}</p>
          ${wrong >= 0 ? `<p><b>Trampa</b> ${inline(String(q.o[wrong]).trim().replace(/\.+$/, ""))}.</p><p>${inline(q.w[wrong])}</p>` : reading(q.x)}
          </div></details>`;
      }).join("")}</section>`;
  }

  function cardMarkup(card) {
    return `<div class="guided-card"><p class="guided-card-prompt">${inline(card.pregunta)}</p>
      <details class="guided-card-answer"><summary>Mostrar respuesta</summary>
        <div>${reading(card.respuesta)}${card.ref ? `<small>${esc(card.ref)}</small>` : ""}</div></details></div>`;
  }

  async function catalog() {
    leave();
    const stamp = version;
    display('<h1>Estudiar tema</h1><p role="status">Cargando temas…</p>');
    try {
      const records = await progress.allGuidedStudies();
      if (stamp !== version) return;
      const topics = directory().pdfTopics.filter(t => t.guided);
      const states = new Map(records.map(row => [row.id, row]));
      const recent = records.filter(row => row.section && topics.some(t => t.id === row.id))
        .sort((a, b) => b.updated - a.updated)[0];
      const recentTopic = topics.find(t => t.id === recent?.id);
      const host = display(`<header class="guided-catalog-head"><h1>Estudiar tema</h1>
        <p>Lee por apartados, comprueba lo aprendido y repasa los fallos del test final.</p>
        ${recentTopic && packAvailable(recentTopic) ? actions(button("Continuar lectura · " + recentTopic.label, "read", recentTopic.id, true)) : ""}</header>
        <div class="guided-filters"><label class="field">Programa<select id="guided-program">
          ${programs.map(([id, title]) => `<option value="${id}" ${program === id ? "selected" : ""}>${title}</option>`).join("")}
          </select></label><label class="field">Buscar tema<input id="guided-search" type="search" placeholder="Título o número"></label></div>
        <div id="guided-topics" class="guided-topics"></div>`, (action, id) => open(id, action === "read"));
      const search = host.querySelector("#guided-search");
      const list = host.querySelector("#guided-topics");
      function updateList() {
        const query = searchKey(search.value.trim());
        const visible = topics.filter(t => t.program === program && searchKey(t.label + " " + t.title).includes(query));
        const grouped = Map.groupBy ? Map.groupBy(visible, t => t.block) :
          visible.reduce((map, item) => map.set(item.block, [...(map.get(item.block) ?? []), item]), new Map());
        list.innerHTML = [...grouped].map(([block, entries]) => `<section><h2>${esc(block)}</h2><div class="guided-topic-grid">
          ${entries.map(t => {
            const row = states.get(t.id);
            const last = latest(row, "final");
            const read = Math.min(row?.read.length ?? 0, t.guided.sections);
            const passed = new Set(row?.history.filter(x => x.kind === "checkpoint").map(x => x.section)).size;
            return `<article class="guided-topic">
              <small>${esc(t.label)}</small>
              <h3>${esc(t.title)}</h3>
              <progress max="${t.guided.sections}" value="${read}" aria-label="Apartados leídos"></progress>
              <p>${read}/${t.guided.sections} leídos · ${Math.min(passed, t.guided.checkpoints)}/${t.guided.checkpoints} controles</p>
              ${last ? `<p>Último test · ${notes(last)} / 10</p>` : ""}
              ${packAvailable(t) ? button("Abrir tema", "open", t.id, true) : '<small>Disponible al conectar o descargar el tema.</small>'}
              </article>`;
          }).join("")}</div></section>`).join("") || '<p class="muted">No hay temas con esa búsqueda.</p>';
      }
      host.querySelector("#guided-program").onchange = e => { program = e.target.value; updateList(); };
      search.oninput = updateList;
      updateList();
    } catch (error) {
      if (stamp === version) display(`<h1>Estudiar tema</h1><p role="alert">${esc(error.message)}</p>`);
    }
  }

  const notes = result => formatScore.format(10 * result.correct / result.total);

  async function open(id, resume = false) {
    let topic = directory().pdfTopics.find(t => t.id === id);
    if (!topic) return;
    leave();
    const stamp = version;
    display(`<h1>${esc(topic.title)}</h1><p role="status">Cargando lectura…</p>`);
    try {
      const [{ guided: route, rows, topic: packageTopic }, state] = await Promise.all([loadPack(topic), progress.guidedStudy(id)]);
      if (stamp !== version) return;
      if (!route) throw Error("Actualiza la descarga de este tema para abrir el recorrido.");
      topic = packageTopic ?? topic;
      const bank = guidedQuestions(route, rows);
      const sections = new Map(route.sections.map(s => [s.id, s]));
      const chapterCards = new Map(route.sections.map(s => [s.id, route.cards.filter(card => card.section === s.id)]));
      const cards = route.cards.length ? route.cards : topic.review?.exercise && topic.review?.answer
        ? [{ pregunta: topic.review.exercise, respuesta: topic.review.answer }] : [];
      let current = state;
      let cardIndex = 0;
      let lastChapter = sections.has(current?.section) ? current.section : route.sections[0].id;
      program = topic.program;
      const title = `<p class="guided-topic-label">${esc(topic.label)}</p><h1>${esc(topic.title)}</h1>`;
      const overviewButton = () => button("Índice del tema", "overview");
      const readButton = () => button(current?.section ? "Continuar lectura" : "Empezar lectura", "read", lastChapter, true);
      const overviewStart = () => button("Volver a la lectura", "read", lastChapter);
      const finalCount = new Set([...bank.values()].map(questionKey)).size;
      const finalButton = () => button(current?.active.final ? "Continuar test final" :
        finalCount < 15 ? `Test final del tema (${finalCount} preguntas)` : "Test final del tema", "start", "final", true);

      async function stopReading() {
        const tracked = observer;
        observer = null;
        clearTimeout(scrollTimer);
        if (!tracked) return;
        const offset = Math.max(0, Math.round(window.scrollY - tracked.top));
        current = await progress.storeGuidedPosition(topic.id, tracked.section, offset, false, false);
      }

      function overview() {
        const n = readCount(current, route);
        const available = route.sections.filter(s => s.questionIds.length).length;
        const assessed = route.sections.filter(s => latest(current, "checkpoint", s.id)).length;
        const finals = current?.history.filter(a => a.kind === "final").slice().reverse() ?? [];
        const pageLabel = esc(topic.label);
        display(`<header class="bar" style="background:var(--of-sheet);border-bottom:1px solid var(--of-edge)"><div class="frame split" style="min-height:64px;padding:0 var(--of-gutter)">
            ${button("‹ Temas", "catalog", "", false, "link")}
            ${cards.length ? button("Repaso rápido", "cards", "", false, "link") : ""}</div></header>
          <div class="page">
          <p class="eyebrow">${pageLabel}</p><h1 class="tight">${esc(topic.title)}</h1>
          <div class="split space wrap"><span>${n} de ${route.sections.length} apartados leídos</span><span class="sub">${assessed} de ${available} controles</span></div>
          <div class="tight"><progress value="${n}" max="${route.sections.length}" aria-label="Apartados leídos"></progress></div>
          <div class="row space wrap">${readButton()}
            ${bank.size ? button(current?.active.final ? "Continuar test final" : `Test final del tema${finalCount >= 15 ? " · 15 preguntas" : ` (${finalCount} preguntas)`}`, "start", "final", false, "soft") : ""}</div>
          <h2 class="gap">Ruta de estudio</h2>
          <div class="route panel space" role="list">
          ${route.sections.map((s, i) => {
            const done = latest(current, "checkpoint", s.id);
            const state = routeNodeState({ read: current?.read.includes(s.id), done,
              active: current?.active[s.id], hasQuestions: s.questionIds.length > 0,
              sinControl: s.sinControl, current: current?.section === s.id });
            const node = state.done
              ? '<span class="node done" aria-hidden="true">✓</span>'
              : `<span class="node" aria-hidden="true">${String(i + 1).padStart(2, "0")}</span>`;
            return tileButton(`${node}<strong class="grow">${esc(s.title)}</strong>
              <span class="label ${state.tone}">${esc(state.label)}</span>${chev}`,
              "read", s.id, state.current ? "current" : "");
          }).join("")}</div>
          ${bank.size ? `<div class="panel space">${tileButton(`<span class="node" aria-hidden="true">≡</span><span class="grow"><strong>Test final del tema</strong><small style="display:block">${esc(finalButtonLabel())}</small></span>${chev}`, "start", "final")}</div>` : ""}
          <div class="stack gap">
          ${essentials(route.essential)}
          ${examples(route.examples, bank, route)}
          ${cards.length ? `<section class="guided-examples stack"><h2>Ficha de repaso</h2>${cardMarkup(cards[0])}
            ${cards.length > 1 ? actions(button("Ver todas en Repaso rápido", "cards")) : ""}</section>` : ""}
          ${finals.length ? `<section class="guided-section-index stack"><h2>Historial del test final</h2>
            ${finals.map(run => `<div class="row panel" style="padding:6px 12px">${button(`${date.format(run.date)} · ${notes(run)} / 10`, "result", run.id, false, "link grow")}
              <small>${run.correct}/${run.total} aciertos</small></div>`).join("")}</section>` : ""}
          </div></div>`, dispatch);
      }

      function finalButtonLabel() {
        return current?.active.final ? "Tanda empezada, sin terminar" :
          finalCount < 15 ? `${finalCount} preguntas disponibles` : "15 preguntas · Corrección al terminar";
      }

      async function readChapter(sid, where = "saved") {
        await stopReading();
        if (stamp !== version) return;
        const section = sections.get(sid);
        if (!section) return overview();
        lastChapter = sid;
        const index = route.sections.indexOf(section);
        const offset = where === "top" ? 0 : current?.positions[sid] ?? 0;
        current = await progress.storeGuidedPosition(topic.id, sid, offset);
        if (stamp !== version) return;
        const attempted = current.active[sid];
        const done = latest(current, "checkpoint", sid);
        const nextLabel = index === route.sections.length - 1 ? (bank.size ? "Ir al test final" : "Terminar lectura") : "Siguiente apartado";
        const readingHtml = sectionReadingHtml(section);
        const bodyHtml = readingHtml
          ? sanitizeReading(readingHtml)
          : section.text.map(text => reading(text)).join("");
        const hasClaveBox = readingHtml?.includes('data-box="clave"') ?? false;
        const hasExamenBox = readingHtml?.includes('data-box="examen"') ?? false;
        const pdfLabel = `PDF${section.page ? ` · pág. ${esc(section.page)}` : ""}`;
        const host = display(`<header class="stickybar guided-reader-head">
            <div class="frame split">
              ${button("‹ Índice", "overview", "", false, "link")}
              <span class="sub wide">${esc(topic.label)} · Apartado ${index + 1} de ${route.sections.length}</span>
              <div class="row"><strong data-gt-readpct>0 %</strong>
              ${pdfAvailable(topic) ? button(pdfLabel, "pdf", sid, false, "soft") : ""}</div>
            </div>
            <progress data-gt-readbar value="0" max="100" aria-label="Posición en el apartado"></progress>
          </header>
          <div class="page focuspage">
          <article class="guided-reading gt-prose prose" tabindex="-1">
            <header><p class="eyebrow">${String(index + 1).padStart(2, "0")} &nbsp; / &nbsp; ${esc(topic.title)}</p>
            <h1 class="tight">${esc(section.title)}</h1></header>
            <div class="guided-copy">${bodyHtml}</div>
            ${hasClaveBox ? "" : essentials(section.essential)}
            ${hasExamenBox ? "" : examples(section.examples, bank, route)}
            ${chapterCards.get(sid).length ? `<section class="stack"><h2 style="font-family:var(--of-ui)">Tarjetas de este apartado</h2>${chapterCards.get(sid).map(cardMarkup).join("")}</section>` : ""}
            <section id="guided-checkpoint" class="feature guided-checkpoint" tabindex="-1">
              <p class="eyebrow">Control del apartado${section.questionIds.length ? ` · ${countCheckpoint(section)} preguntas` : ""}</p>
              <h2 class="tight">Comprueba lo aprendido</h2>
            ${section.questionIds.length ? `<p class="sub tight">${done ? `Último resultado · ${done.correct}/${done.total} aciertos.` :
              attempted ? `${attempted.answers.length}/${attempted.items.length} respondidas.` :
              `Verás la explicación después de cada respuesta.`}</p>
            <div class="row gap wrap">${button(attempted ? "Retomar comprobación" : done ? "Repetir comprobación" : "Empezar comprobación", "start", sid, false, "lime")}
              ${button(done ? nextLabel : "Dejar para después", "next", sid, false, "soft")}</div>
            ${done ? `<div class="tight">${button("Ver resultado", "result", done.id, false, "link")}</div>` : ""}` :
              `<p class="sub tight">${section.sinControl ? "Sin control enlazado. " : ""}Aún no hay preguntas vinculadas a este apartado.</p>
              <div class="row gap wrap">${button(nextLabel, "next", sid, false, "lime")}</div>`}
            </section>
            <footer class="split gap wrap guided-reader-foot">${index ? button("‹ Apartado anterior", "read", route.sections[index - 1].id, false, "link") : "<span></span>"}
              ${button(`${nextLabel} ›`, "next", sid, false, "link")}</footer>
          </article></div>`, dispatch, false);
        host.classList.add("reader");
        const article = host.querySelector(".guided-reading");
        prepareReading(article, topic.id);
        article.addEventListener("click", event => {
          const term = event.target.closest(".term");
          if (term && article.contains(term)) glossPanel(term, topic.id);
        });
        const chapterSelect = host.querySelector("#guided-chapter");
        if (chapterSelect) chapterSelect.onchange = e => readChapter(e.target.value).catch(error => notify(error.message));
        const top = Math.round(window.scrollY + article.getBoundingClientRect().top);
        if (where === "checkpoint") {
          host.querySelector("#guided-checkpoint").focus({ preventScroll: true });
          host.querySelector("#guided-checkpoint").scrollIntoView();
        } else {
          article.focus({ preventScroll: true });
          window.scrollTo(0, where === "top" ? top : offset ? top + offset : 0);
        }
        observer = { top, offset, section: sid, topic: topic.id, el: article };
        updateReadProgress();
      }

      function countCheckpoint(section) {
        return Math.min(5, new Set(section.questionIds.map(id => bank.get(id)).filter(Boolean).map(questionKey)).size);
      }

      async function start(kind, sid = null, result = null, replace = false) {
        await stopReading();
        if (stamp !== version) return;
        if (sid) {
          current = await progress.storeGuidedPosition(topic.id, sid, current?.positions[sid] ?? 0, true);
          if (stamp !== version) return;
        }
        const key = guidedAttemptKey(kind, sid);
        let attempt = current?.active[key];
        if (attempt && kind === "retry" && result && attempt.from !== result.id) replace = true;
        if (!attempt || replace) {
          const previous = latest(current, kind, sid)?.items.map(item => item.id);
          const items = result ? result.items.filter((item, index) => !result.answers[index].correct && bank.has(item.id)) :
            sampleGuided(route, bank, kind, sid, previous);
          if (!items.length) return notify("No hay preguntas disponibles para esta tanda.");
          attempt = makeGuidedAttempt(kind, sid, items);
          if (result) attempt.from = result.id;
          current = await progress.startGuidedAttempt(topic.id, key, attempt, replace);
          if (stamp !== version) return;
          attempt = current.active[key];
        }
        if (attempt.items.some(item => !bank.has(item.id))) {
          display(`<h1>El banco de preguntas ha cambiado</h1><p>Puedes empezar otra tanda con la edición actual.</p>
            ${actions(button("Empezar otra tanda", "replace", "", true), overviewButton())}`,
            (action) => action === "replace" ? start(kind, sid, result, true) : overview());
          return;
        }
        question(attempt, attempt.answers.length);
      }

      function question(attempt, index, answer = null, finished = null) {
        const item = attempt.items[index];
        const q = bank.get(item.id);
        const final = attempt.kind === "final";
        const name = final ? "Test final del tema" : attempt.kind === "retry" ? "Repaso de fallos" : "Comprueba lo aprendido";
        const itemSection = item.section ? sections.get(item.section) : null;
        const kindLabel = attempt.kind === "checkpoint" ? "Control" : final ? "Test final" : "Repaso de fallos";
        const correctionLinks = answer && (itemSection || pdfAvailable(topic)) ? `<div class="row space wrap">
            ${itemSection ? button("Leer el apartado", "read-section", item.section, false, "link") : ""}
            ${pdfAvailable(topic) && itemSection ? button(`PDF${itemSection.page ? ` · pág. ${esc(itemSection.page)}` : ""}`, "pdf-section", item.section, false, "soft") : ""}
          </div>` : "";
        const host = display(`<header class="stickybar guided-quiz-header">
            <div class="frame split">
              ${button(attempt.section ? "‹ Volver al apartado" : "‹ Guardar y salir", "pause", "", false, "link")}
              <strong>Pregunta ${index + 1} de ${attempt.items.length}</strong>
            </div>
            <progress value="${answer ? index + 1 : index}" max="${attempt.items.length}" aria-label="Preguntas respondidas"></progress>
          </header>
          <div class="page focuspage">
          <article class="guided-question" tabindex="-1">
            <p class="eyebrow">${kindLabel} · ${esc(topic.label)} &nbsp; / &nbsp; ${esc(item.section ? item.title : topic.title)}</p>
            <h1 class="prompt space">${questionPrompt(q.e)}</h1>
            ${context(q, route)}
            <div class="options">${questionOptions(q, answer?.choice, Boolean(answer))}</div>
            ${answer ? correction(q, answer) + correctionLinks +
              `<div class="split gap wrap"><small>${esc(sourceText(q))}</small>
              ${button(finished ? "Ver resultado ›" : "Siguiente pregunta ›", "advance", "", true)}</div>` : ""}
          </article></div>`, action => {
          if (action === "pause") return attempt.section ? readChapter(attempt.section, "checkpoint") : overview();
          if (action === "advance") return finished ? resultView(finished) : question(attempt, index + 1);
          if (action === "read-section") return readChapter(item.section, "top");
          if (action === "pdf-section") { const s = sections.get(item.section); return openPdf(topic, s.page, { offset: s.offset }); }
        });
        if (answer) {
          const feedback = host.querySelector(".guided-correction");
          feedback.tabIndex = -1;
          feedback.focus();
          return;
        }
        const controls = [...host.querySelectorAll("[data-choice]")];
        controls.forEach(control => {
          control.onclick = async () => {
            controls.forEach(item => { item.disabled = true; });
            try {
              const key = guidedAttemptKey(attempt.kind, attempt.section);
              const choice = Number(control.dataset.choice);
              current = await progress.storeGuidedAnswer(topic.id, key, attempt, index, q, choice);
              refreshCards().catch(() => {});
              if (stamp !== version || !host.isConnected) return;
              const finished = current.history.find(entry => entry.id === attempt.id);
              const updated = finished ?? current.active[key];
              if (updated?.id !== attempt.id || !updated.answers[index]) return overview();
              if (final) finished ? resultView(finished) : question(updated, index + 1);
              else question(updated, index, updated.answers[index], finished);
            } catch (error) {
              notify(error.message);
              controls.forEach(item => { item.disabled = false; });
            }
          };
        });
      }

      function resultView(run) {
        const title = run.kind === "final" ? "Resultado del test final" : run.kind === "retry" ? "Resultado del repaso" : "Resultado del apartado";
        const misses = run.total - run.correct;
        const groups = [...run.groups].sort((a, b) => Number(Boolean(b.section)) - Number(Boolean(a.section)) ||
          a.correct / a.total - b.correct / b.total || b.total - a.total);
        const weakest = weakestGroup(groups);
        const canRetry = misses && run.items.some((item, index) => !run.answers[index].correct && bank.has(item.id));
        const scoreLabel = run.kind === "final" ? notes(run) : String(run.correct);
        const scoreSub = run.kind === "final" ? "sobre 10" : `de ${run.total}`;
        const hint = misses
          ? `${misses} ${misses === 1 ? "fallo" : "fallos"}${weakest ? ` en ${esc(weakest.title)}` : ""}. Empieza por ${weakest ? esc(weakest.title) : "el apartado con más fallos"}.`
          : "Sin fallos. Puedes seguir con el siguiente apartado.";
        display(`<header style="background:var(--of-sheet);border-bottom:1px solid var(--of-edge)"><div class="frame split" style="min-height:64px;padding:0 var(--of-gutter)">
            ${button("‹ Índice del tema", "overview", "", false, "link")}
            <span class="sub wide">${esc(topic.label)}</span></div></header>
          <div class="page">
          <p class="eyebrow">${esc(topic.title)}</p><h1 class="tight">${title}</h1>
          <section class="feature gap guided-result-head"><div class="row wrap" style="gap:clamp(16px,4vw,36px)">
            <div class="score guided-score" style="--value:${percentOf(run.correct, run.total)}%" role="img" aria-label="Nota ${scoreLabel} ${scoreSub}">
              <strong>${scoreLabel}</strong><span>${scoreSub}</span></div>
            <div class="grow" style="min-width:210px"><h2>${run.correct} de ${run.total} aciertos</h2>
              <p class="tight sub">${hint}</p>
              <p class="tight sub">${date.format(run.date)}</p>
              ${canRetry ? `<div class="row space wrap">${button(`${current?.active.retry?.from === run.id ? "Continuar repaso" : "Repasar fallos"} (${misses}) ›`, "retry", run.id, false, "lime")}</div>` : ""}
            </div></div></section>
          <div class="row space wrap">
            ${run.section ? button("Volver al apartado", "read", run.section, true) : overviewStart()}
            ${run.section ? button("Siguiente apartado", "next", run.section, false, "soft") : ""}
            ${!run.section && !canRetry ? "" : ""}
          </div>
          <div class="split gap wrap"><h2>Desglose por apartado</h2><small>Aciertos / preguntas</small></div>
          <section class="panel space guided-section-index">
            ${groups.map(group => {
              const groupMisses = group.total - group.correct;
              return `<div class="gt-tile breakdown ${groupMisses ? "miss" : ""}">
                <div class="grow"><strong>${esc(group.title)}</strong>
                  ${groupMisses ? `<small>${groupMisses} ${groupMisses === 1 ? "fallo" : "fallos"} · Volver a leer</small>` : `<small>${group.correct}/${group.total} aciertos</small>`}</div>
                <progress value="${group.correct}" max="${group.total}" aria-label="Aciertos en ${esc(group.title)}"></progress>
                <b>${group.correct}/${group.total}</b>
                ${sections.has(group.section) ? tileButton(chev, "review-section", group.section, "tilelike") : "<span></span>"}
                </div>`;
            }).join("")}</section>
          ${misses ? `<h2 class="gap">Corrección de los fallos</h2>
            <section class="panel space guided-examples">
            ${run.items.map((item, index) => {
              const q = bank.get(item.id), answer = run.answers[index];
              return !answer.correct && q ? `<details class="guided-example"><summary class="gt-tile tilelike"><strong class="grow">${questionPrompt(q.e)}</strong>${chev}</summary>
                <div class="guided-example-body inside">${context(q, route)}${correction(q, answer)}
                <p><b>Tu respuesta</b> ${inline(q.o[answer.choice])}</p>
                ${sections.has(item.section) ? button("Leer el apartado", "review-section", item.section, false, "link") : ""}</div></details>` : "";
            }).join("")}</section>` : ""}
          </div>`, dispatch);
      }

      function quickReview() {
        display(`<div class="page stack">${button("‹ Índice del tema", "overview", "", false, "link")}
          <header class="guided-header"><p class="eyebrow">${esc(topic.label)}</p><h1 class="tight">Repaso rápido</h1>
          <p class="sub tight">${esc(topic.title)}</p></header>
          <section class="guided-review-card stack"><p>Ficha ${cardIndex + 1} de ${cards.length}</p>
          ${cardMarkup(cards[cardIndex])}
          ${actions(cardIndex > 0 ? button("Anterior", "previous-card") : "",
          cardIndex < cards.length - 1 ? button("Siguiente ficha", "next-card", "", true) : button("Volver al tema", "overview", "", true))}</section></div>`, dispatch);
      }

      async function dispatch(action, value) {
        if (action === "catalog") return catalog();
        if (action === "pdf") {
          const section = sections.get(value);
          return openPdf(topic, section.page, { offset: section.offset });
        }
        if (action === "read") return readChapter(value);
        if (action === "review-section") return readChapter(value, "top");
        if (action === "start") return value === "final" ? start("final") : start("checkpoint", value);
        await stopReading();
        if (stamp !== version) return;
        if (action === "overview") return overview();
        if (action === "cards") { cardIndex = 0; return quickReview(); }
        if (action === "next-card") { cardIndex++; return quickReview(); }
        if (action === "previous-card") { cardIndex--; return quickReview(); }
        if (action === "result") return resultView(current.history.find(run => run.id === value));
        if (action === "retry") return start("retry", null, current.history.find(run => run.id === value));
        if (action === "next") {
          const section = sections.get(value);
          current = await progress.storeGuidedPosition(topic.id, value, current?.positions[value] ?? 0, true);
          if (stamp !== version) return;
          const next = route.sections[route.sections.indexOf(section) + 1];
          if (next) return readChapter(next.id);
          if (bank.size) return start("final");
          return overview();
        }
      }

      if (resume) await readChapter(lastChapter);
      else overview();
    } catch (error) {
      if (stamp === version) display(`<h1>${esc(topic.title)}</h1><p role="alert">${esc(error.message)}</p>
        ${actions(button("Todos los temas", "catalog"))}`, catalog);
    }
  }

  return { catalog, open, leave };
}

