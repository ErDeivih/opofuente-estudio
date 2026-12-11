import { createEmptyCard, fsrs, Rating } from "./vendor/ts-fsrs.mjs";
import { answerGuided, guidedSummary, validGuidedStudy } from "./estudio-tema.mjs";

export { Rating };
const scheduler = fsrs({ enable_fuzz: false });
const database = new Promise((resolve, reject) => {
  const request = indexedDB.open("opofuente-estudio", 1);
  request.onupgradeneeded = () => {
    request.result.createObjectStore("cards", { keyPath: "id" });
    request.result.createObjectStore("exams", { keyPath: "id" });
    request.result.createObjectStore("settings");
  };
  request.onerror = () => reject(request.error);
  request.onsuccess = () => resolve(request.result);
  request.onblocked = () => reject(Error("Cierra otras pestañas de Opofuente y recarga."));
});

function transaction(names, mode, run) {
  return database.then(db => new Promise((resolve, reject) => {
    const tx = db.transaction(names, mode);
    let result;
    tx.oncomplete = () => resolve(result);
    tx.onabort = () => reject(tx.error ?? Error("No se pudo guardar el progreso."));
    try {
      run(tx, data => { result = data; });
    } catch (error) {
      tx.abort();
      reject(error);
    }
  }));
}

function read(store, method, key) {
  return transaction(store, "readonly", (tx, set) => {
    const request = tx.objectStore(store)[method](...(key === undefined ? [] : [key]));
    request.onsuccess = () => set(request.result);
  });
}

export const allCards = () => read("cards", "getAll");
export const allExams = () => read("exams", "getAll");
export const activeExam = () => read("settings", "get", "activeExam");
export const caseDraft = id => read("settings", "get", `case:${id}`);
export const allCaseCompletions = async () => (await read("settings", "get", "completedCases")) ?? {};

const guidedKey = id => `guided:${id}`;
export const allGuidedStudies = () => read("settings", "getAll", IDBKeyRange.bound("guided:", "guided:\uffff"));
export const guidedStudy = id => read("settings", "get", guidedKey(id));

function editGuided(id, stores, change) {
  return transaction(["settings", ...stores], "readwrite", (tx, set) => {
    const settings = tx.objectStore("settings");
    const key = guidedKey(id);
    const lookup = settings.get(key);
    lookup.onsuccess = () => {
      try {
        const previous = lookup.result ?? { id, section: null, positions: {}, read: [], active: {}, history: [] };
        const next = change(previous, tx);
        if (!next) return set(previous);
        next.updated = Date.now();
        settings.put(next, key);
        set(next);
      } catch {
        tx.abort();
      }
    };
  });
}

export function storeGuidedPosition(id, section, offset, complete = false, current = true) {
  return editGuided(id, [], row => {
    if (current) row.section = section;
    row.positions[section] = Math.max(0, Math.round(offset));
    if (complete && !row.read.includes(section)) row.read.push(section);
    return row;
  });
}

export function startGuidedAttempt(id, key, attempt, replace = false) {
  return editGuided(id, [], row => {
    if (row.active[key] && !replace) return null;
    row.active[key] = attempt;
    return row;
  });
}

export function storeGuidedAnswer(id, key, attempt, index, q, choice) {
  if (attempt.items[index]?.id !== q.id || !Number.isInteger(choice) || choice < 0 || choice >= q.o.length) {
    throw Error("Respuesta inv?lida.");
  }
  return editGuided(id, ["cards"], (row, tx) => {
    const now = new Date();
    const correct = choice === q.c;
    const updated = answerGuided({ id: attempt.id, index, choice, correct, now: +now }, row.active[key]);
    if (!updated) return null;
    if (updated.answers.length === updated.items.length) {
      row.history.push(guidedSummary(updated, +now));
      delete row.active[key];
    } else {
      row.active[key] = updated;
    }
    const cards = tx.objectStore("cards");
    const lookup = cards.get(q.id);
    lookup.onsuccess = () => {
      try {
        const card = lookup.result ?? empty(q.id, q.b);
        card.block = q.b;
        cards.put(recordAnswer(card, correct, correct ? Rating.Good : Rating.Again, now));
      } catch {
        tx.abort();
      }
    };
    return row;
  });
}

export function completeCase(id, completed = true) {
  return transaction("settings", "readwrite", tx => {
    const settings = tx.objectStore("settings");
    const previous = settings.get("completedCases");
    previous.onsuccess = () => settings.put({ ...previous.result, [id]: completed ? Date.now() : -Date.now() }, "completedCases");
  });
}

export function storeCaseDraft(id, text) {
  return transaction("settings", "readwrite", tx => {
    const settings = tx.objectStore("settings");
    if (text.trim()) settings.put(text, `case:${id}`);
    else settings.delete(`case:${id}`);
  });
}

export async function storeExam(exam, starting = false) {
  const saved = await transaction("settings", "readwrite", (tx, set) => {
    const settings = tx.objectStore("settings");
    const check = settings.get("activeExam");
    check.onsuccess = () => {
      const current = check.result;
      if (starting ? Boolean(current) : current?.id !== exam.id || current?.revision !== exam.revision) return;
      const next = { ...exam, revision: (exam.revision ?? 0) + 1 };
      settings.put(next, "activeExam");
      set(next);
    };
  });
  if (!saved) throw Error("Hay un cambio en otra pestaña. Recarga para abrir el simulacro guardado.");
  return saved;
}

function empty(id, block) {
  return { id, block, updated: 0, attempts: 0, hits: 0, last: null, doubt: false, errata: false };
}

function recordAnswer(card, correct, rating, now, clearDoubt = false, assisted = false) {
  card.card = scheduler.next(card.card ?? createEmptyCard(now), now, rating).card;
  if (assisted) {
    card.assisted = (card.assisted ?? 0) + 1;
    card.lastAssisted = true;
    card.card.due = new Date(Number(now) + 86_400_000);
  } else delete card.lastAssisted;
  card.attempts++;
  card.hits += Number(correct);
  if (!correct) card.missRecovery = 0;
  else if (card.last === false || card.missRecovery === 0) card.missRecovery = 1;
  else if (card.missRecovery === 1) delete card.missRecovery;
  card.last = correct;
  if (clearDoubt && rating >= Rating.Good && correct) card.doubt = false;
  card.updated = Number(now);
  return card;
}

export const needsRetry = card => card?.last === false || card?.missRecovery === 1;

function edit(p, change) {
  return transaction("cards", "readwrite", (tx, set) => {
    const store = tx.objectStore("cards");
    const read = store.get(p.id);
    read.onsuccess = () => {
      try {
        const card = change(read.result ?? empty(p.id, p.b));
        card.block = p.b;
        store.put(card);
        set(card);
      } catch {
        tx.abort();
      }
    };
  });
}

export function answer(p, correct, rating = correct ? Rating.Good : Rating.Again, clearDoubt = false, assisted = false) {
  return edit(p, card => recordAnswer(card, correct, rating, new Date(), clearDoubt, assisted));
}

export function flag(p, field) {
  if (!["doubt", "errata"].includes(field)) throw Error("Marca desconocida.");
  return edit(p, card => ({ ...card, [field]: !card[field], updated: Date.now() }));
}

export async function finishExam(exam, summary) {
  const saved = await transaction(["settings", "cards", "exams"], "readwrite", (tx, set) => {
    const archive = tx.objectStore("exams");
    const cards = tx.objectStore("cards");
    const settings = tx.objectStore("settings");
    const lookup = settings.get("activeExam");
    lookup.onsuccess = () => {
      if (lookup.result?.id !== exam.id || lookup.result.revision !== exam.revision) return;
      archive.put(summary);
      settings.delete("activeExam");
      const now = new Date(summary.date);
      exam.questions.forEach((p, index) => {
        const choice = exam.answers[index];
        if (!Number.isInteger(choice)) return;
        const read = cards.get(p.id);
        read.onsuccess = () => {
          try {
            const card = read.result ?? empty(p.id, p.b);
            const correct = choice === p.c;
            if (card.updated <= summary.date) {
              recordAnswer(card, correct, correct ? Rating.Good : Rating.Again, now);
              cards.put(card);
            }
          } catch {
            tx.abort();
          }
        };
      });
      set(summary);
    };
  });
  if (!saved) throw Error("Hay un cambio en otra pestaña. Recarga para consultar el resultado.");
  return saved;
}

export function isDue(card, now = Date.now()) {
  return card.doubt || (card.card ? Number(card.card.due) <= now : card.last === false);
}

export async function exportProgress() {
  const [cards, exams, cases, guided] = await Promise.all([allCards(), allExams(), allCaseCompletions(), allGuidedStudies()]);
  return { format: "opofuente", version: 1, cards, exams, cases, guided };
}

function validDate(value) {
  return (typeof value === "string" || value instanceof Date) && Number.isFinite(+new Date(value));
}

function validatedCard(row) {
  if (!row || typeof row.id !== "string" || !row.id || typeof row.block !== "string" ||
      !Number.isFinite(row.updated) || row.updated < 0 ||
      !Number.isInteger(row.attempts) || !Number.isInteger(row.hits) || row.hits < 0 || row.hits > row.attempts ||
      ![true, false, null].includes(row.last) || ![undefined, 0, 1].includes(row.missRecovery) ||
      typeof row.doubt !== "boolean" || typeof row.errata !== "boolean" ||
      (row.assisted !== undefined && (!Number.isInteger(row.assisted) || row.assisted < 0 || row.assisted > row.attempts))) {
    throw Error("El archivo contiene un registro de progreso inválido.");
  }
  if (row.card !== undefined) {
    const card = row.card;
    const fields = ["stability", "difficulty", "elapsed_days", "scheduled_days", "reps", "lapses", "learning_steps"];
    if (!card || !validDate(card.due) || (card.last_review != null && !validDate(card.last_review)) ||
        ![0, 1, 2, 3].includes(card.state) || fields.some(key => !Number.isFinite(card[key]) || card[key] < 0)) {
      throw Error("El archivo contiene una ficha de repaso inválida.");
    }
    row.card = { ...card, due: new Date(card.due), last_review: card.last_review ? new Date(card.last_review) : undefined };
  }
  return row;
}

export function importProgress(data) {
  if (data?.format !== "opofuente" || data.version !== 1 || !Array.isArray(data.cards) || !Array.isArray(data.exams)) {
    throw Error("Elige un archivo de progreso exportado por Opofuente.");
  }
  const cards = data.cards.map(validatedCard);
  const exams = data.exams.map(row => {
    if (!row || typeof row.id !== "string" || typeof row.title !== "string" ||
        ["date", "correct", "wrong", "blank", "score", "denom"].some(key => !Number.isFinite(row[key])) ||
        ![3, 4].includes(row.denom)) throw Error("El archivo contiene un simulacro inválido.");
    return row;
  });
  const cases = Object.entries(data.cases ?? {});
  if (cases.some(([id, date]) => !/^[a-z0-9._-]+$/i.test(id) || !Number.isFinite(date))) {
    throw Error("El archivo contiene un supuesto inválido.");
  }
  const guided = data.guided ?? [];
  if (!Array.isArray(guided) || !guided.every(validGuidedStudy)) {
    throw Error("El archivo contiene un recorrido de tema inv?lido.");
  }
  return transaction(["cards", "exams", "settings"], "readwrite", tx => {
    const settings = tx.objectStore("settings");
    for (const item of guided) {
      const key = guidedKey(item.id);
      const lookup = settings.get(key);
      lookup.onsuccess = () => {
        if (!lookup.result) return settings.put(item, key);
        const previous = lookup.result;
        const latest = item.updated > previous.updated ? item : previous;
        const history = new Map([...previous.history, ...item.history].map(run => [run.id, run]));
        const active = Object.fromEntries(Object.entries(latest.active).filter(([, run]) => !history.has(run.id)));
        settings.put({ ...latest, active, read: [...new Set([...previous.read, ...item.read])],
          history: [...history.values()].sort((a, b) => a.date - b.date) }, key);
      };
    }
    for (const [name, rows, date] of [["cards", cards, "updated"], ["exams", exams, "date"]]) {
      const store = tx.objectStore(name);
      for (const item of rows) {
        const read = store.get(item.id);
        read.onsuccess = () => {
          if (!read.result || item[date] > read.result[date]) store.put(item);
        };
      }
    }
    if (cases.length) {
      const previous = settings.get("completedCases");
      previous.onsuccess = () => {
        const merged = { ...previous.result };
        const newer = cases.filter(([id, date]) => !Object.hasOwn(merged, id) || Math.abs(date) > Math.abs(merged[id]));
        settings.put({ ...merged, ...Object.fromEntries(newer) }, "completedCases");
      };
    }
  });
}

export async function migrateLegacy() {
  let doubts, old;
  try {
    doubts = JSON.parse(localStorage.getItem("dudas-b4") || "{}");
    old = JSON.parse(localStorage.getItem("academia.v2") || "{}");
  } catch {
    return 0;
  }
  return transaction(["cards", "settings"], "readwrite", (tx, set) => {
    const settings = tx.objectStore("settings");
    const done = settings.get("legacyMigrated");
    done.onsuccess = () => {
      if (done.result) return;
      const previous = old.resp ?? {};
      const ids = new Set([...Object.keys(doubts ?? {}).filter(id => doubts[id]), ...Object.keys(previous)]);
      const store = tx.objectStore("cards");
      for (const id of ids) {
        const read = store.get(id);
        read.onsuccess = () => {
          if (read.result) return;
          const attempts = Number([0, 1].includes(previous[id]));
          const hits = Number(previous[id] === 1);
          store.put({ ...empty(id, ""), attempts, hits, last: attempts ? Boolean(hits) : null, doubt: Boolean(doubts?.[id]) });
        };
      }
      settings.put(true, "legacyMigrated");
      set(ids.size);
    };
  });
}
