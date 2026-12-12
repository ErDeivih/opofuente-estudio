import * as progress from "./estudio-progreso.mjs";
import { explanationBlocks, glossaryLookup, mixTopics, searchKey, topicProgress, variants } from "./estudio-orientacion.mjs";
import { enableDownloads, downloadCommand, downloadSize, downloadAssets, megabytes } from "./estudio-descargas.mjs";
import { pendingQuestions, questionCoverage, questionKey } from "./estudio-recorrido.mjs";
import { createGuidedView } from "./estudio-tema-vista.mjs";
import { siguientePaso } from "./estudio-tema.mjs";
import "./estudio-pdf.mjs";

const main = document.querySelector("main");
const breadcrumb = document.querySelector("#breadcrumb");
const notification = document.querySelector("#notification");
const url = new URL("./estudio-datos/", import.meta.url);
const labels = { home: "Inicio", guided: "Temas", study: "Tests", review: "Repaso", exam: "Simulacros", agenda: "Convocatorias",
  cases: "Supuestos", "open-practice": "Práctica escrita", library: "Temario", priorities: "Qué estudiar", progress: "Mi progreso",
  session: "Sesión", results: "Corrección", downloads: "Descargas" };
const number = new Intl.NumberFormat("es-ES", { useGrouping: "always" });
const score = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });
const cached = new Map();
const practiceKey = "opofuente-practica-v1";
const packPracticeKey = "opofuente-practicas-descargables-v1";
const casePracticeKey = id => `opofuente-caso-${id}-v1`;
let directory, definitions, blockNames, session, result, noticeTimeout, countdown, activeView;
let cards = new Map();
let studyFilters;
let libraryChoice = { program: "tai-2026", blocks: {} };
let launchVersion = 0;
let busy = false;
let savedDownloads = new Map(), legacyDownload = false, packSelection = "", loadedPacks = false;
const android = location.hostname === "appassets.androidplatform.net";
let pcConnected = false;
let nativeLibrary = {};
const studyOnline = () => android ? pcConnected : navigator.onLine;
let checkingPc = false;
let pausedExam;

async function checkStudyConnection() {
  if (!android) { refreshDownloadConnection?.(); return; }
  if (checkingPc) return;
  checkingPc = true;
  try {
    const response = await fetch(new URL("./conexion-tablet.json", import.meta.url), { cache: "no-store" });
    if (!response.ok) return;
    const status = await response.json();
    const changed = status.connected !== pcConnected || status.complete !== nativeLibrary.complete;
    nativeLibrary = status;
    pcConnected = status.connected === true;
    if (status.updated && !session && ["home", "downloads"].includes(activeView) && !document.querySelector("dialog[open]")) {
      const applied = await fetch(new URL("./usar-biblioteca.json", import.meta.url), { cache: "no-store" });
      if (applied.ok && (await applied.json()).ready) { location.reload(); return; }
    }
    renderLibraryStatus();
    if (changed) refreshDownloadConnection?.();
  } catch { /* The downloaded library remains available. */ }
  finally { checkingPc = false; }
}

const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
const letter = i => "ABCD"[i] ?? "";
const gradable = p => Number.isInteger(p.c);
const usableForStudy = p => gradable(p) && p.keyState !== "sin_verificar";
const inStudyBank = p => usableForStudy(p) && !p.outsideProgram;
const button = (label, id, extra = "") => `<button type="button" class="button ${extra}" id="${id}">${label}</button>`;
const heading = (title, copy = "") =>
  `<div class="heading"><h1>${title}</h1>${copy ? `<p>${copy}</p>` : ""}</div>`;
const get = id => document.getElementById(id);

function notify(message) {
  clearTimeout(noticeTimeout);
  notification.textContent = message;
  noticeTimeout = setTimeout(() => { notification.textContent = ""; }, 4800);
}

function json(file, cache = true) {
  if (cache && cached.has(file)) return cached.get(file);
  const promise = fetch(new URL(file, url), cache ? {} : { cache: "no-cache" }).then(response => {
    if (!response.ok) throw Error("Este material necesita una conexión o una copia sin conexión.");
    return response.json();
  }).catch(error => {
    cached.delete(file);
    throw error;
  });
  if (cache) cached.set(file, promise);
  return promise;
}

async function questions(blocks = directory.blocks.map(b => b.id)) {
  if (studyOnline() || nativeLibrary.complete || !savedDownloads.size) {
    return (await Promise.all(directory.blocks.filter(b => blocks.includes(b.id)).map(b => json(b.file)))).flat();
  }
  const packs = await Promise.all([...savedDownloads.values()].filter(item => item.kind === "tema" || item.kind === "bloque")
    .map(item => json(item.file)));
  const rows = new Map(packs.flatMap(item => item.rows.map(q => [q.id, q])));
  return [...rows.values()].filter(q => blocks.includes(q.b));
}

function shuffle(items) {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function studySample(rows, count, prioritizeRecent = false) {
  if (count < 1) return [];
  const year = new Date().getFullYear();
  const ordered = prioritizeRecent === "official" ? [...rows].sort((a, b) =>
    Number(b.proof === "oficial") - Number(a.proof === "oficial") ||
    (b.year || 0) - (a.year || 0) ||
    Number(Boolean(b.x)) - Number(Boolean(a.x)) || a.id.localeCompare(b.id)) : prioritizeRecent ? rows.map(p => {
    const age = Number.isInteger(p.year) ? Math.max(0, year - p.year) : null;
    const recency = age === null ? 1 : 0.6 + 1.4 * Math.exp(-age / 4);
    const weight = recency * (p.proof === "oficial" ? 1.25 : 1);
    return { p, order: -Math.log(1 - Math.random()) / weight };
  }).sort((a, b) => a.order - b.order).map(({ p }) => p) : shuffle(rows);
  const seen = new Set();
  return ordered.filter(p => {
    const key = questionKey(p);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).slice(0, count);
}

const masViews = ["exam", "agenda", "cases", "library", "priorities", "progress", "downloads"];
function setMain(view, html, focus = true) {
  if (activeView === "guided" && view !== "guided") guided.leave();
  activeView = view;
  if (breadcrumb) breadcrumb.textContent = labels[view] ?? "";
  closeMasSheet();
  document.querySelectorAll("#primary-nav [data-view]").forEach(btn => {
    if (btn.dataset.view === view) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  const masToggle = get("mas-toggle");
  if (masToggle) {
    if (masViews.includes(view)) masToggle.setAttribute("aria-current", "page");
    else masToggle.removeAttribute("aria-current");
  }
  main.innerHTML = html;
  if (focus) main.focus();
}

/* Tema claro/oscuro/automático y hoja «Más» (U2a, armazón). */
const themeKey = "opofuente-tema-v1";
function savedTheme() {
  try { return localStorage.getItem(themeKey) || "light"; } catch { return "light"; }
}
function applyTheme(value) {
  try { localStorage.setItem(themeKey, value); } catch { /* Solo cambia esta sesión. */ }
  if (value === "light" || value === "dark") document.documentElement.dataset.theme = value;
  else document.documentElement.removeAttribute("data-theme");
  document.querySelectorAll('input[name="of-theme"]').forEach(input => { input.checked = input.value === value; });
}
function openMasSheet() {
  const sheet = get("mas-sheet"), toggle = get("mas-toggle");
  if (!sheet || !sheet.hidden) return;
  sheet.hidden = false;
  toggle?.setAttribute("aria-expanded", "true");
  document.querySelector(".shell-bar")?.toggleAttribute("inert", true);
  main.toggleAttribute("inert", true);
  get("primary-nav")?.toggleAttribute("inert", true);
  get("mas-close")?.focus();
}
function closeMasSheet(restoreFocus = false) {
  const sheet = get("mas-sheet"), toggle = get("mas-toggle");
  if (!sheet || sheet.hidden) return;
  sheet.hidden = true;
  toggle?.setAttribute("aria-expanded", "false");
  document.querySelector(".shell-bar")?.toggleAttribute("inert", false);
  main.toggleAttribute("inert", false);
  get("primary-nav")?.toggleAttribute("inert", false);
  if (restoreFocus) toggle?.focus();
}

/* Señal de sesión U4 (contrato-u4.md): B pone lectura/enfoque; C, practica/examen. */
function setSesion(valor) {
  if (valor) document.body.dataset.sesion = valor;
  else delete document.body.dataset.sesion;
}

function metrics(entries) {
  return `<dl class="metrics">${entries.map(([label, value]) =>
    `<div><dt>${label}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
}

/* Semana de estudio (U2a en Inicio; U4-C la traslada a Mi progreso). */
function weekPanel(extraDays = []) {
  const now = new Date();
  const dayNames = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
  const mondayOffset = (now.getDay() + 6) % 7;
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - mondayOffset);
  const activeDays = new Set([...cards.values()].map(card => card.updated).concat(extraDays).filter(Boolean)
    .map(ts => madridDay.format(new Date(ts))));
  const week = Array.from({ length: 7 }, (_, i) => {
    const date = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i);
    return { label: dayNames[i], day: date.getDate(), done: activeDays.has(madridDay.format(date)), today: i === mondayOffset };
  });
  let streak = 0;
  for (let i = mondayOffset; i >= 0 && week[i].done; i--) streak++;
  if (!streak) for (let i = mondayOffset - 1; i >= 0 && week[i].done; i--) streak++;
  const todayStr = madridDay.format(now);
  const todayCount = [...cards.values()].filter(card => card.updated && madridDay.format(new Date(card.updated)) === todayStr).length;
  const icoCheck = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg>`;
  return `<section class="panel pad gap" id="semana">
      <div class="split wrap"><h2>Esta semana</h2><span class="label">${streak ? `${streak} ${streak === 1 ? "día seguido" : "días seguidos"}` : "Sin racha aún"}</span></div>
      <div class="week gap">${week.map(day => `<div class="day">${day.label}<b class="${day.done ? "done " : ""}${day.today ? "today" : ""}"${day.done ? ' aria-label="Día de estudio"' : ""}>${day.done ? icoCheck : day.day}</b></div>`).join("")}</div>
      <div class="split gap"><strong>Objetivo diario</strong><span class="sub">${todayCount} de 15 tarjetas activas hoy</span></div>
      <div class="tight"><progress aria-label="Objetivo diario" value="${Math.min(todayCount, 15)}" max="15"></progress></div>
    </section>`;
}

function packPractices() {
  try { return JSON.parse(localStorage.getItem(packPracticeKey)) || {}; }
  catch { return {}; }
}

const packStateKey = (id, short) => short ? `${id}:15` : id;

function packPractice(pack, short = false) {
  const saved = packPractices()[packStateKey(pack.id, short)];
  return saved?.questionIds?.[saved.index] ? saved : null;
}

function savedPractice() {
  try {
    const saved = JSON.parse(localStorage.getItem(practiceKey));
    if (saved?.state?.mode === "study" &&
        Number.isInteger(saved.state.index) &&
        (saved.state.questionIds?.[saved.state.index] || saved.state.questions?.[saved.state.index]?.id)) return saved.state;
  } catch { /* La práctica también funciona con el almacenamiento bloqueado. */ }
  return null;
}

function savePractice(state) {
  if ((!state.packId && !state.caseId && state.mode !== "study") || state.correctionReplay || state.packRetry) return;
  try {
    const { id, mode, title, questions, index, answers, continuous, completed, compact, recall, recallShown, mix, denom, context, guide, packId, packFile,
      newOnly, rememberIds, topicPractice, consulted, pdfZoom, pdfPinned, pdfClosed } = state;
    const saved = { id, mode, title, index, answers, continuous, completed, compact, recall, recallShown,
      mix, denom, context, guide, newOnly, rememberIds, topicPractice, consulted, pdfZoom, pdfPinned, pdfClosed,
      ratings: {}, savedAt: Date.now(), packShort: Boolean(state.packShort), caseReturn: state.caseReturn };
    if (packId) {
      const packStates = packPractices();
      packStates[packStateKey(packId, state.packShort)] = { ...saved, packId, packFile, questionIds: questions.map(q => q.id) };
      localStorage.setItem(packPracticeKey, JSON.stringify(packStates));
      return;
    }
    if (state.caseId) {
      localStorage.setItem(casePracticeKey(state.caseId), JSON.stringify({ ...saved, caseId: state.caseId, questionIds: questions.map(q => q.id) }));
      return;
    }
    if (newOnly || rememberIds) saved.questionIds = questions.map(q => q.id);
    else saved.questions = questions;
    localStorage.setItem(practiceKey, JSON.stringify({ state: saved }));
  } catch { /* El progreso de respuestas se guarda por separado. */ }
}

function clearSavedPractice(state) {
  if (state.packId) {
    const stored = packPractices();
    const key = packStateKey(state.packId, state.packShort);
    if (stored[key]?.id === state.id) {
      delete stored[key];
      try { localStorage.setItem(packPracticeKey, JSON.stringify(stored)); } catch { /* Almacenamiento bloqueado. */ }
    }
    return;
  }
  if (state.caseId) {
    try { localStorage.removeItem(casePracticeKey(state.caseId)); } catch { /* Almacenamiento bloqueado. */ }
    return;
  }
  if (state.mode !== "study" || savedPractice()?.id !== state.id) return;
  try { localStorage.removeItem(practiceKey); } catch { /* Almacenamiento bloqueado. */ }
}

async function home() {
  setSesion(null);
  const due = [...cards.values()].filter(card => progress.isDue(card)).length;
  const resumePack = [...savedDownloads.values()].flatMap(item => [packPractice(item), packPractice(item, true)]).filter(Boolean)
    .sort((a, b) => b.savedAt - a.savedAt)[0];
  const standard = savedPractice();
  const saved = (resumePack?.savedAt ?? 0) > (standard?.savedAt ?? 0) ? resumePack : standard;
  let paso = { programa: libraryChoice.program, temaId: null, temaLabel: null, apartadoId: null,
    tipo: "elegir", etiqueta: "Elegir tema", detalle: "" };
  let estudios = [];
  try {
    estudios = await progress.allGuidedStudies();
    paso = siguientePaso(libraryChoice.program, estudios, directory?.pdfTopics ?? []);
  } catch { /* Sin progreso guiado legible: Inicio usa la práctica guardada o el estado vacío. */ }
  const pasoTema = paso.temaId ? directory.pdfTopics?.find(t => t.id === paso.temaId) ?? null : null;
  let apartadoTexto = "";
  if (paso.temaId && paso.apartadoId && pasoTema) {
    try {
      const pack = guidedPack(pasoTema);
      if (pack) {
        const sections = (await json(pack.file)).guided?.sections ?? [];
        const idx = sections.findIndex(s => s.id === paso.apartadoId);
        if (idx >= 0) apartadoTexto = `Apartado ${idx + 1} de ${sections.length} · ${sections[idx].title}`;
      }
    } catch { /* El detalle de B basta si el paquete no abre. */ }
  }
  const programaIds = new Set((directory.pdfTopics ?? []).filter(t => t.program === libraryChoice.program).map(t => t.id));
  const guidedTs = estudios.filter(row => programaIds.has(row?.id) && row.updated)
    .reduce((max, row) => Math.max(max, row.updated), 0);
  const guidedPrimary = Boolean(paso.temaId) && (!saved || (saved.savedAt ?? 0) <= guidedTs);
  const now = new Date();
  const fecha = civilDate.format(now).replace(/^\p{L}/u, c => c.toUpperCase());
  const programLabel = libraryChoice.program === "cyl-soporte-2026" ? "Soporte CyL" : "TAI · C1";
  const icoBookmark = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>`;
  const icoArrow = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12h18m-7-7 7 7-7 7"/></svg>`;
  const icoList = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1"/></svg>`;
  const icoCards = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 8h14v12H7zM3 16V4h14M11 12h6m-6 4h3"/></svg>`;
  const icoChevron = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>`;
  const art = `<svg class="art" viewBox="0 0 340 310" fill="none" aria-hidden="true">
    <circle cx="209" cy="169" r="127" fill="#23594b"/><circle cx="208" cy="168" r="147" stroke="#60917b" stroke-dasharray="2 6"/>
    <circle cx="118" cy="94" r="40" fill="#daef9e"/><path d="M10 162h118M1 170h94M255 73h71m-55-8h58M38 115h50" stroke="#548575"/>
    <path d="M231 88V21" stroke="#d6e5bb" stroke-width="2"/><path d="M232 22q20-9 42 0v22q-23-8-42 0" fill="#d8f39c"/>
    <path d="M92 135h284v158H92z" fill="#0c382f"/><path d="m70 135 161-61 161 61Z" fill="#e2edca"/>
    <path d="m95 130 136-50 136 50Z" fill="#326654"/><path d="m117 126 114-41 114 41Z" fill="#95b598"/>
    <circle cx="231" cy="110" r="14" fill="#e2edca" stroke="#23594b" stroke-width="3"/>
    <path d="M77 138h320v7H77zm9 10h300v9H86z" fill="#a8c6a9"/>
    <path d="M86 274h300v7H86zm-10 9h304v7H76zm-10 9h300v7H66zm-10 9h300v9H56z" fill="#a9c5a5"/>
    <path d="M0 310q44-55 94-17 42-5 63 17" fill="#3d7963"/></svg>`;
  const detallePaso = [apartadoTexto, paso.detalle].filter(Boolean)
    .filter((value, i, all) => all.indexOf(value) === i).join(" · ");
  const btnExam = pausedExam
    ? `<button type="button" class="action soft" id="resume-exam">Continuar simulacro guardado ${icoArrow}</button>` : "";
  const btnIndex = pasoTema
    ? `<button type="button" class="action link" id="home-index">${icoList} Índice del tema</button>` : "";
  const feature = guidedPrimary ? `
    <section class="feature gap">${art}<div class="feature-copy">
      <p class="eyebrow row">${icoBookmark} Continúa donde lo dejaste</p>
      <h2 class="space">${esc(pasoTema.title)}</h2>
      ${detallePaso ? `<p class="tight sub">${esc(detallePaso)}</p>` : ""}
      <div class="gap row"><button type="button" class="action lime" id="resume-guided">${esc(paso.etiqueta)} ${icoArrow}</button>${btnExam || btnIndex}</div>
    </div></section>` : saved ? `
    <section class="feature gap">${art}<div class="feature-copy">
      <p class="eyebrow row">${icoBookmark} Continúa donde lo dejaste</p>
      <h2 class="space">${esc(saved.title)}</h2>
      <p class="tight sub">Pregunta ${saved.index + 1} de la tanda guardada</p>
      <div class="gap row">
        <button type="button" class="action lime" id="resume-practice">Continuar · pregunta ${saved.index + 1} ${icoArrow}</button>${btnExam || btnIndex}
      </div>
    </div></section>` : pausedExam ? `
    <section class="feature gap">${art}<div class="feature-copy">
      <p class="eyebrow row">${icoBookmark} Continúa donde lo dejaste</p>
      <h2 class="space">Simulacro en curso</h2>
      <div class="gap row"><button type="button" class="action lime" id="resume-exam">Continuar simulacro ${icoArrow}</button></div>
    </div></section>` : `
    <section class="feature gap">${art}<div class="feature-copy">
      <p class="eyebrow row">${icoBookmark} Empieza tu estudio</p>
      <h2 class="space">Elige un tema y lee por apartados</h2>
      <p class="tight sub">${paso.detalle ? esc(paso.detalle) : libraryChoice.program === "cyl-soporte-2026" ? "Lectura guiada con un control con preguntas del apartado." : "Lectura guiada con un control de 5 preguntas al final de cada apartado."}</p>
      <div class="gap row"><button type="button" class="action lime" data-go="guided">${esc(paso.etiqueta)} ${icoArrow}</button></div>
    </div></section>`;
  setMain("home", `
  <div class="of-home">
    <div class="split wrap"><div><p class="eyebrow">${esc(fecha)}</p><h1>Tu estudio de hoy</h1></div><button type="button" class="label" id="home-program" aria-label="Cambiar de programa (actual: ${esc(programLabel)})">${esc(programLabel)}</button></div>
    ${feature}
    ${due ? `<div class="panel tight"><button type="button" class="tile" id="home-review">
      <span class="symbol amber">${icoCards}</span>
      <span class="grow"><strong>Repasar pendientes (${number.format(due)})</strong><small>Repaso programado para hoy</small></span>
      ${icoChevron}
    </button></div>` : ""}
  </div>`);
  if (due) get("home-review").onclick = () => go("review");
  if (get("home-program")) get("home-program").onclick = () => {
    libraryChoice.program = libraryChoice.program === "cyl-soporte-2026" ? "tai-2026" : "cyl-soporte-2026";
    home();
  };
  if (pausedExam && get("resume-exam")) get("resume-exam").onclick = resumeExam;
  if (guidedPrimary && pasoTema) get("resume-guided").onclick = () => guided.open(paso.temaId, true);
  if (get("home-index")) get("home-index").onclick = () => guided.open(paso.temaId, false);
  if (saved && get("resume-practice")) get("resume-practice").onclick = async () => {
    if (saved.packId) return startDownloadTest(savedDownloads.get(saved.packId), saved.packShort, saved);
    const stamp = ++launchVersion;
    try {
      const byId = saved.questionIds && new Map((await questions()).map(q => [q.id, q]));
      if (stamp !== launchVersion) return;
      const rows = byId ? saved.questionIds.map(id => byId.get(id)) : saved.questions;
      if (rows.some(q => !q)) {
        clearSavedPractice(saved);
        home();
        return notify("El banco se ha actualizado. Empieza otra tanda para continuar desde tu progreso.");
      }
      session = { ...saved, questions: rows };
      renderSession(true, Number.isInteger(saved.answers[saved.index]));
    } catch (error) { if (stamp === launchVersion) notify(error.message); }
  };
}

const option = (value, text) => `<option value="${esc(value)}">${esc(text)}</option>`;
const blockOptions = () => option("", "Todos los bloques") + directory.blocks.map(b => option(b.id, b.name)).join("");
const countOptions = (numbers, selected = numbers[0]) => numbers.map(n =>
  `<option value="${n}" ${n === selected ? "selected" : ""}>${n}</option>`).join("");

function keyTag(exam) {
  return exam.keyStatus === "definitiva" ? " · plantilla definitiva del tribunal" :
    exam.keyStatus === "provisional" ? " · plantilla provisional" :
    exam.keyStatus === "fuente" ? (exam.keyOrigin === "editorial" ? " · solucionario editorial" : " · clave cotejada con el tribunal") :
    exam.keyStatus === "propuesta" ? " · solución propuesta (no es plantilla)" : "";
}

const civilDate = new Intl.DateTimeFormat("es-ES", { dateStyle: "long", timeZone: "Europe/Madrid" });
const madridDay = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Madrid", dateStyle: "short" });
const dayLabel = day => /^\d{4}-\d{2}-\d{2}$/.test(day ?? "") ?
  civilDate.format(new Date(day + "T12:00:00Z")) : day;
const external = (href, name) => href?.startsWith("https://") ?
  `<a class="source" href="${esc(href)}" target="_blank" rel="noopener">${esc(name)}</a>` : "";

function agenda() {
  const data = directory.convocatorias;
  const today = madridDay.format(new Date());
  setMain("agenda", heading("Convocatorias") + `<div class="of-extras">
    <div class="agenda-list">
      ${data.events.map(event => {
        const status = today < event.start ? "Próxima inscripción" : today <= event.end ? "Inscripción abierta" : "Inscripción cerrada";
        const statusClass = today < event.start ? "is-next" : today <= event.end ? "is-open" : "is-closed";
        return `<section class="panel">
          <div class="agenda-heading"><h2>${esc(event.title)}</h2><span class="agenda-status ${statusClass}">${status}</span></div>
          <dl class="agenda-dates">
            <div><dt>Apertura</dt><dd>${esc(dayLabel(event.start))}</dd></div>
            <div><dt>Cierre</dt><dd>${esc(dayLabel(event.end))}</dd></div>
            <div><dt>Examen</dt><dd>${esc(dayLabel(event.examDate) || "Fecha por confirmar")}</dd></div>
            <div><dt>Plazas</dt><dd>${number.format(event.places)}</dd></div>
          </dl>
          ${event.format ? `<p class="muted">${esc(event.format)}</p>` : ""}
          <div class="actions">
            ${today >= event.start && today <= event.end && event.apply?.startsWith("https://") ? `<a class="button primary" href="${esc(event.apply)}" target="_blank" rel="noopener">${esc(event.applyLabel || "Inscribirse")}</a>` : ""}
            ${external(event.deadlineSource, "Plazo oficial")}
            ${external(event.notice, event.noticeLabel || "Convocatoria")}
            ${external(event.guide, "Guía de inscripción del INAP")}
            ${external(event.follow, event.followLabel || "Seguimiento")}
          </div>
        </section>`;
      }).join("")}
      <section class="panel">
        <h2>Castilla y León</h2>
        <ul class="agenda-sources">${data.sources.map(source => `<li>${external(source.url, source.title)}</li>`).join("")}</ul>
      </section>
      <p class="muted">Fuentes consultadas el ${esc(dayLabel(data.checked))}.</p>
    </div></div>`);
}

function examArchive(form) {
  const entries = [...directory.exams, ...(directory.convocatorias?.archive ?? [])].map(exam => ({
    ...exam, year: (/^\d{4}/.exec(exam.date ?? "") || /\b(?:19|20)\d{2}\b/.exec(exam.title))?.[0],
    query: searchKey(`${exam.title} ${exam.organizer ?? ""} ${exam.date ?? ""}`),
  })).sort((a, b) => (b.year ?? "").localeCompare(a.year ?? "") || a.title.localeCompare(b.title, "es"));
  const years = [...new Set(entries.map(exam => exam.year).filter(Boolean))];
  const filter = get("archive-form");
  filter.elements.year.innerHTML = option("", "Todos los años") + years.map(year => option(year, year)).join("");
  const results = get("archive-results");
  const status = get("archive-count");
  const pageSize = 18;
  let visible = pageSize;
  function render() {
    const terms = searchKey(filter.elements.query.value).split(" ").filter(Boolean);
    const year = filter.elements.year.value;
    const onlyKeys = filter.elements.keys.checked;
    const matches = entries.filter(exam => (!year || exam.year === year) &&
      (!onlyKeys || (exam.keyOrigin !== "editorial" && exam.keyUrl?.startsWith("https://"))) &&
      terms.every(term => exam.query.includes(term)));
    status.textContent = matches.length ? `${number.format(matches.length)} ${matches.length === 1 ? "resultado" : "resultados"}` : "No hay exámenes para esos filtros.";
    results.innerHTML = matches.slice(0, visible).map((exam, index) => `
      <article class="archive-item">
        <div class="archive-info"><h3 id="archive-title-${index}">${esc(exam.title)}</h3>
          <p class="muted">${[dayLabel(exam.date) || exam.year, exam.organizer,
            exam.count ? `${number.format(exam.count)} preguntas disponibles` : exam.openCaseIds?.length ? "Práctica escrita" : "Consulta de documentos"]
            .filter(Boolean).map(esc).join(" · ")}</p>
        <div class="archive-links">
          ${external(exam.sourceUrl, exam.sourceUrl === exam.keyUrl
            ? (exam.keyStatus === "provisional" ? "Cuadernillo con respuestas provisionales" : "Cuadernillo con respuestas")
            : "Cuadernillo o fuente")}
          ${exam.sourceUrl === exam.keyUrl ? "" : external(exam.keyUrl, exam.keyOrigin === "editorial" ? "Referencia de las respuestas" :
            exam.keyStatus === "provisional" ? "Plantilla provisional" : "Plantilla")}
          ${external(exam.decisionUrl, "Resolución posterior")}
        </div></div>
        <div class="archive-actions">
          ${exam.count ? `<button type="button" class="button quiet" aria-describedby="archive-title-${index}" data-exam-choice="${esc(exam.id)}">${exam.keyOrigin === "editorial" ? "Practicar" : "Seleccionar"}</button>` : ""}
          ${(exam.openCaseIds ?? []).map(id => {
            const practice = directory.openCases?.find(item => item.id === id);
            return practice ? `<button type="button" class="button quiet" aria-describedby="archive-title-${index}" data-archive-practice="${esc(id)}">${esc(exam.openCaseIds.length === 1 ? "Practicar" : practice.title.replace(/^.*? · /, ""))}</button>` : "";
          }).join("")}
        </div>
      </article>`).join("") + (visible < matches.length
        ? '<button type="button" class="button" id="archive-more">Ver más exámenes</button>' : "");
  }
  filter.onsubmit = event => {
    event.preventDefault();
    visible = pageSize;
    render();
    (results.querySelector(".archive-item button, .archive-item a") || status).focus();
  };
  filter.oninput = () => {
    visible = pageSize;
    render();
  };
  results.onclick = event => {
    if (event.target.closest("#archive-more")) {
      const start = visible;
      visible += pageSize;
      render();
      const next = results.querySelectorAll(".archive-item")[start];
      next?.querySelector("button, a")?.focus();
      return;
    }
    const practice = event.target.closest("[data-archive-practice]");
    if (practice) {
      go("cases");
      openPractice(practice.dataset.archivePractice);
      return;
    }
    const selected = event.target.closest("[data-exam-choice]");
    if (!selected) return;
    const exam = entries.find(item => item.id === selected.dataset.examChoice);
    if (exam?.keyOrigin === "editorial") {
      startPaperStudy(exam);
      return;
    }
    form.elements.origin.value = selected.dataset.examChoice;
    form.elements.origin.onchange();
    form.elements.origin.focus({ preventScroll: true });
    form.scrollIntoView({ block: "start" });
  };
  render();
}

function startPaperStudy(exam) {
  go("study");
  return loadSession("study", async () => ({ title: exam.title, rows: (await questions(exam.blocks))
    .filter(q => q.exam === exam.id && usableForStudy(q)).sort((a, b) => a.examOrder - b.examOrder) }));
}

function matchesStudyScope(block, topic, scope) {
  if (scope === "tai") return /^b[1-4]$/.test(block);
  if (scope === "cyl") return topic?.startsWith("cyl-soporte-2026-");
  if (scope === "technical") return block === "c1" && /^b[2-4]-/.test(topic ?? "");
  return true;
}

function studyTopicOptions(available) {
  const groups = new Map();
  for (const entry of directory.topics) {
    if (!available.has(entry.id)) continue;
    const pdf = pdfTopicFor(entry.id);
    const group = pdf?.program === "tai-2026" ? `TAI 2026 · Bloque ${entry.id[1]}` :
      pdf?.program === "cyl-soporte-2026" ? "Soporte informático · Castilla y León" : "Otras convocatorias";
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(option(entry.id, pdf ? `${pdf.label} · ${pdf.title}` : entry.title));
  }
  return option("", "Todos los temas") + [...groups].map(([label, choices]) =>
    `<optgroup label="${esc(label)}">${choices.join("")}</optgroup>`).join("");
}

function studySetup() {
  setMain("study", heading("Tests") + `
    <form id="study-form" class="panel pr-setup">
      <div class="form-grid">
        <label class="field">Programa<select name="scope">${option("", "Todos los programas")}${option("tai", "TAI 2026")}
          ${option("cyl", "Soporte informático · Castilla y León")}${option("technical", "Tecnología de otros exámenes C1")}</select></label>
        <label class="field">Tema<select name="topic">${option("", "Todos los temas")}</select></label>
        <label class="field">Cantidad<select name="count">${[15, 30, 50, 80].map(n =>
          option(n, `${n} preguntas`)).join("")}${option("continua", "Todas las pendientes")}</select></label>
      </div>
      <details class="study-more">
        <summary>Personalizar test</summary>
        <div class="form-grid">
          <label class="field">Bloque<select name="block">${blockOptions()}</select></label>
          <label class="field">Concepto<select name="tag">${option("", "Todos los conceptos")}</select></label>
          <label class="field">Preguntas<select name="queue">${option("new", "Solo nuevas")}${option("due", "Repaso pendiente")}${option("all", "Cualquiera")}</select></label>
          <label class="field">Presentación<select name="presentation">${option("test", "Test con corrección inmediata")}${option("cards", "Tarjetas rápidas")}
            ${option("recall", "Recordar antes de ver las opciones")}</select></label>
          <label class="field">Orden<select name="order">${option("official", "Oficiales y recientes primero")}${option("recent", "Ponderar exámenes recientes")}
            ${option("mix", "Alternar temas")}${option("random", "Aleatorio sin prioridad")}</select></label>
        </div>
        <div class="actions">
          <label><input name="explained" type="checkbox"> Solo preguntas con explicación</label>
          <label><input name="theory" type="checkbox"> Solo preguntas con PDF del tema</label>
        </div>
        <p class="muted bank-coverage" id="bank-coverage"></p>
        <button type="button" class="button quiet" id="study-pack" hidden>Descargar selección</button>
      </details>
      <div class="actions"><button class="button primary" id="study-start">Empezar test</button><small id="available-count" aria-live="polite"></small></div>
    </form>`);
  const form = get("study-form");
  const { block, topic, tag, explained, theory, scope, count: size, order, presentation, queue } = form.elements;
  let pool;
  const baseRows = (rows, data) => rows.filter(p => inStudyBank(p) &&
    matchesStudyScope(p.b, p.t, data.get("scope")) &&
    (!data.get("block") || p.b === data.get("block")) &&
    (!data.get("topic") || p.t === data.get("topic")) &&
    (!data.get("tag") || p.tags?.includes(data.get("tag"))));
  const filtered = (rows, bank, data) => {
    const candidates = rows.filter(p => (!data.get("explained") || p.x) && (!data.get("theory") || questionPdfTopic(p)));
    if (data.get("queue") === "new") return pendingQuestions(candidates, bank, cards);
    if (data.get("queue") === "due") return candidates.filter(p => cards.get(p.id) && progress.isDue(cards.get(p.id)));
    return candidates;
  };
  function showActualCount() {
    if (!pool) return;
    const data = new FormData(form);
    const selected = baseRows(pool, data);
    const remaining = new Set(filtered(selected, pool, data).map(questionKey)).size;
    const coverage = questionCoverage(selected, questionPdfTopic, sectionForQuestion);
    get("available-count").textContent = `${number.format(remaining)} ${queue.value === "new" ? "nuevas" : "disponibles"}`;
    get("bank-coverage").textContent = coverage.total ?
      `${number.format(coverage.pdf)} de ${number.format(coverage.total)} preguntas tienen PDF del tema · ${number.format(coverage.linked)} con apartado enlazado · ${number.format(coverage.suggested)} con salto sugerido` : "";
    get("study-start").disabled = !remaining;
  }
  function updateFilters() {
    const available = (directory.studyIndex ?? []).filter(([b, t, , x, related]) =>
      matchesStudyScope(b, t, scope.value) && (!explained.checked || x) && (!theory.checked || related));
    const blocks = new Set(available.map(row => row[0]));
    const chosenBlock = block.value;
    block.innerHTML = option("", "Todos los bloques") + directory.blocks.filter(b => blocks.has(b.id))
      .map(b => option(b.id, b.name)).join("");
    if (blocks.has(chosenBlock)) block.value = chosenBlock;
    const rows = available.filter(([b, , , x, related]) =>
      (!block.value || block.value === b) && (!explained.checked || x) && (!theory.checked || related));
    const topics = new Set(rows.map(row => row[1]).filter(Boolean));
    const chosenTopic = topic.value;
    topic.innerHTML = studyTopicOptions(topics);
    if (topics.has(chosenTopic)) topic.value = chosenTopic;
    topic.disabled = !topics.size;
    const scoped = rows.filter(([, t]) => !topic.value || t === topic.value);
    const tags = new Set(scoped.flatMap(([, , values]) => values).filter(value => {
      const assigned = directory.tagTopics?.[value] ?? "";
      if (topic.value && assigned) return topic.value.startsWith("cyl-") ||
        (assigned.includes("-") ? assigned === topic.value : topic.value.startsWith(assigned + "-"));
      return !block.value || !assigned || ["c1", "cyl", "sin"].includes(block.value) || assigned.split("-")[0] === block.value;
    }));
    const chosenTag = tag.value;
    tag.innerHTML = option("", tags.size ? "Todos los conceptos" : "Sin conceptos en esta selección") +
      Object.entries(directory.tags).filter(([id]) => tags.has(id)).map(([k, v]) => option(k, v)).join("");
    if (tags.has(chosenTag)) tag.value = chosenTag;
    tag.disabled = !tags.size;
    const count = scoped.filter(([, , tags]) => !tag.value || tags.includes(tag.value))
      .reduce((sum, row) => sum + row[5], 0);
    get("available-count").textContent = `${number.format(count)} preguntas disponibles`;
    get("study-start").disabled = !count;
    const topicPack = topic.value && pdfTopicFor(topic.value);
    const packId = topicPack ? `tema-${topicPack.id}` : block.value && `bloque-${block.value}`;
    const download = get("study-pack");
    download.hidden = android || !packId || !directory.downloads?.some(pack => pack.id === packId);
    download.dataset.packGo = packId || "";
    download.textContent = topicPack ? "Descargar el tema completo" : "Descargar el bloque completo";
    const full = size.querySelector('[value="continua"]');
    full.textContent = queue.value === "new" ? "Todas las pendientes" : "Todas las disponibles";
    showActualCount();
  }
  if (studyFilters) {
    scope.value = studyFilters.get("scope");
    size.value = studyFilters.get("count");
    order.value = studyFilters.get("order");
    queue.value = studyFilters.get("queue") || "new";
    presentation.value = studyFilters.get("presentation");
    explained.checked = studyFilters.has("explained");
    theory.checked = studyFilters.has("theory");
    for (const element of [block, topic, tag]) {
      updateFilters();
      const saved = studyFilters.get(element.name);
      if (Array.from(element.options).some(option => option.value === saved)) element.value = saved;
    }
  }
  updateFilters();
  questions().then(rows => {
    if (!form.isConnected) return;
    pool = rows;
    showActualCount();
  }).catch(() => { /* La selección sigue disponible para los paquetes guardados. */ });
  form.addEventListener("change", () => {
    updateFilters();
    studyFilters = new FormData(form);
  });
  form.onsubmit = e => {
    e.preventDefault();
    const data = new FormData(form);
    studyFilters = data;
    loadSession("study", async () => {
      const chosen = data.get("block");
      const bank = pool ?? await questions();
      const rows = filtered(baseRows(bank, data), bank, data);
      const full = data.get("count") === "continua";
      const count = full ? rows.length : Number(data.get("count"));
      const order = data.get("order");
      const presentation = data.get("presentation");
      const name = pdfTopicFor(data.get("topic"))?.title ?? directory.topics.find(t => t.id === data.get("topic"))?.title ??
        directory.blocks.find(b => b.id === chosen)?.name;
      return { title: name || "Test de estudio", newOnly: data.get("queue") === "new", rememberIds: full,
        compact: presentation !== "test", recall: presentation === "recall", mix: order === "mix",
        rows: order === "mix" ? mixTopics(studySample(rows, rows.length, true), count) :
          studySample(rows, count, order === "official" ? "official" : order === "recent") };
    });
  };
}

/* Defecto por programa (indice.json → convocatorias: TAI 120 min −1/3; CyL 97 min −1/4). */
const formatoSimulacro = () => libraryChoice.program === "cyl-soporte-2026"
  ? { minutes: 97, denom: 4 } : { minutes: 120, denom: 3 };

function examSetup() {
  const formato = formatoSimulacro();
  setMain("exam", heading("Simulacro cronometrado", "Puedes cambiar o dejar en blanco las respuestas hasta que entregues.") + `<div class="of-extras">
    <form id="exam-form" class="panel">
      <div class="form-grid">
        <label class="field span-two">Origen<select name="origin">
          ${option("", "Preguntas aleatorias con clave oficial")}
          <optgroup label="Convocatorias · preguntas disponibles">${directory.exams.map(e => option(e.id, `${e.title} (${e.count})${keyTag(e)}${e.programTopics ? ` · programa de ${e.programTopics} temas` : ""}`)).join("")}</optgroup>
        </select></label>
        <label class="field" id="exam-block">Bloque<select name="block">${blockOptions()}</select></label>
        <label class="field" id="exam-length">Preguntas<select name="count">${countOptions([15, 30, 50, 80], 80)}</select></label>
        <label class="field">Duración (minutos)<input name="minutes" type="number" min="1" max="240" value="${formato.minutes}" required></label>
        <label class="field">Penalización por fallo<select name="denom">${[[3, "−1/3 de un acierto"], [4, "−1/4 de un acierto"], [2, "−1/2 de un acierto"], [0, "Sin penalización"]].map(([value, label]) => `<option value="${value}"${value === formato.denom ? " selected" : ""}>${label}</option>`).join("")}</select></label>
      </div>
      <div class="actions"><button class="button primary">Iniciar simulacro</button></div>
      <p class="muted" id="exam-note" aria-live="polite">Preguntas con clave oficial del banco.</p>
    </form>
    <details class="panel exam-archive">
      <summary>Buscar exámenes en el archivo</summary>
      <form id="archive-form" class="archive-filters">
        <label class="field">Organismo o examen<input type="search" name="query" enterkeyhint="search"></label>
        <label class="field">Año<select name="year"></select></label>
        <label><input type="checkbox" name="keys"> Con plantilla enlazada</label>
      </form>
      <p class="muted" id="archive-count" role="status" tabindex="-1"></p>
      <div id="archive-results"></div>
    </details></div>`);
  const form = get("exam-form");
  form.elements.origin.onchange = () => {
    const official = Boolean(form.elements.origin.value);
    get("exam-block").hidden = official;
    get("exam-length").hidden = official;
    const chosen = directory.exams.find(paper => paper.id === form.elements.origin.value);
    const formato = formatoSimulacro();
    form.elements.minutes.value = chosen?.minutes ?? formato.minutes;
    form.elements.denom.value = String(chosen?.denom ?? formato.denom);
    get("exam-note").innerHTML = chosen ? [
      chosen.keyStatus ? `${chosen.keyOrigin === "editorial" ? "Clave" : "Plantilla"}: ${esc(keyTag(chosen).replace(" · ", ""))}.` : "",
      chosen.annulled?.length ? `Anuladas: ${esc(chosen.annulled.join(", "))}.` : "",
      chosen.reserveUsed?.length ? `Reservas activadas: ${esc(chosen.reserveUsed.join(", "))}.` : "",
      chosen.simulationNote ? esc(chosen.simulationNote) :
        chosen.excluded ? `${number.format(chosen.excluded)} preguntas apartadas en la revisión editorial.` : "",
      chosen.denom == null || !chosen.minutes ? "Los campos sin dato oficial usan valores ajustables." : "",
      external(chosen.sourceUrl, chosen.sourceUrl === chosen.keyUrl ? "Cuadernillo con respuestas" : "Cuestionario o fuente"),
      chosen.sourceUrl !== chosen.keyUrl ? external(chosen.keyUrl, chosen.keyOrigin === "editorial" ? "Referencia de las respuestas" : "Plantilla de respuestas") : "",
      external(chosen.decisionUrl, "Resolución posterior"),
    ].filter(Boolean).join(" ") : "Preguntas con clave oficial del banco.";
  };
  form.onsubmit = e => {
    e.preventDefault();
    const data = new FormData(form);
    loadSession("exam", async () => {
      const origin = directory.exams.find(exam => exam.id === data.get("origin"));
      const block = data.get("block");
      const editorial = new Set(directory.exams.filter(exam => exam.keyOrigin === "editorial").map(exam => exam.id));
      const rows = (await questions(origin?.blocks ?? (block ? [block] : undefined))).filter(p => {
        if (!origin) return p.proof === "oficial" && !editorial.has(p.exam);
        return p.exam === origin.id && (origin.keyOrigin === "editorial" ? usableForStudy(p) :
          p.proof === "oficial" || p.keyStatus === "provisional");
      });
      return {
        title: origin ? origin.title : "Simulacro",
        rows: origin ? rows.sort((a, b) => a.examOrder - b.examOrder) : studySample(rows, Number(data.get("count"))),
        denom: Number(data.get("denom")), duration: Number(data.get("minutes")),
      };
    });
  };
  examArchive(form);
}

function startQuickCards() {
  return loadSession("study", async () => {
    const rows = (await questions()).filter(p => usableForStudy(p) && p.x && !p.outsideProgram);
    const due = rows.filter(p => cards.has(p.id) && progress.isDue(cards.get(p.id)));
    const fresh = pendingQuestions(rows, rows, cards);
    const selected = studySample(due, fresh.length ? 5 : 15);
    const used = new Set(selected.map(p => p.studyKey || p.id));
    const next = studySample(fresh.filter(p => !used.has(questionKey(p))), 15 - selected.length, true);
    return { title: "Tarjetas rápidas", rows: [...next, ...selected], compact: true };
  });
}

function reviewSetup() {
  const all = [...cards.values()];
  const due = all.filter(c => progress.isDue(c));
  const wrong = all.filter(progress.needsRetry);
  const errata = all.filter(c => c.errata);
  const nada = !due.length && !wrong.length && !errata.length;
  setMain("review", heading("Repaso") + `
    <section class="panel pad pr-review">
      ${nada ? `<p>Todo al día: no tienes nada pendiente de repasar.</p>
      <div class="actions"><button type="button" class="button primary" id="review-home">Volver al estudio</button></div>` :
      `<div class="actions">
        ${due.length ? button(`Repasar pendientes (${number.format(due.length)})`, "due", "secondary") : ""}
        ${wrong.length ? button(`Repetir falladas (${number.format(wrong.length)})`, "mistakes", "primary") : ""}
        ${errata.length ? button(`Revisar erratas (${number.format(errata.length)})`, "errata", "secondary") : ""}
        ${button("Tarjetas rápidas", "review-cards", wrong.length ? "secondary" : "primary")}
      </div>`}
    </section>`);
  const start = (items, title) => loadSession("review", async () => {
    const blocks = items.every(c => directory.blocks.some(b => b.id === c.block)) ? [...new Set(items.map(c => c.block))] : undefined;
    const pool = (await questions(blocks)).filter(gradable);
    if (items.some(c => c.block === "casos")) {
      const cases = await json(directory.caseFile);
      pool.push(...cases.flatMap(c => c.questions).filter(gradable));
    }
    const references = new Map(pool.map(p => [p.id, p]));
    if (blocks && items.some(c => !references.has(c.id))) {
      for (const p of (await questions()).filter(gradable)) references.set(p.id, p);
    }
    const rows = items.sort((a, b) => Number(b.doubt) - Number(a.doubt) ||
      Number(a.card?.due ?? 0) - Number(b.card?.due ?? 0))
      .map(c => references.get(c.id)).filter(Boolean).slice(0, 50);
    return { title, rows };
  });
  if (get("due")) get("due").onclick = () => start(due, "Repaso programado");
  if (get("review-cards")) get("review-cards").onclick = startQuickCards;
  if (get("mistakes")) get("mistakes").onclick = () => start(wrong, "Preguntas falladas");
  if (get("errata")) get("errata").onclick = () => start(errata, "Revisión de erratas");
  if (get("review-home")) get("review-home").onclick = () => go("home");
}

const displayCase = item => item.number ? `Supuesto ${item.number} · ${item.studyTitle}` : item.studyTitle || item.title;
let lastCaseWritten = false;
let lastCaseTrack = "";
let lastCaseStatus = "pending";

function caseSetup() {
  setMain("cases", heading("Supuestos") + `<div class="of-extras">
    <div class="download-tabs" aria-label="Tipo de supuesto">
      <button type="button" class="button quiet" id="cases-test" aria-pressed="true">Tipo test</button>
      <button type="button" class="button quiet" id="cases-written" aria-pressed="false">Escritos</button>
    </div>
    <div class="case-filter"><label class="field" id="case-track-field">Itinerario<select id="case-track">
      <option value="">Todos</option><option value="desarrollo">II + III · Desarrollo</option><option value="sistemas">II + IV · Sistemas</option>
      <option value="cyl">Soporte CyL</option></select></label>
      <label class="field">Estado<select id="case-status"><option value="pending">Pendientes</option><option value="">Todos</option>
        <option value="done">Resueltos</option></select></label>
      <label class="field">Buscar<input id="case-search" type="search" placeholder="Número o materia"></label></div>
    <p class="muted bank-coverage" id="case-count"></p>
    <div id="case-results"></div></div>`);
  let written = false;
  let completed = {};
  const track = get("case-track"), term = get("case-search"), results = get("case-results");
  const status = get("case-status");
  track.value = lastCaseTrack;
  status.value = lastCaseStatus;
  const render = () => {
    const query = searchKey(term.value.trim());
    const ordinal = query.match(/^(?:supuesto\s+)?(\d+)$/)?.[1];
    const selected = track.value === "desarrollo" ? ["III", "II + III"] : track.value === "sistemas" ? ["IV", "II + IV"] : [track.value];
    const matched = (written ? directory.openCases : directory.cases).filter(item => item.count &&
      (written || !track.value || selected.includes(item.track || (item.category === "Soporte CyL" ? "cyl" : ""))) &&
      (ordinal ? item.number === Number(ordinal) : query.split(/\s+/).every(word => searchKey(displayCase(item)).includes(word))));
    const solved = item => completed[item.id] > 0;
    const done = matched.filter(solved).length;
    get("case-count").textContent = `${matched.length - done} pendientes · ${done} resueltos`;
    const rows = matched.filter(item => !status.value || solved(item) === (status.value === "done"));
    if (!written && selected.length === 2) {
      rows.sort((a, b) => Number(b.track === selected[1]) - Number(a.track === selected[1]));
    }
    results.innerHTML = rows.length ? `<div class="question-list">${rows.map(item =>
      `<button type="button" class="case-row${solved(item) ? " is-solved" : ""}" data-case="${esc(item.id)}"><strong>${esc(displayCase(item))}</strong>
      <small>${item.count} ${written ? "ejercicios" : "preguntas"}${item.track ? ` · ${esc(item.track)}` : ""}${item.partial ? " · fragmento" : ""}${solved(item) ? " · resuelto" : ""}</small></button>`).join("")}</div>` :
      '<p class="muted">No hay supuestos en esta selección.</p>';
  };
  const pick = mode => {
    written = lastCaseWritten = mode;
    get("cases-test").setAttribute("aria-pressed", String(!mode));
    get("cases-written").setAttribute("aria-pressed", String(mode));
    get("case-track-field").hidden = mode;
    render();
  };
  get("cases-test").onclick = () => pick(false);
  get("cases-written").onclick = () => pick(true);
  track.onchange = () => { lastCaseTrack = track.value; render(); };
  status.onchange = () => { lastCaseStatus = status.value; render(); };
  term.oninput = render;
  results.onclick = event => {
    const selected = event.target.closest("[data-case]");
    if (selected) (written ? openPractice : prepareCase)(selected.dataset.case);
  };
  pick(lastCaseWritten);
  progress.allCaseCompletions().then(saved => {
    if (!results.isConnected) return;
    completed = saved;
    render();
  }).catch(() => { /* El catálogo también se puede abrir sin el historial. */ });
}

function caseGuide(guide) {
  if (!guide) return "";
  return `<div class="case-guide">
    <h2>Cómo resolverlo</h2><p>${esc(guide.objective)}</p>
    <ol>${guide.steps.map(step => `<li>${esc(step)}</li>`).join("")}</ol>
    <h3>Ejercicio previo</h3><p>${esc(guide.task)}</p>
  </div>`;
}

const figureOnly = text => /^!\[[^\]]+\]\(figuras\/[a-z0-9.-]+\)$/i.test(String(text ?? "").trim());

function bindCaseContext(state, question) {
  const trigger = get("show-case-context");
  if (!trigger) return;
  const inline = get("case-inline");
  if (inline) {
    trigger.setAttribute("aria-controls", inline.id);
    trigger.removeAttribute("aria-haspopup");
    const change = () => {
      state.caseExpanded = inline.open;
      trigger.setAttribute("aria-expanded", String(inline.open));
    };
    inline.ontoggle = change;
    trigger.onclick = () => {
      inline.open = !inline.open;
      if (inline.open) inline.querySelector("summary").scrollIntoView({ block: "nearest" });
    };
    change();
    return;
  }
  const context = [state.context, question.context === state.context ? null : question.context].filter(Boolean).join("\n\n");
  const title = state.context ? state.title : figureOnly(context) ? "Figura del enunciado" : "Enunciado";
  trigger.onclick = () => {
    const dialog = document.createElement("dialog");
    dialog.className = "study-reader case-reader";
    dialog.setAttribute("aria-labelledby", "case-reader-title");
    dialog.innerHTML = `<header class="reader-head"><h2 id="case-reader-title">${esc(title)}</h2>
      <form method="dialog"><button class="quiet">Cerrar</button></form></header>
      <div class="reader-pages" tabindex="0" aria-label="Enunciado y figuras"><div id="case-context" class="reader-copy reading">${readingText(context)}</div>
      ${glossaryDetails(definitions(context, questionPdfTopic(question)?.id || question.t), "case-reader-guide")}
      ${state.guide ? `<details class="case-reader-guide"><summary>Ver el planteamiento</summary>${caseGuide(state.guide)}</details>` : ""}</div>`;
    document.body.append(dialog);
    const pages = dialog.querySelector(".reader-pages");
    const savePosition = () => { state.caseReading = { context, scroll: pages.scrollTop }; };
    dialog.addEventListener("cancel", savePosition);
    dialog.querySelector("form").addEventListener("submit", savePosition);
    dialog.addEventListener("close", () => {
      dialog.remove();
      trigger.focus({ preventScroll: true });
    }, { once: true });
    dialog.showModal();
    if (state.caseReading?.context === context) pages.scrollTop = state.caseReading.scroll;
  };
}

const caseContextAction = (state, q) => state.context || q.context
  ? `<button type="button" class="button quiet" id="show-case-context" aria-haspopup="dialog" aria-keyshortcuts="E">${figureOnly(q.context) ? (state.context ? "Enunciado y figura" : "Figura") : "Enunciado"}</button>` : "";

async function prepareCase(id, pack = undefined) {
  pack ??= savedDownloads.get(`caso-${id}`);
  const version = ++launchVersion;
  try {
    const [data, draft] = await Promise.all([pack ? json(pack.file) : json(directory.caseFile), progress.caseDraft(id)]);
    if (version !== launchVersion || activeView !== "cases") return;
    const found = pack ? data.case : data.find(c => c.id === id);
    if (!found) throw Error("El caso no está disponible en esta edición.");
    const guide = found.guide;
    const caseReturn = pack ? "downloads" : "cases";
    let saved;
    try {
      saved = (pack && packPractice(pack)) || JSON.parse(localStorage.getItem(casePracticeKey(found.id))) ||
        (found.previousCaseId && JSON.parse(localStorage.getItem(casePracticeKey(found.previousCaseId))));
    } catch { /* Almacenamiento bloqueado. */ }
    if (saved && !found.questions[saved.index]) saved = null;
    const themes = (guide?.topics ?? []).map(pdfTopicFor).filter(pdfAvailable);
    const amplified = found.questions.filter(q => q.ampliacion).length;
    setMain("cases", heading(esc(displayCase(found))) + `<div class="of-extras">
      <div class="case-workspace">
        <section class="panel"><h2>Enunciado</h2><div class="reading">${readingText(found.context)}</div>
        ${amplified ? `<p class="muted case-amplified">${amplified} de las ${found.questions.length} preguntas son ampliaciones originales, no oficiales, que completan el supuesto.</p>` : ""}
        </section>
        <aside class="panel">${guide ? `<details class="case-guide-fold"><summary>Ver la guía de resolución</summary>${caseGuide(guide)}</details>` : ""}
          <label class="field case-notes">Tu planteamiento
            <textarea id="case-notes" rows="5" maxlength="12000" placeholder="Datos relevantes, pasos y cálculos…">${esc(draft ?? "")}</textarea>
          </label>
          <small id="draft-status" aria-live="polite">Borrador en este navegador</small>
          ${themes.length && directory.pdfBase ? `<div class="actions case-topics">${themes.map(t => `<button type="button" class="quiet" data-case-pdf="${esc(t.id)}">PDF · ${esc(t.label)}</button>`).join("")}</div>` : ""}
        </aside>
      </div>
      <div class="actions">${button(saved ? `Continuar · pregunta ${saved.index + 1}` : "Empezar las preguntas", "start-case", "primary")}${button(pack ? "Volver a descargas" : "Volver a los supuestos", "back-case")}
      ${pack || android ? "" : `<button type="button" class="button quiet" data-pack-go="caso-${esc(id)}">Descargar supuesto</button>`}</div></div>`);
    const notes = get("case-notes");
    const status = get("draft-status");
    const save = async () => {
      try {
        await progress.storeCaseDraft(id, notes.value);
        status.textContent = "Borrador guardado en este navegador";
      } catch (error) { notify(error.message); }
    };
    notes.onchange = save;
    get("start-case").onclick = async () => {
      await save();
      if (!notes.isConnected) return;
      if (saved) {
        const previous = new Map((saved.questionIds ?? []).map((id, i) => [id, saved.answers?.[i]]));
        const answers = Object.fromEntries(found.questions.flatMap((question, i) => {
          const inherited = previous.get(question.previousId);
          const choice = previous.get(question.id) ?? (question.previousChoices?.[inherited] ?? inherited);
          return Number.isInteger(choice) ? [[i, choice]] : [];
        }));
        session = { ...saved, title: displayCase(found), answers, questions: found.questions, context: found.context,
          guide, caseId: found.id, caseReturn, packId: pack?.id, packFile: pack?.file, material: pack && data };
        renderSession(true, Number.isInteger(session.answers[session.index]));
        return;
      }
      loadSession("cases", async () => ({
        title: displayCase(found), rows: found.questions, context: found.context, guide, pack,
        caseId: found.id, caseReturn, material: pack && data,
      }));
    };
    get("back-case").onclick = () => go(pack ? "downloads" : "cases");
    main.querySelectorAll("[data-case-pdf]").forEach(btn => {
      btn.onclick = () => openPdf(themes.find(t => t.id === btn.dataset.casePdf));
    });
  } catch (error) {
    if (version === launchVersion) notify(error.message);
  }
}

async function openPractice(id, pack = undefined) {
  pack ??= savedDownloads.get(`escrito-${id}`);
  const version = ++launchVersion;
  let found;
  try {
    const data = await json(pack?.file || directory.openFile);
    if (version !== launchVersion || activeView !== "cases") return;
    found = pack ? data.written : data.find(item => item.id === id);
    if (!found) throw Error("El supuesto escrito no está disponible en esta edición.");
  } catch (error) {
    if (version === launchVersion && activeView === "cases") notify(error.message);
    return;
  }
  const sources = found.sources ?? [];
  const topic = pdfTopicFor(found.topic);
  const glossary = definitions(found.context, topic?.id || found.topic);
  const readings = found.questions.map(question => {
    const target = pdfTopicFor(question.topic);
    return pdfAvailable(target) ? { target, section: sectionForQuestion(question, target) } : null;
  });
  const practiceBlocks = [...new Set(found.questions.map(question => question.practiceBlock).filter(Boolean))];
  setQuestionMain("open-practice", heading(esc(displayCase(found))) + `<div class="of-extras">
    <section class="panel">
      <div class="actions written-actions">${button("Salir del supuesto", "open-practice-back", "quiet")}
      <button type="button" class="button" id="written-complete" aria-pressed="false">Marcar resuelto</button>
      ${pdfAvailable(topic) ? questionPdfAction({ t: topic.id, e: "" }) : ""}</div>
      <div class="case-context reading">${readingText(found.context)}</div>
      ${glossaryDetails(glossary, "topic-sources", "Términos del enunciado")}
      ${(found.guide ?? []).length ? `<details class="topic-sources"><summary>Cómo abordar el supuesto</summary>
        <ul>${found.guide.map(item => `<li>${esc(item)}</li>`).join("")}</ul></details>` : ""}
      ${practiceBlocks.length ? `<label class="field practice-block-picker" for="practice-block">Bloque específico
        <select id="practice-block">${practiceBlocks.map(block => option(block, block)).join("")}</select></label>` : ""}
      <ol class="practice${practiceBlocks.length ? " practice-grouped" : ""}">${found.questions.map((question, index) => `
        <li${question.practiceBlock ? ` data-practice-block="${esc(question.practiceBlock)}"${question.practiceBlock !== practiceBlocks[0] ? " hidden" : ""}` : ""}>
        <div class="practice-prompt">${readingText(question.e)}</div>
        ${question.o?.length ? `<ul>${question.o.map((option, index) => `<li>${"ABCD"[index]}) ${esc(option)}</li>`).join("")}</ul>` : ""}
        ${glossaryDetails(definitions(question.e, readings[index]?.target?.id || topic?.id), "topic-sources", "Términos de la pregunta")}
        ${readings[index] ? `<button type="button" class="button quiet" data-practice-pdf="${index}" title="${esc(readings[index].section?.label || readings[index].target.title)}">${readings[index].section ? `Temario PDF · p. ${readings[index].section.page}` : "Temario PDF"}</button>` : ""}
        ${question.solution ? `<details class="case-solution"><summary>Ver solución orientativa</summary>
          <div class="reading">${readingText(question.solution)}</div>
          ${glossaryDetails(definitions(question.solution, readings[index]?.target?.id || topic?.id), "topic-sources", "Términos de la solución")}
          </details>` : ""}</li>`).join("")}</ol>
      ${sources.length ? `<details class="topic-sources"><summary>Fuentes (${sources.length})</summary>
        <ul>${sources.map(item => `<li><a href="${esc(item.url)}" target="_blank" rel="noopener">${esc(item.label || item.url)}</a></li>`).join("")}</ul></details>` : ""}
      ${pack || android ? "" : `<button type="button" class="button quiet" data-pack-go="escrito-${esc(id)}">Descargar supuesto</button>`}
    </section></div>`);
  get("open-practice-back").onclick = () => go(pack ? "downloads" : "cases");
  const complete = get("written-complete");
  const setComplete = resolved => {
    complete.setAttribute("aria-pressed", String(resolved));
    complete.textContent = resolved ? "Resuelto · volver a pendiente" : "Marcar resuelto";
  };
  progress.allCaseCompletions().then(saved => { if (complete.isConnected) setComplete(saved[id] > 0); }).catch(() => {});
  complete.onclick = async () => {
    complete.disabled = true;
    const resolved = complete.getAttribute("aria-pressed") !== "true";
    try { await progress.completeCase(id, resolved); setComplete(resolved); }
    catch (error) { notify(error.message); }
    finally { complete.disabled = false; }
  };
  if (get("answer-pdf")) bindQuestionPdf({ t: topic.id, e: "" });
  const blockPicker = get("practice-block");
  if (blockPicker) blockPicker.onchange = () => {
    main.querySelectorAll("[data-practice-block]").forEach(row => {
      row.hidden = row.dataset.practiceBlock !== blockPicker.value;
    });
  };
  main.querySelectorAll("[data-practice-pdf]").forEach(button => {
    button.onclick = () => {
      const { target, section } = readings[button.dataset.practicePdf];
      bindQuestionPdf({ t: target.id, e: "", pdfSection: section?.heading }, false, button).show(true);
    };
  });
}
function figureMarkup(figure, base = url) {
  if (!figure) return "";
  const source = /^(?:https?:|\/|\.\/)/.test(figure.src) ? figure.src : new URL(figure.src, base);
  const image = `<img src="${esc(source)}" alt="${esc(figure.alt || "")}" loading="lazy">`;
  const canOpen = /^figuras\/[a-z0-9.-]+\.(?:png|jpe?g|webp)$/i.test(figure.src);
  return `<figure class="text-figure">${canOpen ? `<a href="${esc(source)}" target="_blank" rel="noopener" aria-label="Abrir figura a tamaño completo">${image}</a>` : image}`
    + `<figcaption>${esc(figure.alt || "")}</figcaption></figure>`;
}

function figureGrid(figures) {
  return `<div class="figure-grid">${figures.map(figure => figure.text ?
    `<figure class="text-figure"><figcaption>${esc(figure.pie || "Figura de texto")}</figcaption>`
    + `<div class="reading">${readingText(figure.text)}</div></figure>` :
    `<figure><img src="${esc(new URL(figure.src, url))}"`
    + ` alt="${esc(figure.alt || figure.pie || "")}" loading="lazy"><figcaption>${esc(figure.pie || figure.alt || "")}`
    + `${figure.page ? ` <span class="muted">· ${esc(figure.page)}</span>` : ""}</figcaption></figure>`).join("")}</div>`;
}

function readingInline(text) {
  const inlineCode = value => value.replace(/\x60([^\x60\n]+)\x60/g, "<code>$1</code>");
  return esc(text).replace(/`([^`\n]+)`|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*/g, (_, code, strong, italic) =>
    code !== undefined ? `<code>${code}</code>` : strong !== undefined ? `<strong>${inlineCode(strong)}</strong>` : `<em>${inlineCode(italic)}</em>`);
}

const questionPrompt = text => esc(text).replace(/\b(?:incorrect[ao](?:s)?(?:\/[ao]s?)?|fals[ao](?:s)?(?:\/[ao]s?)?|excepto)\b/gi, word => `<mark>${word}</mark>`);

function readingText(prose, base = url) {
  const codeBlocks = [];
  const images = [];
  const tokens = String(prose).replace(/^ {0,3}(`{3,}|~{3,})[\w+-]*[ \t]*\r?\n([\s\S]*?)\r?\n {0,3}\1[ \t]*$/gm, (_, fence, code) => {
    codeBlocks.push(code);
    return `\n\n\u0000code${codeBlocks.length - 1}\u0000\n\n`;
  }).replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (match, alt, src) => {
    images.push({ alt, src });
    return `\u0000fig${images.length - 1}\u0000`;
  });
  const html = tokens.replace(/^\s*(#{1,6}\s+.+)$/gm, "\n\n$1\n\n").split(/\n\s*\n/).map(part => {
    const line = part.trim();
    if (!line) return "";
    const heading = line.match(/^#{1,6}\s+(.+)$/);
    const rows = line.split("\n");
    const cells = row => row.trim().replace(/^\||\|$/g, "").split("|").map(cell => readingInline(cell.trim()));
    if (rows.length > 2 && rows.every(row => row.trim().startsWith("|")) && /^[|\s:-]+$/.test(rows[1])) {
      const headings = cells(rows[0]);
      return `<div class="reader-table"><table><thead><tr>${headings.map(cell => `<th scope="col">${cell}</th>`).join("")}</tr></thead>
        <tbody>${rows.slice(2).map(row => `<tr>${cells(row).map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    }
    if (rows.every(row => /^\s*[-*•]\s+/.test(row))) {
      return `<ul>${rows.map(row => `<li>${readingInline(row.replace(/^\s*[-*•]\s+/, ""))}</li>`).join("")}</ul>`;
    }
    if (rows.length > 1 && rows.every(row => /^\s*\d+[.)]\s+/.test(row))) {
      const start = Number(rows[0].match(/\d+/)[0]);
      return `<ol start="${start}">${rows.map(row => `<li>${readingInline(row.replace(/^\s*\d+[.)]\s+/, ""))}</li>`).join("")}</ol>`;
    }
    if (/^\u0000(?:fig|code)\d+\u0000$/.test(line)) return line;
    return heading ? `<h4>${readingInline(heading[1])}</h4>` : `<p>${readingInline(line)}</p>`;
  }).join("");
  return html.replace(/\u0000fig(\d+)\u0000/g, (match, index) => figureMarkup(images[Number(index)], base))
    .replace(/\u0000code(\d+)\u0000/g, (_, index) => `<pre class="reading-code" tabindex="0"><code>${esc(codeBlocks[Number(index)])}</code></pre>`);
}

function shortContext(text, limit = 310) {
  const clean = String(text ?? "").trim().replace(/\s+/g, " ");
  if (clean.length <= limit) return clean;
  const brief = clean.slice(0, limit);
  const end = Math.max(brief.lastIndexOf(". "), brief.lastIndexOf("? "), brief.lastIndexOf("! "));
  return end > 90 ? brief.slice(0, end + 1) : brief.slice(0, brief.lastIndexOf(" ")).trimEnd() + "…";
}

function teachingSections(text) {
  const sections = [];
  let title = "Lectura de la fuente";
  let content = [];
  function commit() {
    let remaining = content.join("\n").trim();
    let number = 0;
    while (remaining) {
      let end = remaining.length;
      if (end > 2300) {
        const far = remaining.slice(0, 2300);
        end = Math.max(far.lastIndexOf("\n\n"), far.lastIndexOf(". "), far.lastIndexOf(" "));
        if (end < 100) end = 2300;
        else if (remaining[end] === ".") end++;
      }
      sections.push({ title: number ? `${title} · continuación ${number}` : title, text: remaining.slice(0, end) });
      remaining = remaining.slice(end).trim();
      number++;
    }
    content = [];
  }
  for (const line of String(text ?? "").split(/\r?\n/)) {
    const match = line.match(/^\s*#{1,6}\s+(.+)$/);
    if (match) {
      commit();
      title = match[1].trim();
    } else {
      content.push(line);
    }
  }
  commit();
  return sections;
}

function openReader(entry, start = "") {
  const chapters = entry.chapters ?? teachingSections(entry.text || entry.summary || (entry.outline ?? []).join("\n"));
  if (!chapters.length && !entry.url) return;
  const focused = document.activeElement;
  const dialog = document.createElement("dialog");
  dialog.className = "study-reader";
  dialog.setAttribute("aria-labelledby", "reader-title");
  dialog.innerHTML = `<div class="reader-head"><div><small>Lectura</small>
    <h2 id="reader-title">${esc(entry.title)}</h2></div><form method="dialog"><button class="quiet">Cerrar</button></form></div>
    ${chapters.length ? `<label class="field reader-index">Apartado<select id="reader-chapters">
      ${chapters.map((chapter, i) => option(i, chapter.title)).join("")}</select></label>` : ""}
    <div class="reader-pages" id="reader-page" tabindex="0"></div>
    <footer class="reader-foot">
      ${entry.url?.startsWith("https://") ? `<a class="source" href="${esc(entry.url)}" target="_blank" rel="noopener">${esc(entry.source)}</a>` :
      `<small class="source">${esc(entry.source)}</small>`}
      ${chapters.length > 1 ? `<div class="reader-controls">${button("Anterior", "reader-previous")}
        ${button("Siguiente apartado", "reader-next", "primary")}</div>` : ""}
    </footer>`;
  document.body.append(dialog);
  const selection = dialog.querySelector("#reader-chapters");
  const page = dialog.querySelector("#reader-page");
  const previous = dialog.querySelector("#reader-previous");
  const next = dialog.querySelector("#reader-next");
  if (selection) {
    const show = () => {
      const index = Number(selection.value);
      const chapter = chapters[index];
      page.innerHTML = `${entry.review ? `<p class="review-note">Texto en revisión (candidato): pendiente de cotejo; puede contener errores de OCR.</p>` : ""}<h3>${esc(chapter.title)}</h3><div class="reader-copy">${readingText(chapter.text)}</div>`;
      page.scrollTop = 0;
      if (previous) previous.disabled = index === 0;
      if (next) next.disabled = index === chapters.length - 1;
    };
    selection.onchange = show;
    if (previous) previous.onclick = () => { selection.selectedIndex--; show(); };
    if (next) next.onclick = () => { selection.selectedIndex++; show(); };
    if (start) {
      const match = chapters.findIndex(chapter => chapter.title.toLowerCase().includes(String(start).toLowerCase()));
      if (match > 0) selection.selectedIndex = match;
    }
    show();
  } else {
    page.textContent = "Abre el enlace de la fuente para consultar el documento.";
  }
  dialog.addEventListener("close", () => { dialog.remove(); focused?.focus(); }, { once: true });
  dialog.showModal();
}


function topicSheet(entry, materials, table, info, id) {
  const annexes = materials.annexes ?? [];
  const figures = materials.figures ?? [];
  const sections = (materials.sections ?? []).map(section => table[section.id]).filter(Boolean);
  const long = materials.long;
  const tabs = [
    ["texto", long ? "Temario largo" : "Texto disponible", long || entry.text],
    ["resumen", "Resumen", entry.summary],
    ["esquema", "Esquema", Array.isArray(entry.outline) && entry.outline.length],
    ["apartados", "Apartados", sections.length],
    ["anexos", `Recursos (${annexes.length})`, annexes.length],
    ["figuras", `Figuras (${figures.length})`, figures.length],
  ].filter(([, , available]) => available);
  const source = entry.url?.startsWith("https://")
    ? `<a class="source" href="${esc(entry.url)}" rel="noopener" target="_blank">${esc(entry.source)}</a>`
    : `<small class="source">${esc(entry.source)}</small>`;
  const badge = materials.status ? `<span class="topic-badge ${materials.status === "cotejado" ? "ok" : "review"}">${materials.status === "cotejado" ? "Cotejado" : "En revisión"}</span>` : "";
  return `<div class="topic-heading">
    <h2>${esc(entry.title)} ${badge}</h2>
    ${entry.program ? `<p class="muted">${esc(entry.program)}</p>` : ""}
    ${source}
  </div>${info?.count ? `<div class="actions"><button id="start-topic" class="button primary">Practicar este tema</button>
      <small>${number.format(info.count)} preguntas con respuesta</small></div>` : ""}
    ${tabs.length ? `<div class="topic-tabs" aria-label="Material del tema">${tabs.map(([key, label]) =>
      `<button type="button" class="quiet" data-topic-view="${key}" aria-pressed="false">${label}</button>`).join("")}</div>
      <div id="topic-content" class="topic-content"></div>` :
      `<p class="muted">${id.startsWith("cyl-") ? "Epígrafe del programa oficial. Desarrollo pendiente." : "Material en revisión."}</p>`}`;
}

function hydrateTopicSheet(entry, materials, table, info, id) {
  const figures = materials.figures ?? [];
  const presentation = {
    texto: () => {
      const long = materials.long;
      const content = long?.text ?? entry.text;
      const pending = materials.pending ?? [];
      const sources = materials.sourcesDetail ?? [];
      const doubts = materials.suspectPages ?? {};
      return `${materials.reviewed === false ? `<p class="review-note">Texto en revisión (candidato): pendiente de cotejo; puede contener errores de OCR.</p>` : ""}
        <p>${esc(teachingSections(content)[0]?.title ?? entry.title)}</p>
        <div class="actions">${button("Leer por apartados", "open-topic-reader")}${materials.hasCase ? button("Abrir caso práctico", "open-topic-case") : ""}</div>
        <small class="source">${esc(long?.source ?? entry.source)}${materials.updated ? ` · actualizado ${esc(materials.updated)}` : ""}</small>
        ${doubts.count ? `<details class="topic-sources suspect-pages"><summary>Páginas por verificar (${number.format(doubts.count)})</summary>
          <p class="muted">${Object.entries(doubts.byConfidence ?? {}).map(([key, value]) => `${esc(key)}: ${number.format(value)}`).join(" · ")}</p>
          ${(doubts.sample ?? []).length ? `<ul>${doubts.sample.map(page => `<li>${esc(page)}</li>`).join("")}</ul>` : ""}</details>` : ""}
        ${materials.cotejo ? `<small class="source">Cotejo: ${number.format(materials.cotejo.checks)} comprobaciones en ${number.format(materials.cotejo.pages)} páginas${materials.coverage ? ` · cobertura ${esc(materials.coverage)}` : ""}</small>` : ""}
        ${sources.length ? `<details class="topic-sources"><summary>Fuentes y páginas (${sources.length})</summary>
          <ul>${sources.map(item => `<li>${esc(item.label)}${item.pages ? ` · págs. ${esc(item.pages)}` : ""}${item.count ? ` (${number.format(item.count)} págs.)` : ""}${item.url ? ` · <a href="${esc(item.url)}" target="_blank" rel="noopener">fuente oficial</a>` : ""}</li>`).join("")}</ul></details>` : ""}
        ${(materials.officialSources ?? []).length ? `<details class="topic-sources"><summary>Normativa y documentos oficiales (${materials.officialSources.length})</summary>
          <ul>${materials.officialSources.map(item => `<li>${esc(item.title)}${item.edition ? ` · ${esc(item.edition)}` : ""}${item.url ? ` · <a href="${esc(item.url)}" target="_blank" rel="noopener">abrir</a>` : ""}</li>`).join("")}</ul></details>` : ""}
        ${pending.length ? `<div class="pending"><h4>Pendiente de completar</h4><ul>${pending.map(item => `<li>${esc(item)}</li>`).join("")}</ul></div>` : ""}`;
    },
    resumen: () => `<article class="reading">${readingText(entry.summary)}</article>`,
    esquema: () => `<ul class="topic-outline">${entry.outline.map(item => `<li>${esc(item)}</li>`).join("")}</ul>`,
    apartados: () => (materials.sections ?? []).map(item => table[item.id]).filter(Boolean).map(section =>
      `<details><summary>${esc(section.title)}</summary><article class="reading">${readingText(section.text)}</article>
      <small class="source">${esc(section.source)}</small></details>`).join(""),
    anexos: () => (materials.annexes ?? []).map((annex, i) =>
      `<details data-annex="${i}"><summary>${esc(annex.title)}</summary><small class="source">${esc(annex.source)}</small></details>`).join(""),
    figuras: () => figureGrid(figures),
  };
  const tabs = [...main.querySelectorAll("[data-topic-view]")];
  const container = get("topic-content");
  for (const tab of tabs) {
    tab.onclick = () => {
      for (const peer of tabs) peer.setAttribute("aria-pressed", peer === tab);
      const view = tab.dataset.topicView;
      container.innerHTML = presentation[view]();
      if (view === "texto") get("open-topic-reader").onclick = () => openReader({ ...entry, ...(materials.long ?? {}) });
      if (view === "texto" && get("open-topic-case")) get("open-topic-case").onclick =
        () => openReader({ ...entry, ...(materials.long ?? {}) }, "Caso práctico");
      if (view === "anexos") {
        container.querySelectorAll("[data-annex]").forEach(detail => {
          detail.addEventListener("toggle", () => {
            if (detail.open && !detail.querySelector("article")) {
              detail.insertAdjacentHTML("beforeend", `<article class="reading">${readingText(
                materials.annexes[Number(detail.dataset.annex)].text)}</article>`);
            }
          });
        });
      }
    };
  }
  (tabs.find(tab => tab.dataset.topicView === "resumen") ?? tabs[0])?.click();
  if (info?.count) {
    get("start-topic").onclick = () => loadSession("study", async () => ({
      title: entry.title,
      rows: studySample((await questions()).filter(p => p.t === id && usableForStudy(p) && p.x), 15),
    }));
  }
}

function pdfUrl(topic, page = 1) {
  const file = new URL(topic.pdf, new URL(directory.pdfBase, import.meta.url));
  file.searchParams.set("v", topic.version);
  file.hash = `page=${page}`;
  return file.href;
}

function collectionPdf(kind, page, label, title) {
  return `<button type="button" class="quiet" data-collection-pdf="${esc(kind)}" data-collection-page="${page}"
    data-collection-title="${esc(title)}">${esc(label)}</button>`;
}

function collectionCredit(collection) {
  return `<p class="collection-credit">${esc(collection.author)} · ${external(collection.licenseUrl, collection.license)}</p>`;
}

function collectionQuestionLinks(question) {
  const collection = directory.pdfCollection;
  const entry = question.collectionRef;
  if (!directory.pdfBase || !entry || !collection?.documents[entry.kind]) return "";
  return `<div class="actions">${collectionPdf(entry.kind, entry.page, `Original · p. ${entry.page}`, question.e)}
    ${collectionPdf(entry.kind, entry.key, `Solucionario · p. ${entry.key}`, question.e)}</div>${collectionCredit(collection)}`;
}

function openPdf(topic, page = 1, { position, onClose, offset = 0 } = {}) {
  if (!topic || !directory.pdfBase) return;
  const file = pdfUrl(topic, page);
  const focused = document.activeElement;
  const dialog = document.createElement("dialog");
  dialog.className = "pdf-reader";
  dialog.setAttribute("aria-label", topic.title);
  dialog.innerHTML = `<study-pdf data-pdf="${esc(file)}" data-start="${page}" data-offset="${offset}"></study-pdf>`;
  document.body.append(dialog);
  const viewer = dialog.querySelector("study-pdf");
  viewer.restorePosition(position);
  viewer.configure({ title: topic.title, close: () => dialog.close(),
    exams: pdfTopicFor(topic.id)?.pdf === topic.pdf ? () => examsForTopic(topic) : undefined });
  dialog.addEventListener("close", () => {
    onClose?.(viewer.readingPosition());
    dialog.remove();
    focused?.focus();
  }, { once: true });
  dialog.showModal();
}

async function examsForTopic(topic) {
  if (!directory.examenesFile) return [];
  return (await json(directory.examenesFile))[topic.id] ?? [];
}

function pdfTopicFor(id) {
  return (directory.pdfTopics ?? []).find(topic => topic.id === id || topic.studyTopic === id);
}

function pdfAvailable(topic) {
  if (!directory.pdfBase || !topic) return false;
  if (studyOnline() || nativeLibrary.complete) return true;
  const file = new URL(pdfUrl(topic));
  file.hash = "";
  return [...savedDownloads.values()].some(pack => pack.assets.some(asset => asset.url === file.href));
}

const questionPdfTopic = q => {
  const current = (session ?? result)?.material?.topic;
  if (current && [q.t, q.theory].some(id => id === current.id || id === current.studyTopic)) return current;
  return pdfTopicFor(q.pdfTopic) || pdfTopicFor(q.t) || pdfTopicFor(q.theory);
};

function sectionForQuestion(q, topic) {
  const linked = topic?.sections?.find(section => section.heading === q.pdfSection);
  if (linked) return linked;
  const words = value => " " + searchKey(value).replace(/[^\p{L}\p{N}]+/gu, " ").trim() + " ";
  const stem = words(q.e), choice = words(q.o?.[q.c]);
  const sections = (topic?.sections ?? []).map(section => {
    const weights = (section.terms ?? []).map(term => {
      const literal = words(term);
      return stem.includes(literal) ? 100 + literal.length : !section.stemOnly && choice.includes(literal) ? literal.length : 0;
    });
    return { section, weight: Math.max(0, ...weights) };
  }).filter(match => match.weight).sort((a, b) => b.weight - a.weight);
  if (sections[0]?.weight !== sections[1]?.weight) return sections[0]?.section;
  if (q.pdfHint && q.pdfHint.topic === topic?.id) return { page: q.pdfHint.page, suggested: true };
}

function setQuestionMain(view, content, focus = true) {
  const flow = get("question-flow");
  if (activeView === view && flow) {
    flow.innerHTML = content;
    if (focus) main.focus();
    return;
  }
  setMain(view, `<div class="question-workspace" id="question-workspace">
    <div class="question-flow" id="question-flow">${content}</div>
    <aside class="question-pdf" id="question-pdf" aria-label="Temario en PDF" hidden></aside>
  </div>`, focus);
}

function clearQuestionPdf(state) {
  const reader = get("question-pdf");
  const position = reader?.querySelector("study-pdf")?.readingPosition();
  if (!position) return;
  if (state) {
    state.pdfZoom = position.zoom;
  }
  reader.hidden = true;
  reader.replaceChildren();
  return position;
}

function bindQuestionPdf(q, auto = false, trigger = get("answer-pdf")) {
  const reader = get("question-pdf");
  const topic = questionPdfTopic(q);
  if (!trigger || !reader || !topic) return;
  const section = sectionForQuestion(q, topic);
  const overview = topic.quickPage || topic.overviewPage;
  const start = section?.page ?? overview ?? 1;
  const target = `${topic.id}:${start}:${section?.offset ?? 0}`;
  const readingState = activeView === "session" ? session : result;
  let closedPosition;
  trigger.setAttribute("aria-expanded", String(!reader.hidden && reader.dataset.target === target));
  const show = focus => {
    if (reader.hidden || reader.dataset.target !== target) {
      const text = closedPosition?.text ?? false;
      const zoom = readingState?.pdfZoom ?? 1;
      reader.dataset.target = target;
      reader.innerHTML = `<study-pdf data-pdf="${esc(pdfUrl(topic))}" data-start="${start}" data-offset="${section?.offset ?? 0}" data-zoom="${zoom}" ${text ? "data-text" : ""}></study-pdf>`;
      const viewer = reader.querySelector("study-pdf");
      viewer.restorePosition(closedPosition);
      viewer.configure({
        title: topic.title, closeId: "close-question-pdf", exams: () => examsForTopic(topic),
        close: () => {
          closedPosition = clearQuestionPdf(readingState);
          if (session) { session.pdfClosed = true; session.pdfPinned = false; }
          const current = get("answer-pdf");
          current?.setAttribute("aria-expanded", "false");
          (current ?? main).focus();
        },
        section: section && !section.suggested && (() => viewer.go(start, section.offset)),
        overview: overview && (() => viewer.go(overview)),
        expand: () => openPdf(topic, viewer.page, {
          position: viewer.readingPosition(),
          onClose: position => { if (viewer.isConnected) viewer.restorePosition(position); },
        }),
      });
      reader.onkeydown = event => {
        if (event.key === "Escape") {
          get("close-question-pdf").click();
          event.stopPropagation();
        }
      };
      reader.hidden = false;
    }
    trigger.setAttribute("aria-expanded", "true");
    if (!focus) return;
    if (session) { session.pdfClosed = false; session.pdfPinned = true; }
    reader.querySelector(".pdf-paper").focus({ preventScroll: true });
    if (matchMedia("(max-width: 759px)").matches) reader.scrollIntoView({ block: "start" });
    else {
      const feedback = get("feedback-title");
      if (feedback && feedback.getBoundingClientRect().bottom > innerHeight * .75) {
        feedback.scrollIntoView({ block: "center" });
      }
    }
  };
  trigger.onclick = () => {
    document.querySelectorAll(".session-more[open]").forEach(menu => { menu.open = false; });
    if (session?.mode !== "exam" && session && !Number.isInteger(session.answers[session.index])) {
      (session.consulted ??= {})[session.index] = true;
      savePractice(session);
    }
    show(true);
  };
  if (auto && matchMedia("(min-width: 760px) and (orientation: landscape)").matches) {
    if (reader.hidden) show(false);
    else trigger.setAttribute("aria-expanded", "true");
  }
  return { show };
}

function revealCorrectionDetails() {
  main.querySelectorAll(".answer-links > details").forEach(details => {
    details.addEventListener("toggle", () => {
      if (details.open && details.isConnected) details.querySelector("summary").scrollIntoView({ block: "nearest" });
    });
  });
}

function glossaryDetails(entries, className, label = "Términos") {
  if (!entries.length) return "";
  return `<details class="${className}"><summary>${label}</summary>
    <dl class="answer-glossary">${entries.map(([term, name, meaning]) => `<div><dt><strong>${esc(term)}</strong> ${esc(name)}</dt><dd>${esc(meaning)}</dd></div>`).join("")}</dl>
  </details>`;
}

function startTopicPractice(topic, related = false, size = 15) {
  return loadSession("study", async () => {
    const ids = new Set(related ? topic.related : [topic.studyTopic, topic.id]);
    const pool = await questions();
    const selected = pool.filter(p => inStudyBank(p) && (ids.has(p.t) || ids.has(questionPdfTopic(p)?.id)));
    const pending = pendingQuestions(selected, pool, cards);
    return { title: related ? `Temas afines · ${topic.label}` : topic.title,
      newOnly: true, topicPractice: related ? undefined : { id: topic.id, size },
      rows: studySample(pending, size || pending.length, "official") };
  });
}

async function chooseTopicPractice(topic) {
  const stamp = launchVersion;
  const pool = await questions();
  if (launchVersion !== stamp) return;
  const rows = pool.filter(p => inStudyBank(p) && questionPdfTopic(p)?.id === topic.id);
  const total = new Set(rows.map(questionKey)).size;
  const remaining = new Set(pendingQuestions(rows, pool, cards).map(questionKey)).size;
  const dialog = document.createElement("dialog");
  dialog.className = "topic-practice-dialog";
  dialog.innerHTML = `<form method="dialog"><h2>${esc(topic.title)}</h2>
    <p>${number.format(remaining)} preguntas nuevas · ${number.format(total - remaining)} respondidas</p>
    <div class="actions">${remaining ? `<button class="button primary" value="15">${Math.min(15, remaining)} nuevas</button>
      ${remaining > 15 ? `<button class="button" value="30">${Math.min(30, remaining)} nuevas</button>` : ""}
      ${remaining > 30 ? '<button class="button" value="0">Todas las pendientes</button>' : ""}` :
      '<button class="button primary" value="review">Ir a repaso</button>'}
      <button class="button quiet" value="cancel">Cerrar</button></div></form>`;
  document.body.append(dialog);
  dialog.addEventListener("close", () => {
    const choice = dialog.returnValue;
    dialog.remove();
    if (choice === "review") go("review");
    else if (choice && choice !== "cancel") startTopicPractice(topic, false, Number(choice));
  }, { once: true });
  dialog.showModal();
}

function pdfShelf() {
  if (!directory.pdfBase || !directory.pdfTopics?.length) return "";
  return `<section class="panel pdf-shelf" aria-label="Temarios en PDF">
    <div class="form-grid">
      <label class="field">Programa<select id="pdf-program">${option("tai-2026", "TAI 2026")}${option("cyl-soporte-2026", "Soporte informático · Castilla y León")}</select></label>
      <label class="field">Buscar tema<input id="pdf-search" type="search" placeholder="Ej. normalización o redes"></label>
    </div>
    <nav id="pdf-blocks" class="block-picker" aria-label="Bloques del temario"></nav>
    <div id="pdf-topics"></div>
  </section>`;
}

function priorityView() {
  const topics = (directory.pdfTopics ?? []).filter(topic => topic.priority && topic.review);
  const since = topics[0]?.priority.since;
  const changes = {
    "b1-t07": "Reglamento europeo de inteligencia artificial",
    "b1-t08": "Guías CCN-STIC de la serie 800",
    "b2-t02": "Videoconferencia",
    "b2-t06": "Tema nuevo · IA, riesgos, inteligencia de negocio, OLTP y OLAP",
    "b3-t09": "Enfoques clásicos y ágiles e integración continua",
    "b4-t03": "Computación en la nube y modelos de servicio",
  };
  setMain("priorities", heading("Qué estudiar") + `<div class="of-extras">
    <section class="panel exam-roadmap" id="tai-roadmap">
      <h2>TAI 2026 · Ingreso libre</h2>
      <p>Hasta 80 preguntas de temario y 20 del supuesto elegido. Cada parte vale 50 puntos y exige 25.
        El bloque II entra en ambos itinerarios. Practica tu itinerario y usa tandas de preguntas para localizar los artículos y excepciones del bloque I que te cuestan.</p>
      <div class="actions">
        <button type="button" class="button primary" data-roadmap-topic="b2-t06">Practicar IA e inteligencia de negocio</button>
        <button type="button" class="button" data-roadmap-track="desarrollo">Supuestos II + III</button>
        <button type="button" class="button" data-roadmap-track="sistemas">Supuestos II + IV</button>
        ${external("https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24839", "Convocatoria oficial")}
      </div>
    </section>
    <section class="panel priority-filters">
      <div class="form-grid">
        <label class="field">Programa<select id="priority-program">${option("tai-2026", "TAI 2026")}
          ${option("cyl-soporte-2026", "Soporte informático · Castilla y León")}</select></label>
        <label class="field">Orden<select id="priority-sort">${option("exams", "Más presencia en exámenes")}
          ${option("recent", `Más presencia desde ${since ?? "el corte reciente"}`)}
          ${option("changes", "Cambios en la convocatoria")}${option("mine", "Mis fallos y repasos")}</select></label>
        <label class="field">Buscar tema<input id="priority-query" type="search" placeholder="Ej. SQL o seguridad"></label>
      </div>
      <details class="priority-method"><summary>Cómo se calculan estas prioridades</summary>
        <p>Se cuentan series de examen y preguntas distintas en la muestra. Una pregunta puede tocar varios temas. Las referencias complementarias incluyen otras oposiciones, series sin plantilla definitiva y ADAMS. Un tema nuevo puede tener pocas coincidencias. El orden personal usa tu último resultado y los repasos pendientes.</p>
      </details>
    </section><div id="priority-list"></div></div>`);
  get("tai-roadmap").onclick = event => {
    const topic = event.target.closest("[data-roadmap-topic]");
    if (topic) chooseTopicPractice(pdfTopicFor(topic.dataset.roadmapTopic)).catch(error => notify(error.message));
    const track = event.target.closest("[data-roadmap-track]");
    if (track) {
      lastCaseTrack = track.dataset.roadmapTrack;
      lastCaseWritten = false;
      lastCaseStatus = "pending";
      go("cases");
    }
  };
  const list = get("priority-list"), program = get("priority-program"), sort = get("priority-sort"), query = get("priority-query");
  const personal = { counts: new Map(), ready: !cards.size };
  let limit = 12;
  const histories = (t, group) => t.priority[group].series;
  function render() {
    const term = searchKey(query.value);
    get("tai-roadmap").hidden = program.value !== "tai-2026";
    sort.querySelector('[value="changes"]').disabled = program.value !== "tai-2026";
    if (sort.value === "changes" && program.value !== "tai-2026") sort.value = "exams";
    const selected = topics.filter(t => t.program === program.value &&
      (sort.value !== "changes" || changes[t.id]) &&
      searchKey(`${t.label} ${t.scope} ${t.review.summary} ${t.review.example}`).includes(term));
    const current = t => personal.counts.get(t.id);
    selected.sort((a, b) => {
      const av = current(a), bv = current(b);
      return (sort.value === "mine" ? (bv?.wrong ?? 0) - (av?.wrong ?? 0) || (bv?.due ?? 0) - (av?.due ?? 0) : 0) ||
        (sort.value === "recent" ? histories(b, "recent") - histories(a, "recent") : 0) ||
        histories(b, "own") - histories(a, "own") || histories(b, "recent") - histories(a, "recent") ||
        b.priority.own.preguntas - a.priority.own.preguntas || a.id.localeCompare(b.id);
    });
    if (!selected.length) {
      list.innerHTML = '<section class="panel">No hay temas con esa búsqueda.</section>';
      return;
    }
    const maximum = Math.max(1, ...selected.map(t => histories(t, "own")));
    const personalMessage = sort.value !== "mine" || personal.counts.size ? "" :
      `<p class="priority-empty">${personal.ready ? "Cuando respondas preguntas, aquí verás tus fallos y repasos por tema." : "Cargando tu historial…"}</p>`;
    list.innerHTML = personalMessage + selected.slice(0, limit).map(t => {
      const { own, recent, extra, concepts } = t.priority;
      const study = current(t);
      return `<article class="panel priority-card">
        <div class="priority-heading"><div><small>${esc(t.label)}</small><h2>${esc(t.title)}</h2></div>
          <div class="exam-signal"><strong>${own.series}</strong> <span>series del programa</span>
            <progress max="${maximum}" value="${own.series}" aria-label="${esc(t.label)} en ${own.series} series de examen"></progress>
          </div></div>
        ${changes[t.id] ? `<p class="program-change"><strong>Programa 2026.</strong> ${esc(changes[t.id])}</p>` : ""}
        <p>${esc(t.review.summary)}</p>
        <ul class="priority-evidence"><li>${own.preguntas} preguntas distintas</li>
          <li>${recent.series} series desde ${t.priority.since}</li><li>${extra.series} series complementarias</li></ul>
        ${study ? `<p class="personal-signal">${study.seen} practicadas · ${study.wrong} con último intento fallado · ${study.due} pendientes</p>` : ""}
        <div class="actions">
          <button type="button" class="button primary" data-priority-test="${esc(t.id)}">Practicar tema</button>
          ${directory.pdfBase ? `<button type="button" class="button" data-priority-pdf="${esc(t.id)}">Ver repaso en PDF</button>` : ""}
        </div>
        <details class="topic-details"><summary>Conceptos y frecuencia</summary><ul class="concept-evidence">
          ${concepts.map(c => `<li><strong>${esc(c.name)}</strong><span>${c.own.series ?
            `${c.own.series} series propias · ${c.own.preguntas} preguntas` :
            c.extra.series ? `${c.extra.series} series complementarias` : "Incluido en el programa"}</span></li>`).join("")}
        </ul></details></article>`;
    }).join("") + (selected.length > limit ? `<div class="actions">${button(`Ver más temas (${selected.length - limit})`, "priority-more")}</div>` : "");
  }
  const update = () => { limit = 12; render(); };
  program.onchange = sort.onchange = query.oninput = update;
  list.onclick = event => {
    const target = event.target.closest("button");
    if (target?.id === "priority-more") {
      const start = limit;
      limit += 12;
      render();
      list.querySelectorAll("[data-priority-test]")[start]?.focus();
    }
    if (target?.dataset.priorityPdf) {
      const topic = pdfTopicFor(target.dataset.priorityPdf);
      openPdf(topic, topic.quickPage || topic.overviewPage || 1);
    }
    if (target?.dataset.priorityTest) startTopicPractice(pdfTopicFor(target.dataset.priorityTest), false);
  };
  render();
  if (cards.size) Promise.all([questions(), json(directory.caseFile)]).then(([items, cases]) => {
    if (!list.isConnected) return;
    personal.counts = topicProgress(topics, [...items, ...cases.flatMap(c => c.questions)], cards, progress.isDue);
    personal.ready = true;
    if (sort.value === "mine" || (!list.contains(document.activeElement) && !list.querySelector("details[open]"))) render();
  }).catch(error => { if (list.isConnected) notify(error.message); });
}

function bindPdfShelf() {
  const shelf = get("pdf-topics");
  if (!shelf) return;
  const program = get("pdf-program"), search = get("pdf-search"), blocks = get("pdf-blocks");
  const packs = new Map((directory.downloads ?? []).filter(pack => pack.kind === "tema").map(pack => [pack.id, pack]));
  program.value = libraryChoice.program;
  const fold = s => s.normalize("NFD").replace(/\p{Mark}/gu, "").toLowerCase();
  function render() {
    const terms = fold(search.value.trim()).split(/\s+/).filter(Boolean);
    const groups = new Map();
    const topics = directory.pdfTopics.filter(t => t.program === program.value);
    for (const topic of topics) {
      if (!groups.has(topic.block)) groups.set(topic.block, []);
      groups.get(topic.block).push(topic);
    }
    const activeBlock = libraryChoice.blocks[program.value] || groups.keys().next().value;
    blocks.hidden = Boolean(terms.length);
    blocks.innerHTML = [...groups.keys()].map((name, index) => {
      const short = name.match(/bloque\s+(?:[IVX]+|\d+)/i)?.[0] || name;
      return `<button type="button" class="button quiet" data-pdf-block="${index}" aria-pressed="${name === activeBlock}">${esc(short)} <small>${groups.get(name).length}</small></button>`;
    }).join("");
    const selected = (terms.length ? topics : groups.get(activeBlock) ?? []).filter(t => {
      const content = fold(`${t.label} ${t.title} ${t.scope}`);
      return terms.every(word => content.includes(word) || (word.length >= 5 && word.endsWith("s") && content.includes(word.slice(0, -1))));
    });
    blocks.onclick = event => {
      const button = event.target.closest("[data-pdf-block]");
      if (!button) return;
      libraryChoice.blocks[program.value] = [...groups.keys()][Number(button.dataset.pdfBlock)];
      render();
      blocks.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
    };
    shelf.innerHTML = selected.length ? `
        ${terms.length ? "" : `<h2 class="pdf-block-heading">${esc(activeBlock)}</h2>`}
        <div class="pdf-rows">${selected.map(t => `<article class="pdf-topic">
          <small>${esc(t.label)} · ${t.pages} pág.${packs.has(`tema-${t.id}`) ? ` · ${number.format(packs.get(`tema-${t.id}`).count)} preguntas` : ""}</small>
          <h3>${esc(t.title)}</h3>
          <div class="topic-actions">
            ${t.guided ? `<button class="button primary" type="button" data-guided-topic="${esc(t.id)}">Estudiar</button>` : ""}
            <button class="button ${t.guided ? "" : "primary"}" type="button" data-pdf="${esc(t.id)}" title="${t.pages} páginas">Temario PDF</button>
          </div>
          <details class="topic-more"><summary>Más</summary>
            <div class="topic-actions">
              <button class="button quiet" type="button" data-practice="${esc(t.id)}">Practicar tema</button>
              ${t.reading ? `<button class="button quiet" type="button" data-pdf="${esc(t.id)}" data-reading="true" title="${t.reading.pages} páginas">Resumen y esquema</button>` : ""}
              ${android ? "" : `<button class="button quiet" type="button" data-pack-go="tema-${esc(t.id)}">Descargar tema</button>`}
            </div>
          </details>
          ${t.directed ? `<details class="topic-details"><summary>PDF de referencia</summary><div class="actions">
            ${t.related.map(id => pdfTopicFor(id)).filter(Boolean).map(source =>
              `<button type="button" class="quiet" data-pdf="${esc(source.id)}">${esc(source.label)} · ${esc(source.title)}</button>`).join("")}
            </div></details>` : ""}</article>`).join("")}</div>` : '<p class="muted">No hay temas con esa búsqueda.</p>';
  }
  program.onchange = () => { libraryChoice.program = program.value; render(); };
  search.oninput = render;
  shelf.onclick = event => {
    const btn = event.target.closest("[data-pdf], [data-practice], [data-guided-topic]");
    if (!btn) return;
    if (btn.dataset.guidedTopic) return guided.open(btn.dataset.guidedTopic);
    const topic = pdfTopicFor(btn.dataset.pdf || btn.dataset.practice);
    if (!topic) return;
    if (btn.dataset.reading && topic.reading) openPdf({ ...topic, ...topic.reading, title: `${topic.title} · Lectura de estudio` });
    else if (btn.dataset.pdf) openPdf(topic, (btn.dataset.quick ? topic.quickPage || topic.overviewPage : topic.overviewPage || topic.quickPage) || 1);
    else chooseTopicPractice(topic).catch(error => notify(error.message));
  };
  render();
}

function library() {
  const blocks = directory.blocks.filter(b => directory.topics.some(t => t.id.startsWith(b.id + "-")));
  const topicLinks = prefix => directory.topics.filter(t => t.id.startsWith(prefix))
    .map(t => `<button type="button" data-topic="${esc(t.id)}">${esc(t.title)}</button>`).join("");
  const list = prefix => `<div class="question-list">${topicLinks(prefix)}</div>`;
  const cylProgram = (directory.cylPrograms ?? []).map(program =>
    `<details><summary>${esc(program.title)}</summary>
      <a class="source" href="${esc(program.url)}" target="_blank" rel="noopener">Programa oficial</a>
      <details><summary>Materias comunes</summary>${list(program.id + "-comun-")}</details>
      <details><summary>Materias específicas</summary>${list(program.id + "-especifico-")}</details></details>`).join("");
  setMain("library", heading("Temario") + `<div class="of-extras">` + pdfShelf() + `<details class="panel complementary" ${directory.pdfBase ? "" : "open"}>
    <summary>Lectura web y material complementario</summary>
    ${blocks.map(b => `<details><summary>${esc(b.name)}</summary>${
      b.id === "cyl" ? `${cylProgram}<details><summary>Técnico Superior · programa de 2025</summary>
      <details><summary>Materias comunes</summary>${list("cyl-comun-")}</details>
      <details><summary>Materias específicas</summary>${list("cyl-especifico-")}</details></details>` :
      `${list(b.id + "-")}${directory.materialCounts?.[b.id]?.annexes ? `<button type="button" class="quiet" data-topic="${esc(b.id)}">
      Recursos generales del bloque</button>` : ""}`
    }</details>`).join("")}
    <section id="reading"></section>
  </details></div>`);
  bindPdfShelf();
  let selection = 0;
  main.querySelectorAll("[data-topic]").forEach(btn => {
    btn.onclick = async () => {
      const version = ++selection;
      try {
        const id = btn.dataset.topic;
        const file = directory.materialFiles?.[id.split("-", 1)[0]];
        const [table, materials] = await Promise.all([json(directory.theoryFile), file ? json(file) : {}]);
        if (activeView !== "library" || version !== selection || !get("reading")) return;
        const entry = table[id] ?? { title: "Recursos generales del bloque",
          source: directory.blocks.find(block => block.id === id)?.name ?? "" };
        const scoped = materials[id] ?? {};
        const info = directory.topics.find(topic => topic.id === id);
        get("reading").innerHTML = topicSheet(entry, scoped, table, info, id);
        hydrateTopicSheet(entry, scoped, table, info, id);
        get("reading").scrollIntoView({ block: "nearest" });
      } catch (error) { notify(error.message); }
    };
  });
}

async function progressView() {
  setMain("progress", heading("Mi progreso") + '<p role="status">Cargando historial…</p>');
  try {
    const [exams, completions, bank, estudios] = await Promise.all([
      progress.allExams(), progress.allCaseCompletions(), questions().catch(() => null),
      progress.allGuidedStudies().catch(() => []),
    ]);
    if (activeView !== "progress") return;
    const all = [...cards.values()];
    const attempts = all.reduce((total, card) => total + card.attempts, 0);
    const hits = all.reduce((total, card) => total + card.hits, 0);
    const assisted = all.reduce((total, card) => total + (card.assisted ?? 0), 0);
    const eligible = bank?.filter(inStudyBank);
    const pending = eligible && new Set(pendingQuestions(eligible, bank, cards).map(questionKey)).size;
    const distinct = eligible && new Set(eligible.map(questionKey)).size;
    const resolved = [...directory.cases, ...directory.openCases].filter(item => completions[item.id] > 0).length;
    const rows = exams.sort((a, b) => b.date - a.date).slice(0, 12);
    const programa = libraryChoice.program;
    const programaLabel = programa === "cyl-soporte-2026" ? "Soporte CyL" : "TAI · C1";
    const temas = (directory.pdfTopics ?? []).filter(t => t.program === programa && t.guided);
    const porId = new Map(temas.map(t => [t.id, t]));
    const filas = (estudios ?? []).filter(row => porId.has(row?.id));
    const leidos = filas.reduce((total, row) =>
      total + Math.min(row.read?.length ?? 0, porId.get(row.id).guided?.sections ?? 0), 0);
    const controles = filas.reduce((total, row) =>
      total + new Set((row.history ?? []).filter(h => h.kind === "checkpoint").map(h => h.section)).size, 0);
    const bloques = new Set(temas.map(t => t.id.split("-")[0]));
    const fallos = all.filter(c => progress.needsRetry(c) && (!bloques.size || bloques.has(c.block))).length;
    const hasDetail = attempts > 0 || assisted > 0 || resolved > 0 || rows.length > 0 || leidos > 0 || controles > 0 || fallos > 0;
    const detalle = hasDetail ? `
      <details class="panel" open>
        <summary>Detalle</summary>
        ${metrics([["Preguntas practicadas", number.format(all.filter(c => c.attempts).length)],
          ["Respuestas registradas", number.format(attempts)], ["Aciertos", attempts ? `${score.format(hits / attempts * 100)} %` : "—"]])}
        ${metrics([...(eligible ? [[studyOnline() || nativeLibrary.complete ? "Pendientes del banco" : "Pendientes en las descargas",
          `${number.format(pending)} de ${number.format(distinct)}`]] : []),
          ["Consultas de apuntes", number.format(assisted)], ["Supuestos resueltos", `${resolved} de ${directory.cases.length + directory.openCases.length}`]])}
        ${rows.length ? `<section class="panel progress-exams"><h2>Últimos simulacros</h2>
          <ul>${rows.map(row => `<li>${esc(row.title)} · ${new Date(row.date).toLocaleDateString("es-ES")} ·
          ${score.format(row.score)} de ${number.format(row.correct + row.wrong + row.blank)} puntos netos</li>`).join("")}</ul></section>` : ""}
      </details>` : "";
    setMain("progress", heading("Mi progreso") + `<div class="of-extras">
      <section class="panel">
        <h2>${esc(programaLabel)}</h2>
        ${metrics([["Apartados leídos", number.format(leidos)],
          ["Controles completados", number.format(controles)], ["Fallos por revisar", number.format(fallos)]])}
      </section>
      ${weekPanel(filas.map(row => row.updated))}${detalle}
      <section class="panel">
        <h2>Copia de seguridad</h2>
        <p>Exporta tu progreso para llevarlo a otro navegador o dispositivo.</p>
        <div class="actions">${button("Exportar progreso", "export")} ${button("Importar progreso", "import")}
          <input type="file" accept=".json,application/json" id="import-file" hidden></div>
      </section>
      </div>`, false);
    get("export").onclick = async () => {
      try {
        const data = await progress.exportProgress();
        const href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
        const a = document.createElement("a");
        a.href = href;
        a.download = "opofuente-progreso.json";
        a.click();
        setTimeout(() => URL.revokeObjectURL(href), 1000);
      } catch (error) { notify(error.message); }
    };
    get("import").onclick = () => get("import-file").click();
    get("import-file").onchange = async e => {
      const file = e.target.files[0];
      if (!file) return;
      try {
        await progress.importProgress(JSON.parse(await file.text()));
        await refreshCards();
        if (activeView === "progress") await progressView();
        notify("Progreso importado.");
      } catch (error) { notify(error.message); }
      finally { e.target.value = ""; }
    };
  } catch (error) { notify(error.message); }
}

async function refreshCards() {
  cards = new Map((await progress.allCards()).map(c => [c.id, c]));
}

const guidedPack = topic => savedDownloads.get(`tema-${topic.id}`) ??
  directory.downloads?.find(item => item.id === `tema-${topic.id}`);
const guided = createGuidedView({
  main, directory: () => directory, render: html => setMain("guided", html),
  loadPack: async topic => {
    const id = `tema-${topic.id}`;
    const online = studyOnline() || nativeLibrary.complete;
    const saved = savedDownloads.get(id);
    const pack = online ? directory.downloads?.find(item => item.id === id) ?? saved : guidedPack(topic);
    if (!pack) throw Error("Descarga este tema para estudiarlo sin conexión.");
    try {
      return await json(pack.file);
    } catch (error) {
      if (!online) throw error;
      const updated = (await json("indice.json", false)).downloads?.find(item => item.id === id);
      if (updated && updated.file !== pack.file) return json(updated.file);
      throw error;
    }
  },
  packAvailable: topic => Boolean(guidedPack(topic) &&
    (studyOnline() || nativeLibrary.complete || savedDownloads.has(`tema-${topic.id}`))),
  esc, inline: readingInline, reading: readingText, questionPrompt, questionOptions, whyNot, questionCode,
  questionSource, figureMarkup, openPdf, pdfAvailable, notify, refreshCards,
});

const pages = { home, guided: guided.catalog, study: studySetup, exam: examSetup, agenda, review: reviewSetup,
  cases: caseSetup, library, priorities: priorityView, progress: progressView, downloads: downloadsView };

function go(view) {
  if (session?.mode === "exam") return leaveExam(view);
  ++launchVersion;
  session = null;
  result = null;
  setSesion(null);
  pages[view]();
}

async function exitSession() {
  const s = session;
  if (!s || busy) return;
  if (s.mode === "review" && Number.isInteger(s.answers[s.index]) && !s.ratings[s.index] &&
      gradable(s.questions[s.index])) {
    await rate(s.answers[s.index] === s.questions[s.index].c ? progress.Rating.Good : progress.Rating.Again, false);
    if (session !== s) return;
  }
  savePractice(s);
  go("home");
}

async function leaveExam(view) {
  if (busy) return;
  busy = true;
  try {
    pausedExam = await progress.storeExam({ ...session, paused: true });
    clearInterval(countdown);
    session = null;
    go(view);
    notify("Simulacro guardado. El tiempo sigue corriendo.");
  } catch (error) { notify(error.message); }
  finally { busy = false; }
}

async function resumeExam() {
  if (busy) return;
  busy = true;
  try {
    session = await progress.storeExam({ ...pausedExam, paused: false });
    pausedExam = null;
    renderSession();
  } catch (error) { notify(error.message); }
  finally { busy = false; }
  if (session?.mode === "exam") startClock();
}

async function loadSession(mode, load) {
  if (mode === "exam" && pausedExam) {
    go("home");
    notify("Continúa el simulacro guardado desde Inicio.");
    return;
  }
  const stamp = ++launchVersion;
  const view = activeView;
  const restore = view === "results" ? showResult : pages[view];
  try {
    setMain(view, '<p role="status">Preparando preguntas…</p>');
    const data = await load();
    if (launchVersion !== stamp) return;
    if (!data.rows.length) {
      restore();
      notify(data.newOnly ? "Has respondido todas las preguntas de esta selección. Tienes los repasos en Repaso." :
        "No hay preguntas disponibles para esta selección.");
      return;
    }
    let next = { mode, title: data.title, questions: data.rows, index: 0, answers: {}, ratings: {},
      continuous: Boolean(data.continuous), completed: 0,
      context: data.context, guide: data.guide, caseId: data.caseId, caseReturn: data.caseReturn, compact: Boolean(data.compact),
      recall: Boolean(data.recall), recallShown: false, mix: Boolean(data.mix),
      correctionReplay: Boolean(data.correctionReplay),
      newOnly: Boolean(data.newOnly), rememberIds: Boolean(data.rememberIds), topicPractice: data.topicPractice,
      packId: data.pack?.id, packFile: data.pack?.file, material: data.material, packShort: data.short, packRetry: data.retry,
      denom: data.denom, id: globalThis.crypto?.randomUUID?.() ?? `exam-${Date.now()}-${Math.random()}` };
    if (mode === "exam") {
      next.deadline = Date.now() + data.duration * 60_000;
      next = await progress.storeExam(next, true);
      if (launchVersion !== stamp) {
        session = next;
        renderSession();
        startClock();
        return;
      }
    }
    session = next;
    renderSession();
    if (mode === "exam") startClock();
  } catch (error) {
    if (launchVersion !== stamp) return;
    restore();
    notify(error.message);
  }
}

function startClock() {
  clearInterval(countdown);
  const tick = () => {
    if (session?.mode !== "exam") {
      clearInterval(countdown);
      return;
    }
    const remaining = Math.max(0, Math.ceil((session.deadline - Date.now()) / 1000));
    const clock = get("clock");
    if (clock) {
      clock.textContent = `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`;
      clock.classList.toggle("urgent", remaining < 60);
    }
    if (remaining === 0 && !busy) finishSession();
    clearInterval(countdown);
    countdown = setInterval(tick, remaining <= 60 ? 250 : 1000);
  };
  countdown = setInterval(tick, 1000);
  tick();
}

function questionOptions(q, chosen, reveal) {
  return q.o.map((text, i) => {
    const selected = i === chosen;
    const correct = reveal && gradable(q) && i === q.c;
    const wrong = reveal && gradable(q) && selected && !correct;
    const status = correct ? "Respuesta correcta" : wrong ? "Tu respuesta" : selected && reveal ? "Tu elección" : "";
    return `<button type="button" class="option ${correct ? "correct" : wrong ? "wrong" : selected ? "selected" : ""}"
      data-choice="${i}" aria-pressed="${selected}" ${reveal ? "disabled" : ""}>
      <span class="letter">${letter(i)}</span><span>${readingInline(text)}${status ? `<small class="option-status">${status}</small>` : ""}</span></button>`;
  }).join("");
}

function whyNot(q, chosen) {
  if (!Array.isArray(q.w) || !gradable(q)) return "";
  const rows = q.o.map((text, i) => q.w[i] ? `<li class="${i === chosen ? "chosen" : ""}"><span class="letter">${letter(i)}</span>
    <div><strong>${readingInline(text)}</strong>${i === chosen ? '<small class="option-status">Tu respuesta</small>' : ""}
    <p>${readingInline(q.w[i])}</p></div></li>` : "").join("");
  return rows ? `<div class="answer-why-not"><h3>Por qué las otras no</h3><ul>${rows}</ul></div>` : "";
}

function correctedQuestion(q, chosen) {
  const rule = gradable(q) ? q.c : chosen;
  const caption = q.keyState === "propuesta" ? "Respuesta propuesta" : gradable(q) ? "Respuesta correcta" : "Tu respuesta";
  const missed = Number.isInteger(chosen) && chosen !== rule;
  const state = missed ? "incorrect" : chosen === rule ? "accepted" : "";
  const long = q.e.trim().length > 315 || q.e.split("\n").length > 5;
  const preview = long ? shortContext(q.e, 315) : q.e;
  return `<h1 class="question-title">${questionPrompt(preview)}</h1>
    ${long ? `<details class="question-extra">
      <summary>Leer enunciado completo</summary><p>${questionPrompt(q.e)}</p></details>` : ""}
    ${Number.isInteger(rule) ? `<div class="corrected-option ${state}">
      <p><small>${caption}</small><strong><span class="answer-letter">${letter(rule)}.</span> ${readingInline(q.o[rule])}</strong></p>
      ${missed ? `<p class="chosen-answer"><small>Marcaste ${letter(chosen)}</small> ${readingInline(shortContext(q.o[chosen], 110))}</p>` :
        !Number.isInteger(chosen) ? '<p class="chosen-answer">La dejaste en blanco.</p>' : ""}
    </div>` : ""}
    `;
}

function questionPdfAction(q, beforeAnswer = false) {
  const topic = questionPdfTopic(q);
  if (!pdfAvailable(topic)) {
    const pack = topic && directory.downloads?.find(item => item.id === `tema-${topic.id}`);
    return pack ? `<button type="button" class="button quiet" data-pack-go="${esc(pack.id)}">PDF sin descargar</button>` : "";
  }
  const section = sectionForQuestion(q, topic);
  const label = beforeAnswer ? "Consultar apuntes" : "Temario del test";
  const page = section?.suggested ? `p. ${section.page} sugerida` : section ? `p. ${section.page}` : "";
  return `<button type="button" class="button quiet answer-pdf" id="answer-pdf" aria-controls="question-pdf"
    aria-keyshortcuts="P" title="${esc(beforeAnswer ? topic.title : section?.label || section?.heading || topic.title)}">${page ? `${label} · ${page}` : label}</button>`;
}

function questionCode(q, open = false) {
  return q.code ? `<details class="question-extra" ${open ? "open" : ""}><summary>Código del ejercicio</summary>
    <pre class="reading-code" tabindex="0"><code>${esc(q.code)}</code></pre></details>` : "";
}

function answerBody(q, choice, compact = false, context) {
  if (!gradable(q)) return '<section><h2>Plantilla pendiente</h2></section>';
  const labels = { definitiva: "Clave definitiva del tribunal", provisional: "Clave provisional",
    cotejada_fuente: "Clave cotejada con fuente", fuente: "Clave de la fuente", propuesta: "Respuesta propuesta",
    oficial_sin_etiqueta: "Evidencia heredada, sin plantilla", "sin verificar": "Clave sin verificar", oficial: "Clave oficial",
    practica: "Ejercicio de práctica", ampliacion: "Ampliación original del supuesto (no oficial)" };
  const editorial = q.exam && directory.exams.some(exam => exam.id === q.exam && exam.keyOrigin === "editorial");
  const proof = q.collectionAuthor === "haddouche" ? "Clave del autor · Ismail Haddouche" :
    editorial && q.keyState === "cotejada_fuente" ? "Solucionario editorial cotejado" :
    labels[q.keyState] ?? labels[q.keyStatus] ?? labels[q.proof] ?? "Clave sin verificar";
  const { main: explanation, rest } = explanationBlocks(q.x, compact);
  const topic = questionPdfTopic(q);
  const section = sectionForQuestion(q, topic);
  const reason = explanation || section?.reason;
  const topicId = topic?.id || q.t;
  const glossary = definitions([q.e, q.o[q.c], q.o[choice], q.x, section?.reason, section?.contrast, section?.lesson, ...q.o, q.context, context]
    .filter(Boolean).join(" "), topicId);
  const [term, , meaning] = definitions(q.o[q.c], topicId).find(([term, name, meaning]) =>
    /^[A-Z][A-Z0-9-]{1,10}$/.test(term) && !searchKey(reason || "").includes(searchKey(name)) && meaning.length <= 205) ?? [];
  return `<section><h2 id="feedback-title" tabindex="-1">Explicación</h2>
    ${reason ? `<div class="answer-reading answer-key-idea">${readingText(reason)}</div>` :
      `<p>${q.collectionAuthor ? "Consulta Temario PDF para repasar este concepto." : "Explicación pendiente."}</p>`}
    ${term ? `<p class="answer-term"><strong>${esc(term)}</strong> ${esc(meaning)}</p>` : ""}
    <div class="answer-links">
    <details class="answer-detail-group" name="correction-detail"><summary>Detalle de la corrección</summary>
      ${whyNot(q, choice)}
      <h3>Opciones</h3><div class="options">${questionOptions(q, choice, true)}</div>
    ${rest || section?.lesson || section?.contrast || section?.example ? `<h3>Profundizar</h3>
      ${section?.contrast ? `<p>${readingInline(section.contrast)}</p>` : ""}
      ${section?.example ? `<p><strong>Ejemplo.</strong> ${readingInline(section.example)}</p>` : ""}
      ${rest ? `<div class="answer-reading">${readingText(rest)}</div>` : ""}
      ${section?.flow?.length ? `<ol class="learning-flow">${section.flow.map(([label, detail]) =>
        `<li><strong>${esc(label)}</strong><span>${esc(detail)}</span></li>`).join("")}</ol>` : ""}
      ${section?.lesson ? `<div class="answer-reading">${readingText(section.lesson)}</div>` : ""}` : ""}
    ${glossaryDetails(glossary, "answer-more")}
      <h3>Fuentes</h3>
      <p class="muted">${esc(proof)}</p>
      ${questionSource(q)}
      ${collectionQuestionLinks(q)}
      ${external(section?.reference?.url, section?.reference?.label || "Referencia")}
      ${q.keyUrl !== section?.reference?.url ? external(q.keyUrl, editorial ? "Referencia de las respuestas" : "Plantilla") : ""}
      ${q.reference !== section?.reference?.url ? external(q.reference, "Referencia de la explicación") : ""}
    </details></div></section>
    ${q.theory && !topic && !compact ? '<section id="theory" hidden></section>' : ""}`;
}

async function attachTheory(q) {
  const target = get("theory");
  if (!target || !q.theory) return;
  try {
    const material = (session ?? result)?.material;
    const entry = material?.theory?.[q.theory] ?? (await json(directory.theoryFile))[q.theory];
    if (!target.isConnected) return;
    if (!entry) return target.remove();
    const hints = (Array.isArray(entry.outline) ? entry.outline : []).filter(x => typeof x === "string").slice(0, 3);
    target.innerHTML = `<details><summary>Temario web · ${esc(entry.title)}</summary>
      ${entry.focus || entry.summary ? `<p>${esc(shortContext(entry.focus || entry.summary))}</p>` : ""}
      ${hints.length ? `<ul>${hints.map(item => `<li>${esc(shortContext(item, 135))}</li>`).join("")}</ul>` : ""}
      <div class="actions">${button("Leer por apartados", "read-theory")}</div></details>`;
    target.hidden = false;
    get("read-theory").onclick = () => openReader(entry);
  } catch {
    if (target.isConnected) target.replaceChildren();
  }
}

function questionMeta(q, allowMarks) {
  const card = cards.get(q.id);
  const topic = questionPdfTopic(q);
  return `<div class="question-meta"><span>${esc(topic?.label || blockNames[q.b] || "Supuesto práctico")}</span>
    ${allowMarks ? `<details class="mark-menu"><summary>Marcar${card?.doubt || card?.errata ? " · ✓" : ""}</summary><div class="marking">
      <button type="button" class="quiet ${card?.doubt ? "marked" : ""}" id="doubt" aria-label="Marcar como duda" aria-pressed="${Boolean(card?.doubt)}">Duda</button>
      <button type="button" class="quiet ${card?.errata ? "marked" : ""}" id="report" aria-label="Marcar como errata" aria-pressed="${Boolean(card?.errata)}">Errata</button></div></details>` : ""}</div>`;
}

function questionPosition(title, current, total, trailing = "", wrapTitle = false) {
  return `<div class="session-head${wrapTitle ? " case-session-head" : ""}"><strong title="${esc(title)}">${esc(title)}</strong>
    <span class="session-position">${current} / ${total}${trailing}</span></div>`;
}

function questionSource(q) {
  if (!q.f) return "";
  return q.sourceUrl?.startsWith("https://")
    ? `<a class="source" href="${esc(q.sourceUrl)}" target="_blank" rel="noopener" aria-label="Fuente del enunciado · ${esc(q.f)} (abre en otra pestaña)">Fuente del enunciado · ${esc(q.f)}</a>`
    : `<small class="source">Fuente · ${esc(q.f)}</small>`;
}

function bindMarkers(q) {
  async function toggle(field, btn, label) {
    btn.disabled = true;
    try {
      const card = await progress.flag(q, field);
      cards.set(q.id, card);
      btn.classList.toggle("marked", card[field]);
      btn.setAttribute("aria-pressed", card[field]);
      const markMenu = btn.closest(".mark-menu");
      if (markMenu) markMenu.querySelector("summary").textContent = card.doubt || card.errata ? "Marcar · ✓" : "Marcar";
      const markLabel = get("mark-label");
      if (markLabel) markLabel.textContent = card.doubt || card.errata ? "Marcar · ✓" : "Marcar";
      notify(card[field] ? `${label} guardada.` : `${label} retirada.`);
    } catch (error) { notify(error.message); }
    finally { btn.disabled = false; }
  }
  if (get("doubt")) get("doubt").onclick = e => toggle("doubt", e.currentTarget, "Duda");
  if (get("report")) get("report").onclick = e => toggle("errata", e.currentTarget, "Errata");
}

function renderSession(focus = true, afterAnswer = false) {
  const s = session;
  setSesion(s.mode === "exam" ? "examen" : "practica");
  savePractice(s);
  const q = s.questions[s.index];
  const chosen = s.answers[s.index];
  const answered = Number.isInteger(chosen);
  const exam = s.mode === "exam";
  const reveal = !exam && answered;
  const review = s.mode === "review";
  const rated = s.ratings[s.index];
  const last = s.index + 1 === s.questions.length;
  const answeredCount = Object.keys(s.answers).length;
  const hideChoices = s.recall && !s.recallShown && !answered;
  const inlineFigure = !s.context && figureOnly(q.context);
  const caseText = !exam && s.mode === "cases" && [s.context, q.context === s.context ? "" : q.context].filter(Boolean).join("\n\n");
  const aidQuestion = reveal ? q : { ...q, o: undefined, c: undefined };
  const aidTopic = exam ? undefined : questionPdfTopic(q);
  const section = reveal && !s.context && !q.context && !s.compact && sectionForQuestion(q, questionPdfTopic(q));
  const title = section?.label || section?.heading || s.title;
  const position = s.continuous
    ? `<div class="session-head"><strong>${esc(title)}</strong><span class="session-position">${number.format(s.completed + answeredCount)} respondidas</span></div>`
    : questionPosition(title, s.index + 1, s.questions.length,
        exam ? ' · <span id="clock" class="elapsed" role="timer" aria-label="Tiempo restante"></span>' : "",
        s.mode === "cases");
  const markCard = cards.get(q.id);
  const aidLabel = s.guide ? "Cómo plantear el supuesto" : "Qué repasar antes de responder";
  const hasAid = !exam && !reveal && Boolean(s.guide || aidTopic);
  const questionMore = !exam && !reveal ? `<details class="session-more question-more" id="question-more">
      <summary aria-label="Más acciones de la pregunta"><span aria-hidden="true">⋯</span><span class="sr-only">Más acciones de la pregunta</span></summary>
      <div class="session-more-list">
        <span class="session-more-label" id="mark-label">Marcar${markCard?.doubt || markCard?.errata ? " · ✓" : ""}</span>
        <div class="marking session-more-marking">
          <button type="button" class="button quiet ${markCard?.doubt ? "marked" : ""}" id="doubt" aria-label="Marcar como duda" aria-pressed="${Boolean(markCard?.doubt)}">Duda</button>
          <button type="button" class="button quiet ${markCard?.errata ? "marked" : ""}" id="report" aria-label="Marcar como errata" aria-pressed="${Boolean(markCard?.errata)}">Errata</button>
        </div>
        ${hasAid ? `<button type="button" class="button" id="repasar-question">${aidLabel}</button>` : ""}
        ${questionPdfAction(aidQuestion, true)}
        ${button("Saltar", "skip-question", "secondary")}
      </div>
    </details>` : "";
  const examMore = exam ? `<details class="session-more exam-more" id="exam-more">
      <summary>Más acciones</summary>
      <div class="session-more-list">
        ${answered ? button("Dejar en blanco", "clear") : ""}
        ${!last ? button("Entregar", "submit-exam") : ""}
        ${button("Salir sin entregar", "exit-exam", "quiet")}
      </div>
    </details>` : "";
  const examPrimary = exam ? (last ? button("Entregar", "submit-exam", "primary") :
    `<button type="button" class="button primary" id="next">Siguiente</button>`) : "";
  setQuestionMain("session", `
    ${position}
    ${s.questions.length > 1 ? `<progress class="session-track" aria-label="Preguntas respondidas"
      max="${s.questions.length}" value="${answeredCount}"></progress>` : ""}
    ${caseText ? `<details class="context study-aid" id="case-inline" ${s.caseExpanded ? "open" : ""}><summary>Enunciado del supuesto</summary>
      <div class="reading">${readingText(caseText)}</div></details>` : ""}
    ${!caseText && !s.context && q.context && !(inlineFigure && reveal) ? `<details class="panel context question-context${inlineFigure ? " question-figure" : ""}" ${reveal ? "" : "open"}>
      <summary>${inlineFigure ? "Figura del enunciado" : "Contexto"}</summary><div class="reading">${readingText(q.context)}</div></details>` : ""}
    <div class="session-grid ${s.compact ? "compact-session" : ""} ${!exam && s.mode !== "cases" ? "pr-session" : ""}">
      <article class="question-panel">
        ${questionMeta(q, !exam && reveal)}
        ${reveal ? correctedQuestion(q, chosen) + questionCode(q) : `<h1 class="question-title">${questionPrompt(q.e)}</h1>
          ${questionCode(q, true)}
          ${hideChoices ? `<div class="recall-prompt"><p>Intenta decir la respuesta y su motivo.</p>
            ${button("Mostrar opciones", "show-choices", "primary")} <small><kbd>Espacio</kbd></small></div>`
            : `<div class="options">${questionOptions(q, chosen, false)}</div>`}`}
      </article>
      ${!exam && !reveal && (s.guide || aidTopic) ? `<details class="study-aid" id="study-aid" hidden><summary>${s.guide ? "Cómo plantear el supuesto" : "Qué repasar antes de responder"}</summary>
        ${s.guide ? caseGuide(s.guide) : `<p>${esc(aidTopic.scope || aidTopic.title)}</p>`}
        ${glossaryDetails(definitions(q.e, aidTopic?.id || q.t), "study-terms", "Términos de la pregunta")}</details>` : ""}
      <aside class="insight" aria-label="${exam ? "Navegación del simulacro" : "Explicación"}" ${!exam && !reveal ? "hidden" : ""}>
        ${exam ? examNavigation(s, answeredCount) : reveal ? answerBody(q, chosen, s.compact, s.context) : ""}
        ${review && reveal && gradable(q) ? `<section><h3>¿Cuánto te costó?</h3><div class="actions" id="ratings">
          ${[["Repetir", progress.Rating.Again], ["Difícil", progress.Rating.Hard], ["Bien", progress.Rating.Good], ["Fácil", progress.Rating.Easy]]
            .filter(([, grade]) => chosen === q.c || grade === progress.Rating.Again)
            .map(([label, grade]) => `<button type="button" class="button ${rated === grade ? "primary" : ""}" data-rating="${grade}" ${rated ? "disabled" : ""}>${label}</button>`).join("")}</div></section>` : ""}
      </aside>
    </div>
    <div class="session-actions">
      <span class="muted session-hints">${hideChoices ? "<kbd>Espacio</kbd> opciones" : !exam && reveal ? "<kbd>Intro</kbd> avanzar" :
        `<kbd>1</kbd>–<kbd>${q.o.length}</kbd> opciones ${!exam ? "· <kbd>M</kbd> duda" : ""}`}</span>
      ${!exam && s.mode !== "cases" && !s.continuous ? `<button type="button" class="session-exit" id="exit-session">Salir</button>` : ""}
      ${examMore}${exam && s.index ? button("Anterior", "previous") : ""}${examPrimary}
      ${!exam && s.mode === "cases" ? button("Salir del supuesto", "exit-case", "quiet") : ""}
      ${s.continuous ? button("Cerrar práctica", "end-practice") : ""}
      ${caseContextAction(s, q)}
      ${questionMore}
      ${s.mode === "study" && !s.newOnly && !s.correctionReplay && reveal && q.t && q.x ?
        button("Pregunta similar", "variant-next", "quiet") : ""}
      ${!exam && reveal ? questionPdfAction(aidQuestion, false) : ""}
      ${!exam && reveal ? `<button type="button" class="button primary" id="next">${last && !s.continuous ? "Terminar" : "Siguiente"}</button>` : ""}
    </div>`, focus);
  bindCaseContext(s, q);
  if (exam) {
    const seconds = Math.max(0, Math.ceil((s.deadline - Date.now()) / 1000));
    get("clock").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    const submitExam = () => {
      const blank = s.questions.length - Object.keys(s.answers).length;
      if (!blank || confirm(`Quedan ${blank} preguntas en blanco. ¿Entregar el simulacro?`)) finishSession();
    };
    if (get("submit-exam")) get("submit-exam").onclick = submitExam;
    if (get("submit-exam-sheet")) get("submit-exam-sheet").onclick = submitExam;
    get("exit-exam").onclick = () => leaveExam("home");
    main.querySelectorAll("[data-index]").forEach(btn => { btn.onclick = () => move(Number(btn.dataset.index)); });
    const sheet = get("exam-sheet");
    if (sheet) sheet.ontoggle = () => { s.sheetOpen = sheet.open; };
  } else {
    if (get("exit-session")) get("exit-session").onclick = exitSession;
    if (get("repasar-question")) get("repasar-question").onclick = () => {
      const aid = get("study-aid");
      const menu = get("question-more");
      if (menu) menu.open = false;
      if (!aid) return;
      aid.hidden = false;
      aid.open = true;
      aid.scrollIntoView({ block: "nearest" });
      aid.querySelector("summary")?.focus({ preventScroll: true });
    };
    bindMarkers(q);
    if (reveal) {
      attachTheory(q);
      revealCorrectionDetails();
    }
    if (get("exit-case")) get("exit-case").onclick = () => {
      if (busy) return;
      savePractice(s);
      go(s.caseReturn || (s.packId ? "downloads" : "cases"));
      notify("Supuesto guardado. Puedes continuar donde lo dejaste.");
    };
    bindQuestionPdf(aidQuestion, (s.pdfPinned && (!s.newOnly || reveal || s.consulted?.[s.index])) ||
      afterAnswer && !s.newOnly && !s.compact && !s.pdfClosed && (!s.packId || chosen !== q.c));
  }
  main.querySelectorAll("[data-choice]").forEach(btn => { btn.onclick = () => choose(Number(btn.dataset.choice)); });
  main.querySelectorAll("[data-rating]").forEach(btn => { btn.onclick = () => rate(Number(btn.dataset.rating)); });
  if (get("clear")) get("clear").onclick = () => choose(null);
  if (get("previous")) get("previous").onclick = () => move(s.index - 1);
  if (get("next")) get("next").onclick = () => move(s.index + 1);
  if (get("show-choices")) get("show-choices").onclick = () => {
    s.recallShown = true;
    renderSession(false);
    main.querySelector("[data-choice]")?.focus();
  };
  if (get("skip-question")) get("skip-question").onclick = () => move(s.index + 1);
  if (get("variant-next")) get("variant-next").onclick = async () => {
    const index = s.index;
    const trigger = get("variant-next");
    trigger.disabled = true;
    try {
      const pool = s.packId ? s.questions : await questions();
      if (session !== s || s.index !== index) return;
      const used = s.questions.slice(0, index + 1);
      const [next] = variants(pool, [q], used, 1);
      if (!next) {
        notify("No queda otra pregunta explicada de este tema.");
        return;
      }
      const key = next.studyKey || next.id;
      const position = s.questions.findIndex((item, i) => i > index && (item.studyKey || item.id) === key);
      if (position >= 0) s.questions.splice(position, 1);
      s.questions.splice(index + 1, 0, next);
      await move(index + 1);
    } catch (error) { notify(error.message); }
    finally { trigger.disabled = false; }
  };
  if (get("end-practice")) get("end-practice").onclick = () => {
    if (busy) return;
    const visited = s.index + Number(answered);
    if (!visited) {
      clearSavedPractice(s);
      go("study");
      return;
    }
    s.questions = s.questions.slice(0, visited);
    finishSession();
  };
}

function examNavigation(s, answeredCount) {
  return `<details class="exam-sheet" id="exam-sheet" ${s.sheetOpen ? "open" : ""}>
    <summary>Hoja de respuestas · ${answeredCount} respondidas · ${s.questions.length - answeredCount} en blanco</summary>
    <div class="number-grid" aria-label="Ir a la pregunta">
      ${s.questions.map((_, i) => `<button type="button" data-index="${i}" aria-label="Pregunta ${i + 1}${Number.isInteger(s.answers[i]) ? ", respondida" : ", en blanco"}"
        data-answered="${Number.isInteger(s.answers[i])}" ${i === s.index ? 'aria-current="true"' : ""}>${i + 1}</button>`).join("")}
    </div>
    <div class="exam-sheet-actions">${button("Entregar simulacro", "submit-exam-sheet", "primary")}</div>
  </details>`;
}

async function choose(choice) {
  if (!session || busy) return;
  const s = session;
  const exam = s.mode === "exam";
  if (exam && Date.now() >= s.deadline) return finishSession();
  if (!exam && Number.isInteger(s.answers[s.index])) return;
  busy = true;
  try {
    const answers = { ...s.answers };
    if (choice === null) delete answers[s.index];
    else answers[s.index] = choice;
    if (exam) s.revision = (await progress.storeExam({ ...s, answers })).revision;
    else {
      const q = s.questions[s.index];
      if (gradable(q) && s.mode !== "review" && !s.correctionReplay) {
        const correct = choice === q.c;
        const assisted = Boolean(s.consulted?.[s.index]) || !get("question-pdf")?.hidden;
        cards.set(q.id, await progress.answer(q, correct, correct ? progress.Rating.Good : progress.Rating.Again, false, assisted));
      }
    }
    s.answers = answers;
    if (session === s) {
      renderSession(false, !exam);
      const feedback = get("feedback-title");
      if (!exam && feedback) {
        feedback.focus({ preventScroll: true });
        if (feedback.getBoundingClientRect().bottom > innerHeight * .75) feedback.scrollIntoView({ block: "center" });
      }
    }
  } catch (error) { notify(error.message); }
  finally { busy = false; }
}

async function rate(grade, repaint = true) {
  const s = session;
  const q = s.questions[s.index];
  const i = s.index;
  if (busy || s.ratings[i] || !gradable(q)) return false;
  busy = true;
  try {
    cards.set(q.id, await progress.answer(q, s.answers[i] === q.c, grade, true));
    s.ratings[i] = grade;
    if (repaint && session === s) renderSession(false);
    return true;
  } catch (error) {
    notify(error.message);
    return false;
  } finally { busy = false; }
}

async function move(index) {
  if (!session || busy) return;
  const s = session;
  if (s.mode === "exam" && Date.now() >= s.deadline) return finishSession();
  if (s.mode === "review" && Number.isInteger(s.answers[s.index]) && !s.ratings[s.index]) {
    const ok = s.answers[s.index] === s.questions[s.index].c;
    if (!await rate(ok ? progress.Rating.Good : progress.Rating.Again, false)) return;
  }
  if (session !== s) return;
  if (s.caseId && index > s.index) {
    while (index < s.questions.length && Number.isInteger(s.answers[index])) index++;
  }
  if (index >= s.questions.length) {
    if (!s.continuous) return finishSession();
    s.completed += Object.keys(s.answers).length;
    const previous = s.questions.at(-1);
    s.questions = s.mix ? mixTopics(shuffle(s.questions), s.questions.length) : shuffle(s.questions);
    if (s.questions.length > 1 && s.questions[0].id === previous.id) s.questions.push(s.questions.shift());
    s.answers = {};
    s.consulted = {};
    index = 0;
  }
  busy = true;
  try {
    if (s.mode === "exam") s.revision = (await progress.storeExam({ ...s, index })).revision;
    s.index = index;
    s.recallShown = false;
    clearQuestionPdf(s);
    renderSession();
    window.scrollTo(0, 0);
  } catch (error) { notify(error.message); }
  finally { busy = false; }
}

async function finishSession() {
  if (!session || busy) return;
  const s = session;
  busy = true;
  let correct = 0, wrong = 0, blank = 0;
  s.questions.forEach((q, i) => {
    if (!gradable(q)) return;
    const response = s.answers[i];
    if (!Number.isInteger(response)) blank++;
    else if (response === q.c) correct++;
    else wrong++;
  });
  const summary = { id: s.id, title: s.title, date: Date.now(), correct, wrong, blank,
    denom: s.denom, score: correct - (s.denom ? wrong / s.denom : 0) };
  try {
    if (s.mode === "exam") {
      await progress.finishExam(s, summary);
      clearInterval(countdown);
      await refreshCards();
    }
    if (s.caseId && !s.packRetry && correct + wrong > 0 && !blank) await progress.completeCase(s.caseId);
    result = { ...s, summary };
    if (s.caseId && !s.packRetry && blank) {
      savePractice({ ...s, index: s.questions.findIndex((q, i) => gradable(q) && !Number.isInteger(s.answers[i])) });
    } else clearSavedPractice(s);
    session = null;
    showResult();
    window.scrollTo(0, 0);
  } catch (error) {
    if (s.mode === "exam" && Date.now() >= s.deadline) clearInterval(countdown);
    notify(error.message);
  }
  finally { busy = false; }
}

function showResult() {
  setSesion(null);
  const { title, summary: r, mode } = result;
  const exam = mode === "exam";
  const answered = r.correct + r.wrong;
  const missed = result.questions.filter((q, i) => gradable(q) && Number.isInteger(result.answers[i]) && result.answers[i] !== q.c);
  const blanks = result.questions.map((q, i) => gradable(q) && !Number.isInteger(result.answers[i]) ? i : -1).filter(i => i >= 0);
  const assisted = Object.keys(result.consulted ?? {}).filter(i => Number.isInteger(result.answers[i])).length;
  const more = result.topicPractice;
  const primary = missed.length ? button(`Repasar fallos (${missed.length})`, "first-miss", "primary")
    : blanks.length ? button(`Revisar omitidas (${blanks.length})`, "first-blank", "primary")
    : more ? button("Siguiente tanda nueva", "more-topic", "primary")
    : mode === "cases" ? button("Volver a supuestos", "more-cases", "primary")
    : button("Volver al inicio", "home-result", "primary");
  const secondary = [
    missed.length ? button(`Rehacer falladas (${missed.length})`, "retry-result") : "",
    mode === "cases" && missed.length ? button("Volver a supuestos", "more-cases") : "",
    more && missed.length ? button("Siguiente tanda nueva", "more-topic") : "",
    button("Revisar preguntas", "review-result"),
    missed.length || blanks.length || more || mode === "cases" ? button("Volver al inicio", "home-result") : "",
  ].filter(Boolean).slice(0, 2);
  setMain("results", heading(exam ? "Resultado del simulacro" : "Sesión terminada", esc(title)) + `
    <section class="panel result-panel ${mode === "study" || mode === "review" ? "pr-result" : ""}">
      ${metrics([["Aciertos", r.correct], ["Fallos", r.wrong], ["En blanco", r.blank]])}
      ${answered ? `<p class="result-rate"><strong>${score.format(100 * r.correct / answered)} %</strong> de aciertos entre las respondidas</p>` : ""}
      ${!missed.length && blanks.length ? `<p>Sin fallos. Dejaste ${blanks.length} ${blanks.length === 1 ? "pregunta" : "preguntas"} en blanco.</p>` : ""}
      ${!missed.length && !blanks.length && answered ? `<p>Sin fallos: tanda completa.</p>` : ""}
      ${assisted ? `<p>${assisted} con consulta de apuntes. Volverán en Repaso.</p>` : ""}
      ${result.completed ? `<p>Resumen de esta vuelta. En las vueltas anteriores respondiste ${number.format(result.completed)} preguntas.</p>` : ""}
      ${exam ? `<p><strong>${score.format(r.score)} puntos netos</strong> de ${r.correct + r.wrong + r.blank} · ${r.denom ? `−1/${r.denom} por fallo` : "sin penalización por fallo"}.</p>` : ""}
      <div class="actions">${primary}${secondary.join("")}</div>
    </section>`);
  if (get("review-result")) get("review-result").onclick = () => resultQuestion(0);
  if (get("home-result")) get("home-result").onclick = () => go("home");
  if (more && get("more-topic")) get("more-topic").onclick = () => startTopicPractice(pdfTopicFor(more.id), false, more.size || 15);
  if (mode === "cases" && get("more-cases")) get("more-cases").onclick = () => go(result.caseReturn || "cases");
  if (get("first-miss")) get("first-miss").onclick = () => resultQuestion(result.questions.indexOf(missed[0]));
  if (get("first-blank")) get("first-blank").onclick = () => resultQuestion(blanks[0]);
  if (get("retry-result")) get("retry-result").onclick = () => {
    const { context, guide, compact } = result;
    loadSession("study", async () => ({ title: "Volver a intentar las falladas", rows: missed, context, guide, compact, correctionReplay: true }));
  };
}

function resultQuestion(index) {
  setSesion(result.mode === "exam" ? "examen" : "practica");
  const q = result.questions[index];
  const choice = result.answers[index];
  clearQuestionPdf(result);
  setQuestionMain("results", `
    ${questionPosition("Corrección", index + 1, result.questions.length)}
    <div class="session-grid ${result.mode === "study" || result.mode === "review" ? "pr-session" : ""}"><article class="question-panel">
      ${questionMeta(q, true)}${correctedQuestion(q, choice)}</article>
      <aside class="insight" aria-label="Explicación">${answerBody(q, choice, false, result.context)}</aside>
    </div>
    <div class="session-actions">
      ${button("Resultado", "summary-result")}${index ? button("Anterior", "previous-result") : ""}${caseContextAction(result, q)}${questionPdfAction(q)}
      ${index + 1 < result.questions.length ? button("Siguiente", "next-result", "primary") : ""}
    </div>`);
  attachTheory(q);
  bindMarkers(q);
  bindCaseContext(result, q);
  bindQuestionPdf(q);
  revealCorrectionDetails();
  get("summary-result").onclick = showResult;
  if (get("previous-result")) get("previous-result").onclick = () => resultQuestion(index - 1);
  if (get("next-result")) get("next-result").onclick = () => resultQuestion(index + 1);
}

function updateDownloads(data) {
  savedDownloads = new Map(data.packs.map(pack => [pack.id, pack]));
  legacyDownload = data.legacy;
  loadedPacks = true;
}

function packRow(pack, saved = false, hasMisses = false) {
  const full = saved ? savedDownloads.get(pack.id) : pack;
  const state = full && packPractice(full);
  const shortState = full && packPractice(full, true);
  const bytes = saved ? pack.assets.reduce((sum, item) => sum + item.bytes, 0) : downloadSize(pack);
  const pending = directory.downloads?.find(item => item.id === pack.id);
  const print = label => `<button type="button" class="button quiet" data-pack-action="${label[0]}">${label[1]}</button>`;
  const topic = pack.kind === "tema";
  const test = topic || pack.kind === "bloque";
  const shortFirst = test && pack.count > 15 && !state;
  const label = test ? (state ? `Continuar · ${state.index + 1}` : "Test completo") : "Abrir supuesto";
  const management = `${pack.kind !== "escrito" && hasMisses ? print(["missed", "Repasar falladas"]) : ""}
    ${pending && pending.file !== pack.file && studyOnline() ? print(["download", "Actualizar"]) : ""}
    ${print(["delete", "Borrar descarga"])}`;
  return `<article class="download-row${saved ? " is-saved" : ""}" data-pack-card="${esc(pack.id)}">
    <div><h3>${esc(pack.title)}</h3><p class="muted">${pack.count} ${pack.kind === "escrito" ? "ejercicios" : "preguntas"}
      · ${megabytes(bytes)}${saved ? ' · <strong class="ready-pack">Listo sin conexión</strong>' : ""}</p></div>
    <div class="actions">
      ${saved ? `${topic && pack.withPdfs ? print(["read", "Resumen y esquema"]) : ""}
        ${topic && pack.withPdfs ? print(["pdf", "Temario PDF"]) : ""}
        ${test && pack.count > 15 ? `<button type="button" class="button ${shortFirst ? "primary" : "quiet"}" data-pack-action="short">${shortState ? `Continuar tanda · ${shortState.index + 1}` : "15 preguntas"}</button>` : ""}
        <button type="button" class="button ${shortFirst ? "" : "primary"}" data-pack-action="open">${label}</button>
        <details class="download-manage"><summary>Gestionar</summary><div>${management}</div></details>`
      : `<button type="button" class="button primary" data-pack-action="download"${studyOnline() ? "" : " disabled"}>${topic && pack.pdfs.length ? "Descargar tema" : "Descargar"}</button>`}
    </div><p class="pack-feedback muted" role="status" hidden></p>
  </article>`;
}

async function startDownloadTest(pack, short = false, previous = packPractice(pack, short)) {
  if (!previous) return loadSession("study", async () => {
    const data = await json(pack.file);
    return { title: pack.title, pack, material: data, short,
      rows: short ? studySample(data.rows, 15, true) : data.rows };
  });
  const stamp = ++launchVersion;
  try {
    const material = await json(pack.file);
    if (launchVersion !== stamp) return;
    const source = material.rows ?? material.case?.questions ?? [];
    const byId = new Map(source.map(q => [q.id, q]));
    const questions = previous.questionIds.map(id => byId.get(id));
    if (questions.some(q => !q)) {
      clearSavedPractice(previous);
      notify("El conjunto de preguntas ha cambiado. Empieza una nueva tanda para esta edición.");
      return;
    }
    session = { ...previous, packFile: pack.file, questions, material };
    renderSession(true, Number.isInteger(session.answers[session.index]));
  } catch (error) {
    if (launchVersion === stamp) notify(error.message);
  }
}

async function openDownload(pack, action) {
  if (action === "missed") {
    const version = launchVersion;
    const material = await json(pack.file);
    if (version !== launchVersion) return;
    const rows = (material.rows ?? material.case?.questions ?? []).filter(q => progress.needsRetry(cards.get(q.id)));
    if (!rows.length) return notify("No hay preguntas falladas pendientes en esta descarga.");
    return loadSession(material.case ? "cases" : "study", async () => ({
      title: `Falladas · ${pack.title}`, rows, pack, material, retry: true,
      context: material.case?.context, guide: material.case?.guide,
    }));
  }
  if (action === "open" && pack.kind === "caso") {
    activeView = "cases";
    return prepareCase(pack.id.slice(5), pack);
  }
  if (action === "open" && pack.kind === "escrito") {
    activeView = "cases";
    return openPractice(pack.id.slice(8), pack);
  }
  if (action === "read" || action === "pdf") {
    const data = await json(pack.file);
    const topic = data.topic;
    if (topic) openPdf(action === "read" && topic.reading ?
      { ...topic, ...topic.reading, title: `${topic.title} · Lectura de estudio` } : topic);
    return;
  }
  return startDownloadTest(pack, action === "short");
}

const downloadPreferences = { tab: "tema", modes: {}, groups: {}, blocks: {} };
const downloadGroups = { "tai-2026": "TAI 2026", "cyl-soporte-2026": "Soporte CyL", "otros-c1": "Otros exámenes C1",
  "II + III": "Bloques II + III · Desarrollo", "II + IV": "Bloques II + IV · Sistemas",
  III: "Bloque III · Desarrollo", IV: "Bloque IV · Sistemas", "other-cases": "Otros supuestos" };
const downloadGroupName = id => downloadGroups[id] ?? id;
let refreshDownloadConnection;

function downloadsView() {
  if (android) {
    refreshDownloadConnection = null;
    setMain("downloads", heading("Biblioteca sin conexión") + `<div class="of-extras"><section class="panel"><p id="library-status" role="status"></p>
      <progress id="library-transfer" max="100" value="0" aria-label="Descarga de la biblioteca" hidden></progress>
      <div class="actions">${button("Temario", "library-topics", "primary")}${button("Tests", "library-tests")}${button("Supuestos", "library-cases")}</div></section></div>`);
    get("library-topics").onclick = () => go("library");
    get("library-tests").onclick = () => go("study");
    get("library-cases").onclick = () => go("cases");
    renderLibraryStatus();
    checkStudyConnection();
    return;
  }
  const catalog = directory.downloads ?? [];
  const byId = new Map(catalog.map(pack => [pack.id, pack]));
  const direct = byId.get(packSelection);
  const preference = downloadPreferences;
  let tab = direct ? (["caso", "escrito"].includes(direct.kind) ? "caso" : direct.kind) : preference.tab;
  let kind = tab === "caso" ? (direct?.kind ?? preference.modes.caso ?? "caso") : tab;
  let scope = direct ? (savedDownloads.has(direct.id) ? "saved" : "catalog") : preference.modes.scope;
  let query = "";
  let limit = 12;
  let operation = false;
  setMain("downloads", heading("Descargas") + `<div class="of-extras">
    <section class="panel download-panel">
      <nav class="download-tabs" id="download-tabs" aria-label="Tipo de material">
        ${[["tema", "Temas"], ["bloque", "Tests por bloque"], ["caso", "Supuestos"]].map(([key, title]) =>
          `<button type="button" class="button quiet" data-download-tab="${key}">${title}</button>`).join("")}
      </nav>
      <div class="download-toolbar">
        <div class="download-segments" aria-label="Ubicación del material">
          <button type="button" class="button quiet" id="show-catalog">Catálogo</button>
          <button type="button" class="button quiet" id="show-saved">En dispositivo</button>
        </div>
        <label class="sr-only" for="download-query">Buscar material</label>
        <input type="search" id="download-query" placeholder="Buscar por número o nombre">
        <p id="download-connection" class="download-connection muted" role="status"></p>
      </div>
      <div class="download-filters" id="download-filters">
        <label class="field" id="download-kind-label">Modalidad<select id="download-kind">${option("caso", "Tipo test")}${option("escrito", "Escritos")}</select></label>
        <label class="field" id="download-group-label"><span id="download-group-name">Programa</span><select id="download-group"></select></label>
        <label class="field" id="download-block-label">Bloque<select id="download-block"></select></label>
      </div>
      <section id="download-catalog" aria-label="Catálogo"><div id="download-results"></div></section>
      <section id="download-device" aria-label="En este dispositivo">
        <div class="downloads-heading"><h2 class="sr-only">En este dispositivo</h2><p id="download-storage" class="muted" hidden></p></div>
        <div id="download-saved"></div>
        <button type="button" class="button quiet" id="remove-legacy" hidden>Borrar la antigua descarga general</button>
      </section>
      <p class="sr-only" id="download-selection" aria-live="polite"></p>
    </section></div>`);
  const area = get("download-saved"), list = get("download-results"), formKind = get("download-kind");
  const group = get("download-group"), block = get("download-block"), search = get("download-query");
  const removeLegacy = get("remove-legacy"), catalogPanel = get("download-catalog"), devicePanel = get("download-device");
  const showCatalog = get("show-catalog"), showSaved = get("show-saved");
  const storage = get("download-storage"), status = get("download-connection");
  const scopeFor = () => scope ?? (studyOnline() ? "catalog" : "saved");
  const groupOf = pack => pack.group ?? (pack.kind === "caso" || pack.kind === "escrito" ? "other-cases" : "");
  const sortNames = new Intl.Collator("es", { numeric: true });
  const activeItems = () => {
    const saved = scopeFor() === "saved";
    return (saved ? [...savedDownloads.values()].map(item => ({ ...byId.get(item.id), ...item })) : catalog)
      .filter(pack => pack.kind === kind);
  };

  function updateFilters(items) {
    get("download-kind-label").hidden = tab !== "caso";
    if (tab === "caso") formKind.value = kind;
    get("download-group-name").textContent = kind === "caso" ? "Bloque o procedencia" : "Programa";
    const groups = [...new Set(items.map(groupOf).filter(Boolean))].sort((a, b) => sortNames.compare(downloadGroupName(a), downloadGroupName(b)));
    get("download-group-label").hidden = !groups.length;
    const preferred = direct && packSelection ? groupOf(direct) : preference.groups[kind];
    group.innerHTML = option("", "Todos") + groups.map(key => option(key, downloadGroupName(key))).join("");
    group.value = groups.includes(preferred) ? preferred : preferred === undefined && groups.includes("tai-2026") &&
      kind === "tema" && scopeFor() === "catalog" ? "tai-2026" : "";
    const blocks = [...new Set(items.filter(pack => !group.value || groupOf(pack) === group.value).map(pack => pack.block).filter(Boolean))]
      .sort((a, b) => sortNames.compare(a, b));
    get("download-block-label").hidden = !blocks.length;
    block.innerHTML = option("", "Todos") + blocks.map(key => option(key, key)).join("");
    const blockKey = packSelection ? direct?.block : preference.blocks[kind];
    block.value = blocks.includes(blockKey) ? blockKey : "";
  }

  function render() {
    if (!area.isConnected) return;
    const connected = studyOnline(), saved = scopeFor() === "saved";
    const items = activeItems();
    updateFilters(items);
    catalogPanel.hidden = saved;
    devicePanel.hidden = !saved;
    status.textContent = android ? (connected ? "PC conectado por Wi‑Fi" : "PC sin conexión") : (connected ? "" : "Sin conexión");
    showCatalog.setAttribute("aria-pressed", String(!saved));
    showSaved.setAttribute("aria-pressed", String(saved));
    const total = [...downloadAssets([...savedDownloads.values()]).values()].reduce((sum, size) => sum + size, 0);
    storage.hidden = !total;
    storage.textContent = total ? `${megabytes(total)} guardados` : "";
    removeLegacy.hidden = !legacyDownload;
    get("download-tabs").querySelectorAll("[data-download-tab]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.downloadTab === tab));
    });
    const text = searchKey(query.trim());
    const filtered = items.filter(pack => (!packSelection || pack.id === packSelection) &&
      (!group.value || groupOf(pack) === group.value) && (!block.value || pack.block === block.value) &&
      text.split(/\s+/).every(word => searchKey(`${pack.title} ${downloadGroupName(groupOf(pack))} ${pack.block ?? ""}`).includes(word)));
    const grouped = new Map();
    for (const pack of filtered) {
      const groupLabel = downloadGroupName(groupOf(pack));
      const label = kind === "tema" || kind === "escrito" ?
        [group.value ? "" : groupLabel, pack.block].filter(Boolean).join(" · ") || groupLabel : groupLabel;
      if (!grouped.has(label)) grouped.set(label, []);
      grouped.get(label).push(pack);
    }
    const target = saved ? area : list;
    const hasMisses = [...cards.values()].some(progress.needsRetry);
    let remaining = limit;
    target.innerHTML = [...grouped].map(([label, packs]) => {
      if (!remaining) return "";
      const visible = packs.slice(0, remaining);
      remaining -= visible.length;
      return `<section class="download-group">${label ? `<h3>${esc(label)}</h3>` : ""}<div class="download-grid">
        ${visible.map(pack => packRow(savedDownloads.has(pack.id) ? { ...pack, ...savedDownloads.get(pack.id) } : pack,
          savedDownloads.has(pack.id), hasMisses)).join("")}</div></section>`;
    }).join("") || `<p class="muted">${saved && !loadedPacks ? "Comprobando descargas…" : saved && !savedDownloads.size ?
      "Aún no tienes descargas." : "No hay materiales con estos filtros."}</p>`;
    if (filtered.length > limit) target.insertAdjacentHTML("beforeend", `<div class="actions">${button("Ver más", "download-more")}</div>`);
    if (packSelection) target.insertAdjacentHTML("beforeend", `<div class="actions">${button("Quitar filtro del material", "download-reset")}</div>`);
    if (saved) list.replaceChildren(); else area.replaceChildren();
    get("download-selection").textContent = `${filtered.length} materiales`;
    if (get("download-reset")) get("download-reset").onclick = reset;
    if (get("download-more")) get("download-more").onclick = () => {
      const first = limit;
      limit += 12;
      render();
      target.querySelectorAll("[data-pack-card]")[first]?.querySelector("button")?.focus();
    };
  }

  function reset() { packSelection = ""; limit = 12; render(); }
  get("download-tabs").onclick = event => {
    const target = event.target.closest("[data-download-tab]");
    if (!target || operation) return;
    tab = preference.tab = target.dataset.downloadTab;
    kind = tab === "caso" ? preference.modes.caso ?? "caso" : tab;
    search.value = query = "";
    reset();
  };
  showCatalog.onclick = () => { if (!operation) { scope = preference.modes.scope = "catalog"; reset(); } };
  showSaved.onclick = () => { if (!operation) { scope = preference.modes.scope = "saved"; reset(); } };
  formKind.onchange = () => { kind = preference.modes.caso = formKind.value; reset(); };
  group.onchange = () => { preference.groups[kind] = group.value; preference.blocks[kind] = ""; reset(); };
  block.onchange = () => { preference.blocks[kind] = block.value; reset(); };
  search.oninput = () => { query = search.value; reset(); };
  refreshDownloadConnection = () => { if (!operation) render(); };
  render();

  async function mutate(type, pack, card, actionButton) {
    if (operation) return;
    operation = true;
    const status = card?.querySelector(".pack-feedback");
    if (status) { status.hidden = false; status.textContent = type === "packs-save" ? "Preparando descarga…" : "Borrando archivos…"; }
    actionButton.disabled = true;
    try {
      if (type === "packs-save") navigator.storage?.persist?.().catch(() => {});
      const data = await downloadCommand(type, pack ? { id: pack.id, withPdfs: true } : {}, (bytes, total) => {
        if (status?.isConnected) status.textContent = `Descargando · ${Math.round(bytes / total * 100)} %`;
      });
      if (type === "packs-delete") cached.delete(pack.file);
      updateDownloads(data);
      render();
      const material = document.querySelector(`[data-pack-card="${pack?.id}"]`);
      material?.querySelector("button")?.focus();
      notify(type === "packs-save" ? "Descarga lista sin conexión." : "Descarga borrada. El progreso se conserva.");
    } catch (error) {
      if (status?.isConnected) status.textContent = error.message;
      else notify(error.message);
    } finally {
      if (actionButton.isConnected) actionButton.disabled = false;
      operation = false;
    }
  }

  removeLegacy.onclick = () => mutate("packs-delete-legacy", null, null, removeLegacy);
  for (const section of [area, list]) section.onclick = event => {
    const trigger = event.target.closest("[data-pack-action]");
    if (!trigger || operation) return;
    const card = trigger.closest("[data-pack-card]");
    const pack = savedDownloads.get(card.dataset.packCard) ?? byId.get(card.dataset.packCard);
    if (!pack) return;
    const action = trigger.dataset.packAction;
    if (action === "download") mutate("packs-save", pack, card, trigger);
    else if (action === "delete") mutate("packs-delete", pack, card, trigger);
    else openDownload(pack, action).catch(error => notify(error.message));
  };

  if (!enableDownloads()) {
    loadedPacks = true;
    area.innerHTML = '<p>Abre la academia mediante su dirección HTTPS para descargar en la tablet.</p>';
    list.querySelectorAll('[data-pack-action="download"]').forEach(btn => { btn.disabled = true; });
    return;
  }
  downloadCommand("packs-list").then(data => {
    updateDownloads(data);
    render();
  }).catch(error => {
    if (area.isConnected) area.textContent = error.message;
  });
}

function renderLibraryStatus() {
  const status = get("library-status"), transfer = get("library-transfer");
  if (!status || !transfer) return;
  const state = nativeLibrary;
  transfer.hidden = !state.syncing || !state.total;
  const percent = state.total ? Math.floor(state.bytes / state.total * 100) : 0;
  if (!transfer.hidden) transfer.value = percent;
  status.textContent = state.syncing && state.total ? `Descargando la biblioteca · ${percent} %` :
    state.updated ? "Biblioteca nueva descargada. Se aplica al volver a Inicio." :
    state.error || (state.complete ? `Biblioteca completa disponible sin conexión · ${megabytes(state.size)}` :
      state.connected ? "Comprobando la biblioteca con el PC…" : "La biblioteca se descargará al abrir la app en la Wi‑Fi de casa.");
}

async function init() {
  if (location.protocol === "file:") return;
  directory = await json("indice.json", false);
  if (android) { const offlineLabel = get("offline")?.querySelector(".bar-label"); if (offlineLabel) offlineLabel.textContent = "Biblioteca"; }
  checkStudyConnection();
  window.addEventListener("online", checkStudyConnection);
  window.addEventListener("offline", checkStudyConnection);
  if (android) {
    window.addEventListener("focus", checkStudyConnection);
    setInterval(() => { if (!document.hidden) checkStudyConnection(); }, 6000);
  }
  definitions = glossaryLookup(directory.glossary ?? []);
  blockNames = Object.fromEntries(directory.blocks.map(b => [b.id, b.name.split(" · ")[0]]));
  await progress.migrateLegacy();
  await refreshCards();
  main.addEventListener("click", event => {
    const packButton = event.target.closest("[data-pack-go]");
    if (packButton?.dataset.packGo) {
      packSelection = packButton.dataset.packGo;
      go("downloads");
      document.querySelector(`[data-pack-card="${packSelection}"]`)?.querySelector("button")?.focus();
      return;
    }
    const target = event.target.closest("[data-collection-pdf]");
    if (!target) return;
    const collection = directory.pdfCollection;
    const doc = collection?.documents[target.dataset.collectionPdf];
    const page = Number(target.dataset.collectionPage);
    if (doc && Number.isInteger(page) && page >= 1 && page <= doc.pages) {
      openPdf({ ...doc, title: target.dataset.collectionTitle, label: `${doc.title} · ${collection.author}` }, page);
    }
  });
  document.addEventListener("click", event => {
    const target = event.target.closest("[data-view], [data-go], .brand");
    if (!target) return;
    event.preventDefault();
    go(target.dataset.view || target.dataset.go || "home");
  });
  const masSheet = get("mas-sheet");
  get("mas-toggle")?.addEventListener("click", () => masSheet?.hidden ? openMasSheet() : closeMasSheet(true));
  masSheet?.addEventListener("click", event => {
    if (event.target.closest("[data-mas-close]")) closeMasSheet(true);
  });
  masSheet?.addEventListener("keydown", event => {
    if (event.key !== "Tab" || masSheet.hidden) return;
    const focusables = [...masSheet.querySelectorAll("a[href], button, input, select, [tabindex]")]
      .filter(el => el.tabIndex >= 0 && !el.disabled && el.getClientRects().length);
    if (!focusables.length) return;
    const first = focusables[0], last = focusables[focusables.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && masSheet && !masSheet.hidden) closeMasSheet(true);
  });
  masSheet?.querySelectorAll('input[name="of-theme"]').forEach(input => {
    const theme = savedTheme();
    input.checked = input.value === (["light", "dark"].includes(theme) ? theme : "auto");
    input.addEventListener("change", () => applyTheme(input.value));
  });
  document.addEventListener("keydown", event => {
    const key = event.key.toLowerCase();
    const resultShortcut = activeView === "results" && (key === "e" || key === "p");
    if ((activeView !== "session" && !resultShortcut) || document.querySelector("dialog[open]") || event.repeat || event.ctrlKey || event.altKey || event.metaKey ||
        event.target.closest("input, textarea, select, [contenteditable], #question-pdf")) return;
    const index = /^[1-4]$/.test(key) ? Number(key) - 1 : key.length === 1 ? "abcd".indexOf(key) : -1;
    const target = index >= 0 ? main.querySelector(`[data-choice="${index}"]:enabled`)
      : key === "m" ? get("doubt") : key === "!" ? get("report") : key === "s" ? get("skip-question")
      : key === " " && !event.target.closest("button, a, summary") ? get("show-choices")
      : key === "enter" && !event.target.closest("button, a, summary") ? get("next")
      : key === "t" ? main.querySelector(".answer-theory > summary") ?? get("read-theory")
      : key === "p" ? get("answer-pdf") : key === "e" ? get("show-case-context") : null;
    if (target && !target.disabled) {
      target.click();
      event.preventDefault();
    }
  });
  if (enableDownloads()) downloadCommand("packs-list").then(data => {
    updateDownloads(data);
    if (activeView === "home") home();
  }).catch(() => {});
  if (location.hostname === "127.0.0.1" && location.pathname === "/app/estudio.html") get("legacy-link").hidden = false;
  session = await progress.activeExam();
  if (session?.paused) {
    pausedExam = session;
    session = null;
    home();
  } else if (session?.mode === "exam") {
    renderSession();
    startClock();
  } else home();
  const primaryNav = get("primary-nav");
  if (primaryNav) primaryNav.inert = false;
  document.querySelectorAll('[data-view="progress"]').forEach(btn => { btn.disabled = false; });
}

init().catch(error => {
  main.innerHTML = `<section class="panel"><h1>El estudio no se ha podido cargar</h1><p>${esc(error.message)}</p>
    <p><button class="button primary" id="reload">Volver a intentar</button></p></section>`;
  get("reload").onclick = () => location.reload();
});
