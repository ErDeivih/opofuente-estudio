const normalize = text => String(text ?? "").normalize("NFD").replace(/\p{Mark}/gu, "").toLowerCase();

export function searchKey(text) {
  return normalize(text).replace(/\s+/g, " ").trim();
}

export function mixTopics(rows, count) {
  const groups = new Map();
  for (const q of rows) {
    const topic = q.t || q.b;
    if (!groups.has(topic)) groups.set(topic, []);
    groups.get(topic).push(q);
  }
  const selected = [];
  let queue = [...groups.values()];
  for (let round = 0; queue.length && selected.length < count; round++) {
    for (const group of queue) {
      selected.push(group[round]);
      if (selected.length === count) return selected;
    }
    queue = queue.filter(group => group.length > round + 1);
  }
  return selected;
}

function questionKey(question) {
  return searchKey(question.e).replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

export function variants(pool, misses, used, limit = 12) {
  const usedIds = new Set(used.map(q => q.studyKey || q.id));
  const usedStems = new Set(used.map(questionKey));
  const groups = new Map();
  for (const q of pool) {
    if (!q.t || !q.x || !Number.isInteger(q.c) || q.keyState === "sin_verificar" ||
        usedIds.has(q.studyKey || q.id) || usedStems.has(questionKey(q))) continue;
    if (!groups.has(q.t)) groups.set(q.t, []);
    groups.get(q.t).push(q);
  }
  const selected = [];
  for (const original of misses) {
    const tags = new Set(original.tags ?? []);
    let best, points = -1;
    for (const q of groups.get(original.t) ?? []) {
      if (usedIds.has(q.studyKey || q.id) || usedStems.has(questionKey(q))) continue;
      const rank = 4 * (q.tags ?? []).filter(tag => tags.has(tag)).length +
        Number(q.proof === "oficial") + Math.random() * .5;
      if (rank > points) [best, points] = [q, rank];
    }
    if (!best) continue;
    selected.push(best);
    usedIds.add(best.studyKey || best.id);
    usedStems.add(questionKey(best));
    if (selected.length === limit) break;
  }
  return selected;
}

export function topicProgress(topics, questions, cards, isDue) {
  const identifiers = new Map(topics.flatMap(t => [[t.id, t.id], [t.studyTopic, t.id]]));
  const newest = new Map();
  for (const q of questions) {
    const t = identifiers.get(q.t), card = cards.get(q.id);
    if (!t || !card || (!card.attempts && !card.doubt)) continue;
    const key = q.studyKey || q.id;
    const previous = newest.get(key);
    if (!previous || card.updated > previous.card.updated) newest.set(key, { t, card });
  }
  const result = new Map();
  for (const { t, card } of newest.values()) {
    const counts = result.get(t) ?? { seen: 0, wrong: 0, due: 0 };
    if (card.attempts) counts.seen++;
    if (card.last === false) counts.wrong++;
    if (isDue(card)) counts.due++;
    result.set(t, counts);
  }
  return result;
}

export function glossaryLookup(entries) {
  const definitions = new Map();
  function add(name, row) {
    if (!definitions.has(name)) definitions.set(name, []);
    definitions.get(name).push(row);
  }
  for (const row of entries) {
    const name = row[0];
    add(name, row);
    if (/^\p{Ll}/u.test(name)) add(name[0].toUpperCase() + name.slice(1), row);
  }
  const names = [...definitions.keys()].sort((a, b) => b.length - a.length);
  if (!names.length) return () => [];
  const exact = new RegExp(String.raw`(?:^|[^\p{L}\p{N}_])(${names.map(name => name.replace(/[.*+?^$(){}|[\]\\]/g, "\\$&")).join("|")})(?:s)?(?![\p{L}\p{N}_])`, "gu");
  return (prose, topic) => {
    const matches = Array.from(String(prose ?? "").matchAll(exact), ([, term]) => {
      const candidates = definitions.get(term);
      return candidates.find(([, , , topics]) => topics?.includes(topic))
        ?? candidates.find(([, , , topics]) => !topics);
    });
    return [...new Set(matches.filter(Boolean))];
  };
}

const sentenceParser = typeof Intl.Segmenter === "function" ? new Intl.Segmenter("es", { granularity: "sentence" }) : null;

export function explanationBlocks(text, compact) {
  const prose = String(text ?? "").trim();
  const limit = compact ? 235 : 350;
  if (prose.length <= limit) return { main: prose, rest: "" };
  const paragraph = prose.lastIndexOf("\n\n", limit);
  let cut = paragraph > 40 ? paragraph : 0;
  if (!cut && sentenceParser) {
    const segments = Array.from(sentenceParser.segment(prose), ({ index, segment }) => ({ index, end: index + segment.length }));
    // Un punto tras una abreviatura ("art.", "apdo.") o antes de una cifra o minúscula no cierra la frase.
    const abbreviation = /(?:^|[\s(«"*_])(?:arts?|apdos?|apdo|núm|núms|nº|n\.º|cap|caps|disp|pág|págs|pp?|vs|etc|ej|sec|secc|párr|inc|fig|vol|tít|ss|sr|sra|dr|dra|excmo|aprox|máx|mín|c\.p|a\.c|d\.c)\.[*_)»"]*\s*$/iu;
    for (let i = 0; i < segments.length; i += 1) {
      const { end } = segments[i];
      const next = prose.slice(end, end + 3).replace(/^[\s*_(«"]+/u, "");
      const closed = /[.!?…:][*_)\]»"”’]*\s*$/u.test(prose.slice(segments[i].index, end));
      const open = !closed || abbreviation.test(prose.slice(0, end)) || (next && /^[\p{Ll}\p{N}]/u.test(next));
      if (open && end < prose.length) continue;
      if (cut && end > limit) break;
      cut = end;
    }
  }
  return cut ? { main: prose.slice(0, cut).trim(), rest: prose.slice(cut).trim() } : { main: prose, rest: "" };
}
