import assert from "node:assert/strict";
import test from "node:test";
import {
  answerGuided, guidedQuestions, guidedSummary, makeGuidedAttempt, sampleGuided, validGuidedStudy,
} from "../app/estudio-tema.mjs";

const rows = Array.from({ length: 19 }, (_, i) => ({
  id: "q" + i, studyKey: i < 2 ? "dup" : undefined, w: i === 6 ? [null, "motivo"] : undefined,
}));
const practical = [{ id: "case1", guidedCase: "caso-a" }, { id: "case2", guidedCase: "caso-b" }];
const transferred = { id: "transferred", exam: "oficial" };
const route = {
  testIds: rows.map(row => row.id), practical, relatedQuestions: [transferred],
  sections: [
    { id: "a", title: "Primer apartado", weight: 5, questionIds: rows.slice(0, 7).map(q => q.id) },
    { id: "b", title: "Segundo apartado", weight: 1, questionIds: rows.slice(7, 12).map(q => q.id) },
    { id: "c", title: "Tercer apartado", weight: 3, questionIds: rows.slice(12).map(q => q.id) },
  ],
  questionSections: Object.fromEntries([...rows.map((q, i) => [q.id, i < 7 ? "a" : i < 12 ? "b" : "c"]),
    ["case1", "c"], ["transferred", "b"]]),
};
const bank = guidedQuestions(route, rows);
const random = () => .5;

test("el control usa solo IDs del apartado, prioriza descartes y evita equivalentes", () => {
  const selected = sampleGuided(route, bank, "checkpoint", "a", [], random);
  assert.equal(selected.length, 5);
  assert.ok(selected.every(q => q.section === "a"));
  assert.equal(selected[0].id, "q6");
  assert.ok(!["q0", "q1"].every(id => selected.some(item => item.id === id)));
});

test("el test mezcla apartados, favorece examen e incluye supuestos disponibles", () => {
  const selected = sampleGuided(route, bank, "final", null, [], random);
  assert.equal(selected.length, 15);
  assert.equal(new Set(selected.map(item => item.id)).size, 15);
  for (const id of ["case1", "case2", "transferred"]) assert.ok(selected.some(item => item.id === id));
  for (const section of ["a", "b", "c"]) assert.ok(selected.some(item => item.section === section));
});

test("el control no repite la misma plantilla de enunciado", () => {
  const plantilla = n => `Un SELECT usa UNION ALL con ${n} filas y FETCH FIRST ${n} ROWS ONLY. ¿Cuántas devuelve?`;
  const rows2 = [
    ...Array.from({ length: 4 }, (_, i) => ({ id: "t" + i, e: plantilla(i + 3) })),
    { id: "u1", e: "¿Qué devuelve una intersección?" }, { id: "u2", e: "¿Qué hace EXCEPT?" },
    { id: "u3", e: "¿Cómo ordena ORDER BY?" }, { id: "u4", e: "¿Qué filtra HAVING?" },
  ];
  const route2 = { ...route, testIds: rows2.map(row => row.id), practical: [], relatedQuestions: [],
    sections: [{ id: "a", title: "Apartado", weight: 1, questionIds: rows2.map(row => row.id) }] };
  const selected = sampleGuided(route2, guidedQuestions(route2, rows2), "checkpoint", "a", [], random);
  assert.equal(selected.length, 5);
  assert.ok(selected.filter(item => item.id.startsWith("t")).length <= 2);
  assert.ok(selected.filter(item => item.id.startsWith("u")).length >= 3);
});

test("un banco corto conserva el tamaño disponible sin duplicar registros", () => {
  const small = guidedQuestions(route, rows.slice(0, 2));
  assert.equal(sampleGuided(route, small, "checkpoint", "a", [], random).length, 1);
  assert.equal(sampleGuided(route, small, "final", null, [], random).length, 4);
});

test("guarda los resultados por apartado e ignora respuestas repetidas o de otra tanda", () => {
  const items = [{ id: "q1", section: "a", title: "Uno" }, { id: "case1", section: "a", title: "Uno" },
    { id: "case2", section: null, title: "Sin apartado identificado" }];
  let attempt = makeGuidedAttempt("final", null, items, 123, "test-123");
  assert.equal(answerGuided({ id: "old", index: 0 }, attempt), null);
  attempt = answerGuided({ id: attempt.id, index: 0, choice: 1, correct: true, now: 124 }, attempt);
  assert.equal(answerGuided({ id: attempt.id, index: 0 }, attempt), null);
  attempt = answerGuided({ id: attempt.id, index: 1, choice: 2, correct: false, now: 125 }, attempt);
  attempt = answerGuided({ id: attempt.id, index: 2, choice: 0, correct: true, now: 126 }, attempt);
  const summary = guidedSummary(attempt, 126);
  assert.equal(summary.correct, 2);
  assert.deepEqual(summary.groups.map(group => [group.section, group.total, group.correct]), [["a", 2, 1], [null, 1, 1]]);
  const exported = { id: "b1-t02", updated: 126, section: "a", positions: { a: 10 }, read: ["a"], active: {}, history: [summary] };
  assert.ok(validGuidedStudy(exported));
  assert.ok(!validGuidedStudy({ ...exported, positions: { a: -1 } }));
});

