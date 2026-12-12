import * as progress from "./estudio-progreso.mjs";
import { guidedQuestions, sampleGuided, guidedAttemptKey, makeGuidedAttempt } from "./estudio-tema.mjs";
import { searchKey } from "./estudio-orientacion.mjs";
import { questionKey } from "./estudio-recorrido.mjs";

export function createGuidedView({ main, render, directory, loadPack, packAvailable, esc, inline, reading,
  questionPrompt, questionOptions, whyNot, questionCode, questionSource, figureMarkup, openPdf, pdfAvailable, notify, refreshCards }) {
  const formatScore = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 });
  const date = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short" });
  const programs = [["tai-2026", "TAI"], ["cyl-soporte-2026", "Soporte Informático CyL"]];
  let version = 0, observer = null, scrollTimer, program = programs[0][0];

  const button = (label, action, value = "", primary = false) =>
    `<button type="button" class="button ${primary ? "primary" : ""}" data-guided="${action}" data-value="${esc(value)}">${esc(label)}</button>`;
  const actions = (...buttons) => `<div class="actions">${buttons.join("")}</div>`;
  function latest(state, kind, section) {
    const history = state?.history ?? [];
    for (let i = history.length - 1; i >= 0; i--) {
      const run = history[i];
      if (run.kind === kind && (section === undefined || run.section === section)) return run;
    }
  }
  const readCount = (state, route) => route.sections.filter(s => state?.read.includes(s.id)).length;

  function display(html, onAction, scroll = true) {
    render(`<div class="guided">${html}</div>`);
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

  window.addEventListener("scroll", () => {
    if (!observer) return;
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
    return `<div class="guided-correction" ${answer ? `data-correct="${answer.correct}"` : ""}>
      ${answer ? `<strong>${answer.correct ? "Acierto" : "Fallo"}</strong>` : ""}
      <p><b>Respuesta correcta</b> ${inline(q.o[q.c])}</p>
      ${reading(q.x)}
      ${distractors}
      </div>`;
  }

  function source(q) {
    const exam = directory().exams.find(row => row.id === q.exam);
    const origin = q.f || exam?.title || q.exam;
    return origin ? questionSource({ ...q, f: origin, sourceUrl: q.sourceUrl ?? exam?.sourceUrl }) : "";
  }

  function examples(items, bank, route) {
    const rows = items.filter(item => bank.has(item.id));
    if (!rows.length) return "";
    return `<section class="guided-examples" aria-label="Cómo preguntan"><h2>Cómo preguntan</h2>
      ${rows.map(item => {
        const q = bank.get(item.id);
        const wrong = q.w?.findIndex((reason, i) => reason && i !== q.c) ?? -1;
        return `<details class="guided-example"><summary>${questionPrompt(q.e)}</summary>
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
        display(`${button("Todos los temas", "catalog")}<header class="guided-header">${title}
          <div class="guided-topic-progress"><progress value="${n}" max="${route.sections.length}" aria-label="Apartados leídos"></progress>
          <p>${n} de ${route.sections.length} apartados leídos · ${assessed} de ${available} controles completados</p></div>
          ${actions(readButton(), bank.size ? finalButton() : "", cards.length ? button("Repaso rápido", "cards") : "")}
          </header>
          <section class="guided-section-index"><h2>Apartados</h2><ol>
          ${route.sections.map(s => {
            const done = latest(current, "checkpoint", s.id);
            const checkpoint = done ? ` · Control ${done.correct}/${done.total}` : current?.active[s.id] ? " · Control empezado" : s.sinControl ? " · Sin control" : "";
            return `<li>${button(s.title, "read", s.id)}<small>${current?.read.includes(s.id) ? "Leído" : "Por leer"}${checkpoint}</small></li>`;
          }).join("")}</ol></section>
          ${essentials(route.essential)}
          ${examples(route.examples, bank, route)}
          ${cards.length ? `<section class="guided-examples"><h2>Ficha de repaso</h2>${cardMarkup(cards[0])}
            ${cards.length > 1 ? actions(button("Ver todas en Repaso rápido", "cards")) : ""}</section>` : ""}
          ${finals.length ? `<section class="guided-section-index"><h2>Historial del test final</h2><ul>
          ${finals.map(run => `<li>${button(`${date.format(run.date)} · ${notes(run)} / 10`, "result", run.id)}
            <small>${run.correct}/${run.total} aciertos</small></li>`).join("")}</ul></section>` : ""}`, dispatch);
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
        const host = display(`<header class="guided-reader-head">
            ${overviewButton()}<p class="guided-topic-label">${esc(topic.label)} · ${esc(topic.title)}</p>
            <label class="field">Apartado <select id="guided-chapter">
              ${route.sections.map((s, i) => `<option value="${s.id}" ${s.id === sid ? "selected" : ""}>${i + 1}. ${esc(s.title)}${current.read.includes(s.id) ? " · leído" : ""}</option>`).join("")}
            </select></label>
          </header>
          <article class="guided-reading" tabindex="-1">
            <h1>${esc(section.title)}</h1>
            ${pdfAvailable(topic) ? actions(button("Ver apartado en PDF", "pdf", sid)) : ""}
            <div class="guided-copy">${section.text.map(text => `<p>${esc(text)}</p>`).join("")}</div>
            ${essentials(section.essential)}
            ${examples(section.examples, bank, route)}
            ${chapterCards.get(sid).map(cardMarkup).join("")}
            <section id="guided-checkpoint" class="guided-checkpoint" tabindex="-1"><h2>Comprueba lo aprendido</h2>
            ${section.questionIds.length ? `<p>${done ? `Último resultado · ${done.correct}/${done.total} aciertos.` :
              attempted ? `${attempted.answers.length}/${attempted.items.length} respondidas.` :
              `${countCheckpoint(section)} ${countCheckpoint(section) === 1 ? "pregunta vinculada" : "preguntas vinculadas"} a este apartado.`}</p>
            ${actions(button(attempted ? "Retomar comprobación" : done ? "Repetir comprobación" : "Empezar comprobación", "start", sid, true),
              done ? button("Ver resultado", "result", done.id) : "", button(done ? nextLabel : "Dejar para después", "next", sid))}` :
              `<p>${section.sinControl ? "Sin control enlazado: " : ""}Aún no hay preguntas vinculadas a este apartado.</p>${actions(button(nextLabel, "next", sid, true))}`}
            </section>
            <footer class="guided-reader-foot">${index ? button("Apartado anterior", "read", route.sections[index - 1].id) : ""}
              ${button(nextLabel, "next", sid)}</footer>
          </article>`, dispatch, false);
        const article = host.querySelector(".guided-reading");
        host.querySelector("#guided-chapter").onchange = e => readChapter(e.target.value).catch(error => notify(error.message));
        const top = Math.round(window.scrollY + article.getBoundingClientRect().top);
        if (where === "checkpoint") {
          host.querySelector("#guided-checkpoint").focus({ preventScroll: true });
          host.querySelector("#guided-checkpoint").scrollIntoView();
        } else {
          article.focus({ preventScroll: true });
          window.scrollTo(0, where === "top" ? top : offset ? top + offset : 0);
        }
        observer = { top, offset, section: sid, topic: topic.id };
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
        const host = display(`<div class="guided-quiz-header">
          ${button(attempt.section ? "Volver al apartado" : "Guardar y salir", "pause")}
          <div><h1>${name}</h1><p>${esc(topic.label)} · ${esc(item.section ? item.title : topic.title)}</p></div>
          <p>Pregunta ${index + 1} de ${attempt.items.length}</p>
          <progress value="${answer ? index + 1 : index}" max="${attempt.items.length}" aria-label="Preguntas respondidas"></progress>
          </div><article class="guided-question" tabindex="-1">
            ${source(q)}
            ${context(q, route)}
            <h2>${questionPrompt(q.e)}</h2>
            <div class="options">${questionOptions(q, answer?.choice, Boolean(answer))}</div>
            ${answer ? correction(q, answer) + actions(button(finished ? "Ver resultado" : "Siguiente pregunta", "advance", "", true)) : ""}
          </article>`, action => {
          if (action === "pause") return attempt.section ? readChapter(attempt.section, "checkpoint") : overview();
          if (action === "advance") return finished ? resultView(finished) : question(attempt, index + 1);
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
        const count = run.kind === "final" ? `<strong>${notes(run)}<span> / 10</span></strong>` : `<strong>${run.correct}<span> / ${run.total}</span></strong>`;
        display(`${overviewButton()}<header class="guided-result-head"><h1>${title}</h1>
          <p>${esc(topic.label)} · ${esc(topic.title)}</p><p class="guided-score">${count}</p>
          <p>${run.correct} de ${run.total} aciertos · ${date.format(run.date)}</p>
          ${actions(run.section ? button("Volver al apartado", "read", run.section, true) : overviewStart(),
            run.section ? button("Siguiente apartado", "next", run.section) : "",
            misses && run.items.some((item, index) => !run.answers[index].correct && bank.has(item.id)) ?
              button(current?.active.retry?.from === run.id ? "Continuar repaso de fallos" : "Repasar fallos", "retry", run.id, true) : "")}</header>
          <section class="guided-section-index"><h2>Desglose por apartado</h2><ul>
            ${groups.map(group => `<li><div><strong>${esc(group.title)}</strong><small>${group.correct}/${group.total} aciertos</small></div>
              ${sections.has(group.section) ? button("Repasar este apartado", "review-section", group.section) : ""}</li>`).join("")}
            </ul></section>
          ${misses ? `<section class="guided-examples"><h2>Corrección de los fallos</h2>
            ${run.items.map((item, index) => {
              const q = bank.get(item.id), answer = run.answers[index];
              return !answer.correct && q ? `<details class="guided-example"><summary>${questionPrompt(q.e)}</summary>
                <div class="guided-example-body">${context(q, route)}${correction(q, answer)}
                <p><b>Tu respuesta</b> ${inline(q.o[answer.choice])}</p></div></details>` : "";
            }).join("")}</section>` : ""}`, dispatch);
      }

      function quickReview() {
        display(`${overviewButton()}<header class="guided-header"><h1>Repaso rápido</h1>
          <p>${esc(topic.label)} · ${esc(topic.title)}</p></header>
          <section class="guided-review-card"><p>Ficha ${cardIndex + 1} de ${cards.length}</p>
          ${cardMarkup(cards[cardIndex])}
          ${actions(cardIndex > 0 ? button("Anterior", "previous-card") : "",
          cardIndex < cards.length - 1 ? button("Siguiente ficha", "next-card", "", true) : button("Volver al tema", "overview", "", true))}</section>`, dispatch);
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

