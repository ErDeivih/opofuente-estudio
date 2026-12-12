import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import {
  answerGuided, claveTermino, desarrolloEntreParentesisCercano, esGlosarioDenso, fuenteLegible, guidedQuestions,
  guidedSummary, makeGuidedAttempt, percentOf, routeNodeState,
  sampleGuided, sectionReadingHtml, siguientePaso, termPattern, validGuidedStudy, weakestGroup,
} from "../app/estudio-tema.mjs";

const readApp = async path => readFile(new URL(`../app/${path}`, import.meta.url), "utf8");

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

test("la lectura prefiere el html estructurado y cae a text si falta o está vacío", () => {
  assert.equal(sectionReadingHtml({ html: '<section class="box" data-box="clave"><h3>Clave</h3></section>' }),
    '<section class="box" data-box="clave"><h3>Clave</h3></section>');
  assert.equal(sectionReadingHtml({ text: ["párrafo"], html: "  " }), null);
  assert.equal(sectionReadingHtml({ text: ["párrafo"] }), null);
  assert.equal(sectionReadingHtml(null), null);
});

test("el nodo de la ruta resume leído, control en curso y pendiente", () => {
  const base = { read: false, done: null, active: null, hasQuestions: true, sinControl: false, current: false };
  assert.deepEqual(routeNodeState(base), { label: "Por leer", tone: "muted", done: false, current: false });
  assert.equal(routeNodeState({ ...base, read: true }).label, "Falta el control");
  assert.equal(routeNodeState({ ...base, read: true }).tone, "amber");
  assert.equal(routeNodeState({ ...base, read: true, sinControl: true }).label, "Leído");
  const done = routeNodeState({ ...base, read: true, done: { correct: 3, total: 5 } });
  assert.equal(done.label, "Leído · 3/5");
  assert.equal(done.done, true);
  const active = routeNodeState({ ...base, current: true, active: { answers: [{}, {}], items: [{}, {}, {}, {}, {}] } });
  assert.equal(active.label, "Control en curso · 2/5");
  assert.equal(active.current, true);
});

test("percentOf y weakestGroup alimentan el resultado", () => {
  assert.equal(percentOf(12, 15), 80);
  assert.equal(percentOf(1, 3), 33);
  assert.equal(percentOf(0, 0), 0);
  const groups = [
    { section: "a", title: "Amparo", total: 3, correct: 1 },
    { section: "b", title: "Corona", total: 2, correct: 2 },
    { section: "c", title: "Título I", total: 3, correct: 2 },
  ];
  assert.equal(weakestGroup(groups).section, "a");
  assert.equal(weakestGroup(groups.map(g => ({ ...g, correct: g.total }))), null);
  assert.equal(weakestGroup([]), null);
});

const catalogoU4 = [
  { id: "b1-t01", program: "tai-2026", label: "B1 · T1", guided: { sections: 2, checkpoints: 2 } },
  { id: "b1-t02", program: "tai-2026", label: "B1 · T2", guided: { sections: 3, checkpoints: 3 } },
  { id: "cyl-c01", program: "cyl-soporte-2026", label: "Común 1", guided: { sections: 6, checkpoints: 5 } },
];
const filaU4 = extra => ({ id: "b1-t01", updated: 100, section: null, positions: {}, read: [], active: {}, history: [], ...extra });
const intentoU4 = (respondidas, total) => ({ answers: Array.from({ length: respondidas }), items: Array.from({ length: total }) });

test("siguientePaso sin historial ofrece elegir tema en su programa", () => {
  assert.deepEqual(siguientePaso("tai-2026", [], catalogoU4), {
    programa: "tai-2026", temaId: null, temaLabel: null, apartadoId: null,
    tipo: "elegir", etiqueta: "Elegir tema", detalle: "" });
  const deOtro = siguientePaso("tai-2026", [filaU4({ id: "cyl-c01", section: "x1" })], catalogoU4);
  assert.equal(deOtro.tipo, "elegir");
});

test("siguientePaso: la lectura parcial nombra su apartado y su posición", () => {
  const paso = siguientePaso("tai-2026", [filaU4({ section: "s1", positions: { s1: 640 } })], catalogoU4);
  assert.equal(paso.tipo, "leer");
  assert.equal(paso.apartadoId, "s1");
  assert.equal(paso.temaId, "b1-t01");
  assert.equal(paso.posicion, 640);
  assert.equal(paso.detalle, "Lectura a medias");
});

test("siguientePaso: un control interrumpido manda sobre una lectura más reciente", () => {
  const interrumpido = filaU4({ updated: 100, active: { s1: intentoU4(2, 5) } });
  const lecturaReciente = filaU4({ id: "b1-t02", updated: 200, section: "s9" });
  const paso = siguientePaso("tai-2026", [lecturaReciente, interrumpido], catalogoU4);
  assert.equal(paso.tipo, "control");
  assert.equal(paso.apartadoId, "s1");
  assert.equal(paso.respondidas, 2);
  assert.equal(paso.total, 5);
});

test("siguientePaso: apartado leído sin control y test final interrumpido", () => {
  const sinControl = siguientePaso("tai-2026",
    [filaU4({ section: "s2", read: ["s2"] })], catalogoU4);
  assert.deepEqual([sinControl.tipo, sinControl.apartadoId], ["control", "s2"]);
  const finAmedias = siguientePaso("tai-2026",
    [filaU4({ active: { final: intentoU4(7, 15) } })], catalogoU4);
  assert.deepEqual([finAmedias.tipo, finAmedias.apartadoId, finAmedias.respondidas], ["final", null, 7]);
});

test("siguientePaso U6-G2: el control aplazado manda sobre el test final", () => {
  // Todos leídos, sin final y con el control de s1 aplazado: no es «final».
  const aplazado = siguientePaso("tai-2026", [filaU4({ section: "s2", read: ["s1", "s2"] })], catalogoU4);
  assert.deepEqual([aplazado.tipo, aplazado.apartadoId, aplazado.etiqueta], ["control", "s1", "Ir al control"]);
  // Con el final ya hecho una vez, el control aplazado sigue mandando sobre
  // pasar al tema siguiente (misma prioridad que resolverPaso).
  const conFinal = siguientePaso("tai-2026", [filaU4({ section: "s2", read: ["s1", "s2"],
    history: [{ kind: "final", section: null, answers: [], items: [] }] })], catalogoU4);
  assert.deepEqual([conFinal.tipo, conFinal.apartadoId], ["control", "s1"]);
  // Y con todos los controles hechos sí sale el test final.
  const alDia = siguientePaso("tai-2026", [filaU4({ section: "s2", read: ["s1", "s2"],
    history: [
      { kind: "checkpoint", section: "s1", answers: [], items: [] },
      { kind: "checkpoint", section: "s2", answers: [], items: [] },
    ] })], catalogoU4);
  assert.equal(alDia.tipo, "final");
  // Un apartado sin control vinculado no bloquea el final: manda el conteo
  // de controles del tema (checkpoints), no la lista de leídos.
  const sinControlCatalogo = [{ id: "b1-t01", program: "tai-2026", label: "B1 · T1", guided: { sections: 2, checkpoints: 1 } }];
  const sinBloqueo = siguientePaso("tai-2026", [filaU4({ section: "s2", read: ["s1", "s2"],
    history: [{ kind: "checkpoint", section: "s1", answers: [], items: [] }] })], sinControlCatalogo);
  assert.equal(sinBloqueo.tipo, "final");
});

test("claveTermino y desarrolloEntreParentesisCercano alimentan el glosario U6-G2", () => {
  assert.equal(claveTermino("DMZ"), "dmz");
  assert.equal(claveTermino("Amparo"), claveTermino("amparo"));
  assert.equal(desarrolloEntreParentesisCercano("nivel ", " (interconexión de sistemas abiertos):"), true);
  assert.equal(desarrolloEntreParentesisCercano("una ", " (Zona Desmilitarizada) queda"), true);
  // La sigla dentro del paréntesis tras el nombre completo tampoco se enlaza.
  assert.equal(desarrolloEntreParentesisCercano("Next-Gen Firewall ( ", " ): combina"), true);
  // Sin paréntesis pegado (o con uno lejano) se enlaza.
  assert.equal(desarrolloEntreParentesisCercano("", " queda entre el firewall externo y el interno"), false);
  assert.equal(desarrolloEntreParentesisCercano("", " y luego, mucho después (ver figura 2), se repite"), false);
});

test("siguientePaso: tema completo pasa al siguiente tema o cierra el programa", () => {
  // Tema completo de verdad: controles de s1 y s2 en el historial además del
  // final (sin ellos mandaría el control aplazado, ver la prueba U6-G2).
  const completo = filaU4({ section: "s2", read: ["s1", "s2"],
    history: [
      { kind: "checkpoint", section: "s1", answers: [], items: [] },
      { kind: "checkpoint", section: "s2", answers: [], items: [] },
      { kind: "final", section: null, answers: [], items: [] },
    ] });
  const paso = siguientePaso("tai-2026", [completo], catalogoU4);
  assert.deepEqual([paso.tipo, paso.temaId], ["leer", "b1-t02"]);
  const ultimo = siguientePaso("tai-2026", [{ ...completo, id: "b1-t02", section: "c", read: ["a", "b", "c"],
    history: [
      { kind: "checkpoint", section: "a", answers: [], items: [] },
      { kind: "checkpoint", section: "b", answers: [], items: [] },
      { kind: "checkpoint", section: "c", answers: [], items: [] },
      { kind: "final", section: null, answers: [], items: [] },
    ] }], catalogoU4);
  assert.deepEqual([ultimo.tipo, ultimo.detalle], ["elegir", "Programa completado"]);
});

test("esGlosarioDenso solo pasa a subrayado discreto con muchas siglas", () => {
  assert.equal(esGlosarioDenso(46), true);
  assert.equal(esGlosarioDenso(13), true);
  assert.equal(esGlosarioDenso(12), false);
  assert.equal(esGlosarioDenso(0), false);
  assert.equal(esGlosarioDenso(undefined), false);
});

test("fuenteLegible muestra las fuentes claras y oculta las crípticas", () => {
  assert.equal(fuenteLegible("C ejer promo JCM 2017"), "");
  assert.equal(fuenteLegible("TAI ejer libre AGE 2008"), "");
  assert.equal(fuenteLegible("@PERDIDO · B4 · TEMA 09 · Seguridad perimetral"), "");
  assert.equal(fuenteLegible("etests"), "");
  assert.equal(fuenteLegible(""), "");
  assert.equal(fuenteLegible(null), "");
  assert.equal(fuenteLegible(42), "");
  assert.equal(fuenteLegible("Ismail Haddouche Rhali"), "Ismail Haddouche Rhali");
  const parlamento = "Parlamento de Andalucía · Ayudantes Técnicos Informáticos · 2026";
  assert.equal(fuenteLegible(parlamento), parlamento);
  assert.equal(fuenteLegible("  Ampliación   original del supuesto (no oficial) "),
    "Ampliación original del supuesto (no oficial)");
});

test("U6-G2: corrección guiada neutra, scroll medido y descarte visible", async () => {
  const [css, vista] = await Promise.all([readApp("estudio-tema.css"), readApp("estudio-tema-vista.mjs")]);
  // Caja y opciones sobre --of-sheet; sin tinte rosa/verde de fondo completo.
  assert.match(css, /\.guided-correction \{ background: var\(--of-sheet\)/);
  assert.match(css, /\.guided-correction\[data-correct="false"\] \{ border-top-color: var\(--of-red\)/);
  assert.equal(/\.guided-correction\[data-correct="false"\] \{[^}]*background/.test(css), false);
  assert.match(css, /\.option\.correct \{ border-color: var\(--of-brand\); background: var\(--of-sheet\)/);
  assert.match(css, /\.option\.wrong \{ border-color: var\(--of-red\); background: var\(--of-sheet\)/);
  assert.match(css, /\.option\.wrong \.option-status \{ color: var\(--of-red\)/);
  // Scroll-margin sin altura fija: lo fija la vista midiendo la barra local.
  assert.equal(/scroll-margin-top: 92px/.test(css), false);
  assert.match(css, /scroll-margin-top: var\(--gt-bar-offset/);
  assert.match(vista, /querySelector\("\.stickybar"\)/);
  assert.match(vista, /getBoundingClientRect\(\)\.height/);
  assert.match(vista, /fijarScrollMargin\(host, feedback\)/);
  assert.match(vista, /barra\.getBoundingClientRect\(\)\.bottom - prompt\.getBoundingClientRect\(\)\.top/);
  // El descarte de la elegida sale del desplegable y queda visible.
  assert.match(vista, /function mostrarDescarteElegido\(scope\)/);
  assert.match(vista, /titulo\.textContent = "Tu respuesta: por qué no"/);
  assert.match(vista, /mostrarDescarteElegido\(host\)/);
});

test("U6-G2: glosario primera aparición, hoja inferior y sin «%» permanente", async () => {
  const [css, vista] = await Promise.all([readApp("estudio-tema.css"), readApp("estudio-tema-vista.mjs")]);
  assert.match(vista, /const vistos = new Set\(\)/);
  assert.match(vista, /claveTermino\(term\)/);
  assert.match(vista, /desarrolloEntreParentesisCercano\(antes, despues\)/);
  // La puntuación de cierre entra en el botón («DMZ.» sin espacio antes del punto).
  assert.match(vista, /btn\.textContent = term \+ punct/);
  assert.match(css, /\.guided-essentials li strong \{ margin-inline-end: 0 \}/);
  // Panel fijo fuera del flujo (nada de block.after) y scrollY exacto al cerrar.
  assert.match(css, /\.gt \.gloss \{ position: fixed;/);
  assert.equal(/block\.after\(panel\)/.test(vista), false);
  assert.match(vista, /host\.appendChild\(panel\)/);
  assert.match(vista, /window\.scrollTo\(0, scrollY\)/);
  // Sin etiqueta «%» en la barra local; el guardado de posición no se toca.
  assert.equal(/data-gt-readpct/.test(vista), false);
  assert.match(vista, /storeGuidedPosition\(topic\.id, sid, offset\)/);
});

test("U6-G2: el pie de la última sección aplica la misma regla que resolverPaso", async () => {
  const vista = await readApp("estudio-tema-vista.mjs");
  assert.match(vista, /nextLabel = `Ir al control · \$\{pendiente\.title\}`/);
  assert.match(vista, /if \(paso\.tipo === "control" && paso\.sid\) return start\("checkpoint", paso\.sid\)/);
});

test("termPattern encuentra siglas con plural y variante en mayúscula, sin pegar palabras", () => {
  const pattern = termPattern([["CE", "Constitución Española", "Texto de 1978"], ["amparo", "Recurso", "Vía"]]);
  assert.ok(pattern instanceof RegExp);
  const found = [..."La CE y los amparos protegen; CELO no es sigla.".matchAll(pattern)].map(m => m[1]);
  assert.deepEqual(found, ["CE", "amparo"]);
  assert.equal(termPattern([]), null);
  assert.equal(termPattern(null), null);
});

