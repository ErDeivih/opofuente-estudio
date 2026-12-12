import { questionKey } from "./estudio-recorrido.mjs";

const sizeOf = { checkpoint: 5, final: 15 };

// Dos preguntas con el mismo enunciado salvo las cifras son la misma plantilla.
const templateOf = question => {
  const text = (question.e || "").toLowerCase().replace(/\d+/g, "#").replace(/\s+/g, " ").trim().slice(0, 160);
  return text || `:${question.id}`;
};

export function guidedQuestions(route, rows) {
  const tests = new Map(rows.map(q => [q.id, q]));
  const added = (route.relatedQuestions ?? []).map(q => [q.id, q]);
  const bank = new Map([...route.testIds.map(id => [id, tests.get(id)]).filter(([, q]) => q), ...added]);
  for (const q of route.practical) {
    bank.set(q.id, { ...q, ...bank.get(q.id), guidedCase: q.guidedCase });
  }
  return bank;
}

export function sampleGuided(route, bank, kind, sectionId, previous = [], random = Math.random) {
  const sections = new Map(route.sections.map(s => [s.id, s]));
  const ids = kind === "checkpoint" ? sections.get(sectionId).questionIds :
    [...route.testIds, ...(route.relatedQuestions ?? []).map(q => q.id), ...route.practical.map(q => q.id)];
  const seen = new Set(previous);
  const picked = new Set();
  const result = [];
  const counts = new Map();
  const pool = ids.filter(id => bank.has(id)).map(id => {
    const question = bank.get(id);
    const section = route.questionSections[id];
    const exam = question.exam ? 2 : 1;
    const reasons = question.w?.some(Boolean) ? (kind === "checkpoint" ? 5 : 1.25) : 1;
    const freshness = seen.has(id) ? .45 : 1;
    return { question, section, rank: -Math.log(Math.max(Number.EPSILON, 1 - random())) / (exam * reasons * freshness) };
  });
  const available = row => !picked.has(questionKey(row.question));
  const templates = new Set();
  const take = row => {
    if (!row) return;
    const { question, section } = row;
    templates.add(templateOf(question));
    picked.add(questionKey(question));
    counts.set(section, (counts.get(section) ?? 0) + 1);
    result.push({ id: question.id, section: section ?? null, title: sections.get(section)?.title ?? "Sin apartado identificado" });
  };
  if (kind === "checkpoint") {
    pool.sort((a, b) => Number(Boolean(b.question.w?.some(Boolean))) - Number(Boolean(a.question.w?.some(Boolean))) ||
      Number(seen.has(a.question.id)) - Number(seen.has(b.question.id)) || a.rank - b.rank);
    for (const row of pool) {
      if (result.length >= sizeOf.checkpoint) break;
      if (available(row) && !templates.has(templateOf(row.question))) take(row);
    }
    if (result.length < sizeOf.checkpoint) {
      for (const row of pool) {
        if (available(row)) take(row);
        if (result.length >= sizeOf.checkpoint) break;
      }
    }
    return result;
  }

  const remaining = () => pool.filter(available);
  const penalty = row => {
    const weight = sections.get(row.section)?.weight ?? .8;
    return (1 + 1.25 * (counts.get(row.section) ?? 0)) / Math.sqrt(weight);
  };
  const ranked = (a, b) => a.rank * penalty(a) - b.rank * penalty(b);
  const usedCases = new Set();
  for (let n = 0; n < 3; n++) {
    const practical = remaining().filter(row => row.question.guidedCase && !usedCases.has(row.question.guidedCase))
      .sort((a, b) => Number(Boolean(b.section)) - Number(Boolean(a.section)) || ranked(a, b))[0];
    if (!practical) break;
    usedCases.add(practical.question.guidedCase);
    take(practical);
  }
  while (result.length < sizeOf.final) {
    const all = remaining();
    if (!all.length) break;
    const fresh = all.filter(row => !templates.has(templateOf(row.question)));
    const candidates = fresh.length ? fresh : all;
    const theory = candidates.filter(row => !row.question.guidedCase);
    const mix = theory.length ? theory : candidates;
    const uncovered = mix.filter(row => row.section && !counts.has(row.section));
    take((uncovered.length ? uncovered : mix).sort(ranked)[0]);
  }
  // Intercala las preguntas de supuesto y los apartados en el orden de presentación.
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

export const guidedAttemptKey = (kind, section) => kind === "checkpoint" ? section : kind;

export function makeGuidedAttempt(kind, section, items, now = Date.now(), id = crypto.randomUUID()) {
  return { id, kind, section, items, date: now, answers: [] };
}

export function guidedSummary(attempt, date = Date.now()) {
  const groups = new Map();
  let correct = 0;
  attempt.items.forEach((item, index) => {
    const group = groups.get(item.section) ?? { section: item.section, title: item.title, total: 0, correct: 0 };
    const hit = Number(attempt.answers[index]?.correct === true);
    group.total++;
    group.correct += hit;
    groups.set(item.section, group);
    correct += hit;
  });
  return { ...attempt, date, correct, total: attempt.items.length, groups: [...groups.values()] };
}

export function answerGuided({ id, index, choice, correct, now }, attempt) {
  if (attempt?.id !== id || attempt.answers.length !== index || index >= attempt.items.length) return null;
  return { ...attempt, answers: [...attempt.answers, { choice, correct, date: now }] };
}

// --- U2b: helpers puros de presentación (sin DOM) ---

// Devuelve el HTML estructurado del apartado si U1 ya lo generó; si no, null
// (la vista cae entonces a `text` con el renderizador de lectura existente).
export function sectionReadingHtml(section) {
  const html = section?.html;
  return typeof html === "string" && html.trim() ? html : null;
}

// Estado visible de un nodo de la ruta: etiqueta, tono y si es el nodo actual.
export function routeNodeState({ read, done, active, hasQuestions, sinControl, current }) {
  if (active && !done) return { label: `Control en curso · ${active.answers.length}/${active.items.length}`, tone: "blue", done: false, current: true };
  if (done) return { label: `Leído · ${done.correct}/${done.total}`, tone: "", done: true, current: Boolean(current) };
  if (read && hasQuestions && !sinControl) return { label: "Falta el control", tone: "amber", done: false, current: Boolean(current) };
  if (read) return { label: "Leído", tone: "muted", done: false, current: Boolean(current) };
  return { label: "Por leer", tone: "muted", done: false, current: Boolean(current) };
}

export function percentOf(correct, total) {
  return total > 0 ? Math.round(100 * correct / total) : 0;
}

// Grupo con peor proporción de aciertos entre los que tienen fallos (para
// «Empieza por …» en el resultado). Null si no hay fallos.
export function weakestGroup(groups) {
  let weakest = null;
  for (const group of groups ?? []) {
    if (!group?.total || group.correct >= group.total) continue;
    if (!weakest) { weakest = group; continue; }
    const ratio = group.correct / group.total, bestRatio = weakest.correct / weakest.total;
    if (ratio < bestRatio || (ratio === bestRatio && group.total - group.correct > weakest.total - weakest.correct)) weakest = group;
  }
  return weakest;
}

// Patrón de siglas/términos del glosario, con las mismas reglas que
// glossaryLookup de estudio-orientacion.mjs (nombres por longitud, variante
// con mayúscula inicial y plural opcional fuera del grupo capturado).
export function termPattern(entries) {
  const names = new Set();
  for (const row of entries ?? []) {
    const name = row?.[0];
    if (typeof name !== "string" || !name) continue;
    names.add(name);
    if (/^\p{Ll}/u.test(name)) names.add(name[0].toUpperCase() + name.slice(1));
  }
  const sorted = [...names].sort((a, b) => b.length - a.length);
  if (!sorted.length) return null;
  return new RegExp(String.raw`(?:^|[^\p{L}\p{N}_])(${sorted.map(name => name.replace(/[.*+?^$(){}|[\]\\]/g, "\\$&")).join("|")})(?:s)?(?![\p{L}\p{N}_])`, "gu");
}

// Con más de una docena de siglas pulsables en un ámbito, las pastillas
// saturan la lectura (46 en el apartado 9 de b4-t09): la vista pasa entonces
// a subrayado discreto (ver .gt-dense en estudio-tema.css).
export function esGlosarioDenso(count) {
  return Number(count) > 12;
}

// Clave de «primera aparición» del glosario (U6-G2): las variantes de
// mayúscula inicial cuentan como el mismo término; el plural ya lo deja
// fuera del grupo capturado termPattern.
export function claveTermino(term) {
  return String(term ?? "").toLowerCase();
}

// ¿La aparición ya trae su desarrollo entre paréntesis pegado? (U6-G2,
// consenso spark 9). `antes` es el texto que precede al término y `despues`
// el que sigue (ambos pueden unir varios nodos de texto vecinos). Hay
// desarrollo cercano si el término va seguido de inmediato de un paréntesis
// que cierra a ≤70 caracteres (un desarrollo de ~60 caracteres) o si el
// término es la sigla dentro del paréntesis, «( SIGLA )», escrita tras el
// nombre completo. Ante la duda (sin paréntesis pegado) se enlaza.
export function desarrolloEntreParentesisCercano(antes, despues) {
  const ahead = String(despues ?? "");
  if (/\(\s*$/.test(String(antes ?? "")) && /^\s*\)/.test(ahead)) return true;
  const apertura = /^\s{0,4}\(/.exec(ahead);
  if (!apertura) return false;
  const cierre = ahead.indexOf(")", apertura[0].length);
  return cierre > 0 && cierre <= 70;
}

// Fuente del enunciado visible al pie del control: solo si se lee como una
// fuente de verdad. Devuelve el texto limpio o "" para ocultarlo: hacen
// falta al menos dos palabras largas con vocal, las cortas no pueden ser la
// mitad o más, y se rechazan la letra suelta sin vocal (p. ej. «C»), las
// siglas cortas sin vocal («JCM») y los marcadores con «@» («@PERDIDO …»).
export function fuenteLegible(raw) {
  if (typeof raw !== "string") return "";
  const clean = raw.replace(/\s+/g, " ").trim();
  if (clean.length < 12 || clean.includes("@")) return "";
  const tokens = clean.split(" ").map(t => t.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "")).filter(Boolean);
  const words = tokens.filter(t => /^\p{L}+$/u.test(t));
  const longWords = words.filter(t => t.length >= 4 && /[aeiouáéíóúü]/i.test(t));
  if (longWords.length < 2) return "";
  const cortas = words.filter(t => t.length < 4);
  if (cortas.length * 2 >= words.length) return "";
  const criptica = words.some(word =>
    (word.length === 1 && !/^[aeiouyáéíóúü]$/i.test(word)) ||
    (/^\p{Lu}+$/u.test(word) && word.length >= 2 && word.length <= 4 && !/[AEIOUÁÉÍÓÚÜ]/.test(word)));
  return criptica ? "" : clean;
}

// Siguiente paso de estudio de un programa (contrato U4 con Inicio, paquete C).
// Pura y sin DOM: `estudios` son filas de guidedStudy (todas o del programa) y
// `temas` el catálogo pdfTopics con `guided`. Prioridad: una tanda interrumpida
// (control, repaso de fallos o test final) manda sobre la lectura anterior; sin
// historial devuelve { tipo: "elegir" }. Sin datos de ruta no se conoce el orden
// de apartados: si el apartado en curso ya está terminado, `apartadoId` es null
// y la vista del tema lo resuelve con su ruta (ver contrato-u4.md).
export function siguientePaso(programa, estudios = [], temas = []) {
  const elegir = detalle => ({ programa, temaId: null, temaLabel: null, apartadoId: null,
    tipo: "elegir", etiqueta: "Elegir tema", detalle: detalle ?? "" });
  const catalogo = (temas ?? []).filter(t => t && t.program === programa && t.guided);
  const porId = new Map(catalogo.map(t => [t.id, t]));
  const conProgreso = row => row && (row.section || row.read?.length || row.history?.length ||
    Object.keys(row.active ?? {}).length);
  const filas = (estudios ?? []).filter(row => porId.has(row?.id) && conProgreso(row));
  if (!filas.length) return elegir();
  const masReciente = [...filas].sort((a, b) => (b.updated ?? 0) - (a.updated ?? 0));
  const paso = (row, tipo, apartadoId, etiqueta, detalle, extra = {}) => ({
    programa, temaId: row.id, temaLabel: porId.get(row.id)?.label ?? null, apartadoId, tipo, etiqueta, detalle, ...extra });
  const avance = attempt => ({ respondidas: attempt?.answers?.length ?? 0, total: attempt?.items?.length ?? 0 });

  const interrumpida = masReciente.find(row => Object.keys(row.active ?? {}).length);
  if (interrumpida) {
    if (interrumpida.active.final) {
      const a = avance(interrumpida.active.final);
      return paso(interrumpida, "final", null, "Continuar test final",
        `Test final a medias · ${a.respondidas} de ${a.total} respondidas`, a);
    }
    const claveControl = Object.keys(interrumpida.active).find(k => k !== "final" && k !== "retry");
    if (claveControl) {
      const a = avance(interrumpida.active[claveControl]);
      return paso(interrumpida, "control", claveControl, "Retomar control",
        `Control a medias · ${a.respondidas} de ${a.total} respondidas`, a);
    }
    if (interrumpida.active.retry) {
      const a = avance(interrumpida.active.retry);
      return paso(interrumpida, "control", null, "Retomar repaso de fallos",
        `Repaso de fallos en curso · ${a.respondidas} de ${a.total} respondidas`, { ...a, repaso: true });
    }
  }

  const row = masReciente[0];
  const tema = porId.get(row.id);
  const hechos = new Set((row.history ?? []).filter(h => h.kind === "checkpoint").map(h => h.section));
  const finalHecho = (row.history ?? []).some(h => h.kind === "final");
  // Regla única de siguiente paso (U6-G2, consenso deepseek 3): un control
  // pendiente o aplazado (apartado leído sin control en el historial) manda
  // siempre sobre el test final, aunque estén todos los apartados leídos e
  // incluso si el test final ya se hizo una vez. Es la misma prioridad que
  // aplica resolverPaso en la vista (su recorrido por apartados devuelve el
  // control pendiente antes de caer al test final) y el pie de la última
  // sección. La función pura no conoce el orden de la ruta: se toma el
  // primer leído sin control en el orden en que se marcaron como leídos
  // (el recorrido habitual sigue la ruta); la vista lo afina con la ruta
  // al reanudar (open(id, true)).
  const leidos = row.read ?? [];
  const pendienteSid = leidos.find(sid => !hechos.has(sid));
  // Los apartados sin preguntas vinculadas nunca tendrán control en el
  // historial: solo hay pendiente si el nº de controles hechos es menor que
  // el nº de apartados con control del tema (guided.checkpoints del
  // catálogo). Sin ese dato se conserva el criterio anterior por apartado.
  const totalControles = tema.guided?.checkpoints;
  const hayPendiente = pendienteSid !== undefined &&
    (totalControles === undefined || totalControles === null || hechos.size < totalControles);
  if (hayPendiente)
    return paso(row, "control", pendienteSid, "Ir al control", "Falta el control del apartado");

  const totalSecciones = tema.guided?.sections ?? 0;
  const todoLeido = totalSecciones > 0 && leidos.length >= totalSecciones;
  if (todoLeido && !finalHecho)
    return paso(row, "final", null, "Ir al test final", "Falta el test final del tema");
  if (todoLeido && finalHecho) {
    const indice = catalogo.findIndex(t => t.id === row.id);
    const siguiente = catalogo.slice(indice + 1).find(t => t.guided);
    if (!siguiente) return elegir("Programa completado");
    return { programa, temaId: siguiente.id, temaLabel: siguiente.label ?? null, apartadoId: null,
      tipo: "leer", etiqueta: "Continuar lectura", detalle: `${siguiente.label ?? ""} · Sin empezar`.trim() };
  }

  const sid = row.section;
  if (sid && !leidos.includes(sid)) {
    const posicion = row.positions?.[sid] ?? 0;
    return paso(row, "leer", sid, "Continuar lectura",
      posicion > 0 ? "Lectura a medias" : "Apartado en curso", posicion > 0 ? { posicion } : {});
  }
  return paso(row, "leer", null, "Continuar lectura", `${tema.label ?? ""} · En curso`.trim());
}

export function validGuidedStudy(row) {
  const id = value => typeof value === "string" && /^[\w:.-]+$/.test(value);
  const time = value => Number.isFinite(value) && value >= 0;
  const object = value => value && typeof value === "object" && !Array.isArray(value);
  const attempt = a => object(a) && id(a.id) && ["checkpoint", "final", "retry"].includes(a.kind) &&
    (a.section === null || id(a.section)) && time(a.date) && Array.isArray(a.items) && a.items.length > 0 && a.items.length <= 20 &&
    a.items.every(item => object(item) && id(item.id) && (item.section === null || id(item.section)) && typeof item.title === "string") &&
    Array.isArray(a.answers) && a.answers.length <= a.items.length &&
    a.answers.every(answer => object(answer) && Number.isInteger(answer.choice) && answer.choice >= 0 &&
      answer.choice < 4 && typeof answer.correct === "boolean" && time(answer.date));
  return object(row) && id(row.id) && time(row.updated) && (row.section === null || id(row.section)) &&
    object(row.positions) && Object.entries(row.positions).every(([key, value]) => id(key) && time(value)) &&
    Array.isArray(row.read) && row.read.every(id) &&
    object(row.active) && Object.entries(row.active).every(([key, value]) => id(key) && attempt(value)) &&
    Array.isArray(row.history) && row.history.every(a => attempt(a) && a.answers.length === a.items.length && object(a) &&
      a.total === a.items.length && Number.isInteger(a.correct) && a.correct >= 0 && a.correct <= a.total &&
      Array.isArray(a.groups) && a.groups.every(g => object(g) && typeof g.title === "string" &&
        (g.section === null || id(g.section)) && Number.isInteger(g.total) && Number.isInteger(g.correct) &&
        g.correct >= 0 && g.correct <= g.total));
}

