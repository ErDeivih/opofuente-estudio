import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const read = async path => readFile(new URL(`../${path}`, import.meta.url), "utf8");
const app = async path => read(`app/${path}`);

test("extras U3b: CSS enlazado y precacheado como el resto del armazón", async () => {
  const [html, sw, py] = await Promise.all([
    app("estudio.html"), app("estudio-sw.mjs"), read("herramientas/empaquetar_estudio.py"),
  ]);
  assert.match(html, /<link rel="stylesheet" href="\.\/estudio-extras\.css">/);
  assert.match(sw, /"estudio-extras\.css"/);
  assert.match(py, /"estudio-extras\.css"/);
});

test("extras U3b: las vistas propias van envueltas en .of-extras", async () => {
  const mjs = await app("estudio.mjs");
  for (const view of ["agenda", "exam", "cases", "priorities", "library", "progress", "downloads"]) {
    assert.match(mjs, new RegExp(`setMain\\("${view}"[\\s\\S]{0,200}of-extras`), `${view} sin envoltura U3b`);
  }
  assert.match(mjs, /setQuestionMain\("open-practice"[\s\S]{0,200}of-extras/);
  assert.match(mjs, /agenda-status \$\{statusClass\}/);
  assert.match(mjs, /is-solved/);
  assert.match(mjs, /download-row\$\{saved \? " is-saved"/);
  assert.match(mjs, /panel progress-exams/);
});

test("extras U3b: CSS con tokens claro/oscuro para las siete vistas y el visor", async () => {
  const css = await app("estudio-extras.css");
  for (const sel of [".agenda-list", "#exam-form", ".exam-archive", "#clock", ".number-grid",
    ".case-filter", ".case-workspace", ".case-guide", ".practice", ".case-solution",
    ".exam-roadmap", ".priority-card", ".exam-signal", ".metrics", ".download-panel",
    ".download-row", ".pdf-shelf", ".pdf-topic", "study-pdf .pdf-toolbar", ".case-reader"]) {
    assert.ok(css.includes(sel), `falta ${sel} en estudio-extras.css`);
  }
  assert.match(css, /var\(--of-sheet\)/);
  assert.match(css, /var\(--of-brand\)/);
  assert.match(css, /@media \(max-width: 720px\)/);
  assert.match(css, /@media \(min-width: 1060px\)/);
  assert.doesNotMatch(css, /background:\s*(white|#fff\b)/i, "fondos fijos sin token en el CSS U3b");
});

test("extras U4 E: simulacro en curso con tokens, hoja y selección sin solo color", async () => {
  const css = await app("estudio-extras.css");
  // P0: la sesión de examen se acota por la señal del contrato y por el reloj;
  // «Siguiente» deja de caer al CSS antiguo (1,71:1) y usa el par de tokens.
  assert.match(css, /body\[data-sesion="examen"\] \.session-actions/);
  assert.match(css, /\.question-workspace:has\(#clock\) \.session-actions \.button\.primary/);
  assert.match(css, /\.button\.primary \{[^}]*background: var\(--of-brand\); color: var\(--of-onbrand\)/);
  assert.match(css, /#clock\.elapsed\.urgent/);
  // La elegida se reconoce sin color: anillo doble, letra llena y marca.
  assert.match(css, /\.option\.selected \{[^}]*box-shadow: inset 0 0 0 2px var\(--of-brand\)/);
  assert.match(css, /\.option\.selected::after \{[^}]*content: "✓"/);
  // Hoja: respondida (anillo + barra), actual (contorno) y blanco se
  // distinguen por forma; con scroll propio, sin tapar la entrega.
  assert.match(css, /\.number-grid \{[^}]*max-height:/);
  assert.match(css, /button\[data-answered="true"\]::after \{[^}]*content: ""/);
  assert.match(css, /button\[aria-current="true"\] \{[^}]*outline: 3px solid var\(--of-brand\)/);
  assert.match(css, /\.number-grid button[^}]*width: 46px/);
  // P1: hoja plegada en una fila (genérica por <details> y por clase prevista).
  assert.match(css, /\.exam-sheet > summary/);
  assert.match(css, /details:has\(\.number-grid\) > summary/);
});

test("extras U5-F1: hoja visible en el primer pantallazo, kbd legible y casilla ≥44", async () => {
  const css = await app("estudio-extras.css");
  // (2) En una columna la fila compacta de la hoja va antes de la pregunta
  // (un toque para abrirla); en dos columnas no se reordena.
  assert.match(css, /@media \(max-width: 899px\) \{[^}]*\.session-grid \{ grid-template-columns: minmax\(0, 1fr\)/);
  assert.match(css, /\.session-grid > aside\.insight[^}]*order: -1/);
  // (2) Kbd del examen con tokens (no el --soft/--deep heredado, ilegible en oscuro).
  assert.match(css, /\.session-hints kbd \{[^}]*background: var\(--of-bg\)[^}]*color: var\(--of-ink\)/);
  // (3) Casilla del archivo de Simulacros con zona táctil de 44 px.
  assert.match(css, /\.archive-filters input\[type="checkbox"\] \{ width: 44px; height: 44px;[^}]*min-height: 44px/);
  assert.equal(/\.archive-filters input\[type="checkbox"\] \{ width: 22px/.test(css), false);
});

test("extras U6-G2: sin hover se ocultan las pistas de teclado del examen", async () => {
  const css = await app("estudio-extras.css");
  assert.match(css, /@media \(hover: none\) \{[^}]*body\[data-sesion="examen"\] \.session-hints,[^}]*display: none; \}/);
});

test("extras U4 E: supuestos a una columna en tablet y secundarias P2", async () => {
  const css = await app("estudio-extras.css");
  // P1: dos columnas solo en PC; en tablet el inicio va tras el enunciado.
  assert.match(css, /@media \(min-width: 1060px\) \{[^}]*\.case-workspace \{[^}]*grid-template-columns:/);
  assert.match(css, /\.case-workspace \{ display: contents; \}/);
  assert.match(css, /\.case-workspace \+ \.actions \{ order: 2; \}/);
  assert.match(css, /\.case-workspace > aside\.panel \{ order: 3;/);
  // P2: indicadores sin cortar etiquetas y utilidades separadas.
  assert.match(css, /\.metrics dt \{[^}]*overflow-wrap: anywhere/);
  assert.match(css, /\.actions:has\(> #export\)/);
  // P2: el catálogo nombra guardado y disponible; una acción principal.
  assert.match(css, /Disponible para descargar/);
  assert.match(css, /\.download-row \.actions \.button\.primary \{ flex: 1 1 11rem; \}/);
});
