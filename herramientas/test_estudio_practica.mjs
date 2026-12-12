import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const read = async path => readFile(new URL(`../${path}`, import.meta.url), "utf8");

test("práctica U3a: CSS enlazado en HTML, SW y empaquetado", async () => {
  const [html, sw, pack] = await Promise.all([
    read("app/estudio.html"), read("app/estudio-sw.mjs"), read("herramientas/empaquetar_estudio.py"),
  ]);
  assert.match(html, /estudio-practica\.css/);
  assert.match(sw, /"estudio-practica\.css"/);
  assert.match(pack, /"estudio-practica\.css"/);
});

test("práctica U3a: envoltorios solo en Tests, Repaso, sesión y resultados de test", async () => {
  const mjs = await read("app/estudio.mjs");
  assert.match(mjs, /id="study-form" class="panel pr-setup"/);
  // U5-F3 añadió .pad al panel de Repaso; el padding propio de .pr-review sigue aplicando.
  assert.match(mjs, /<section class="panel pad pr-review">/);
  assert.match(mjs, /panel result-panel \$\{mode === "study" \|\| mode === "review" \? "pr-result"/);
  assert.match(mjs, /\$\{!exam && s\.mode !== "cases" \? "pr-session" : ""\}/);
  assert.match(mjs, /\$\{result\.mode === "study" \|\| result\.mode === "review" \? "pr-session" : ""\}/);
});

test("práctica U3a: el CSS usa los tokens claro/oscuro y acota la sesión", async () => {
  const css = await read("app/estudio-practica.css");
  for (const selector of [".pr-setup", ".pr-review", ".pr-result", ".pr-session .option.correct",
    ".pr-session .option.wrong", ".corrected-option.incorrect", ".answer-why-not", ".mark-menu"]) {
    assert.ok(css.includes(selector), `falta ${selector}`);
  }
  assert.match(css, /var\(--of-brand\)/);
  assert.match(css, /var\(--of-sheet\)/);
  assert.match(css, /prefers-reduced-motion/);
  assert.match(css, /max-width: 620px/);
  // Sin colores claros fijos de estudio.css para el tema oscuro.
  assert.equal(/#fff\b|background: white/.test(css), false);
});

test("práctica U4-D P0: la corrección no tiñe el fondo completo, solo elección y clave", async () => {
  const css = await read("app/estudio-practica.css");
  // Panel neutro al corregir (sin rosa/verde de fondo completo).
  assert.match(css, /\.question-panel:has\(> \.corrected-option\) \{ background: var\(--of-sheet\)/);
  assert.equal(/question-panel:has\([^)]*\) \{[^}]*--of-(pink|soft)/.test(css), false);
  assert.equal(/\.corrected-option\.(incorrect|accepted) \{[^}]*background/.test(css), false);
  // La señal queda en la opción elegida/clave y en el borde de la corrección.
  assert.match(css, /\.option\.selected\.wrong \{ border-color: var\(--of-red\)/);
  assert.match(css, /\.option\.correct \{ border-color: var\(--of-brand\)/);
  assert.match(css, /\.corrected-option\.incorrect \{ border-inline-start-color: var\(--of-red\)/);
  // U5-F1: el foco programático al mostrar la explicación no pinta rectángulo
  // (el título es tabindex="-1"); el foco visible de teclado vive en tokens.
  assert.match(css, /\.insight h2:focus \{ outline: none; \}/);
  assert.equal(/\.insight h2:focus \{ outline: 3px solid/.test(css), false);
});

test("práctica U4-D P0: pie sin barra global con señal de sesión y aviso sobre el pie", async () => {
  const css = await read("app/estudio-practica.css");
  // Contrato U4: body[data-sesion] (lo pone C; la barra la oculta A).
  assert.match(css, /\.of\[data-sesion\] \.question-workspace:has\(\.pr-session\) \.session-actions \{ bottom: env\(safe-area-inset-bottom\)/);
  assert.match(css, /\.of\[data-sesion\] main:has\(\.pr-session\) \{ padding-bottom: calc\(104px/);
  // «Duda guardada.» (#notification) nunca sobre las acciones de la sesión.
  assert.match(css, /\.of:has\(\.pr-session\) #notification \{/);
  assert.match(css, /\.of\[data-sesion\]:has\(\.pr-session\) #notification \{ bottom: calc\(92px/);
});

test("práctica U4-D P1: Tests en dos filas de campos y resultado con texto AA en oscuro", async () => {
  const css = await read("app/estudio-practica.css");
  // 8 campos sin plegar = 2 filas en tablet; si C pliega en <details>, su
  // resumen se lee con objetivo táctil completo.
  assert.match(css, /\.pr-setup#study-form \.form-grid \{ grid-template-columns: repeat\(4,/);
  assert.match(css, /\.pr-setup details > summary \{[^}]*min-height: 48px/);
  // estudio.css tiñe «.panel > p» con el gris antiguo sin variante oscura.
  assert.match(css, /\.pr-result \.result-rate \{[^}]*color: var\(--of-ink\)/);
  assert.match(css, /\.pr-result > p \{ color: var\(--of-ink\)/);
});

test("práctica U5-F1: Repaso con aire, jerarquía claro/oscuro, casilla ≥44 y Programa sin truncar", async () => {
  const css = await read("app/estudio-practica.css");
  // (1) .pr-review/.pr-result sin padding: el panel de tokens va a 0 sin .pad.
  assert.match(css, /\.pr-review, \.of \.pr-result \{ max-width: 800px; padding: clamp\(18px, 3vw, 28px\)/);
  // (1) Secundaria con nombre propio en Repaso y respaldo sin clases de F3:
  // el botón plano hace de secundario y el primero, de principal si falta uno.
  assert.match(css, /\.pr-review \.button\.secondary,[^}]*\{[^}]*background: var\(--of-sheet\)/);
  assert.match(css, /\.pr-review \.button:not\(\.primary\):not\(\.quiet\) \{[^}]*background: var\(--of-sheet\)/);
  assert.match(css, /\.pr-review \.actions:not\(:has\(> \.button\.primary\)\) > \.button:first-of-type \{[^}]*background: var\(--of-brand\)/);
  // (3) Casilla de Tests con zona táctil de 44 px (no solo la etiqueta).
  assert.match(css, /\.pr-setup \.actions input\[type="checkbox"\] \{[^}]*width: 44px; height: 44px;[^}]*min-height: 44px/);
  assert.equal(/input\[type="checkbox"\] \{[^}]*width: 20px/.test(css), false);
  // (4) Programa a dos columnas en la primera rejilla: «Todos los programas» entero.
  assert.match(css, /\.pr-setup#study-form > \.form-grid > \.field:first-child \{ grid-column: span 2; \}/);
});

test("práctica U6-G2: sin hover se ocultan las pistas de teclado de la sesión", async () => {
  const css = await read("app/estudio-practica.css");
  assert.match(css, /@media \(hover: none\) \{\s*\.of \.question-workspace:has\(\.pr-session\) \.session-actions \.session-hints \{ display: none; \}/);
});

test("tokens U5-F1: foco programático sin rectángulo y foco de teclado conservado", async () => {
  const css = await read("app/estudio-tokens.css");
  const practica = await read("app/estudio-practica.css");
  // El foco visible de teclado en controles sigue existiendo.
  assert.match(css, /\.of :focus-visible \{ outline: 3px solid var\(--of-focus\)/);
  // Lo programático no visible y main (tabindex="-1") quedan sin rectángulo.
  assert.match(css, /\.of :focus:not\(:focus-visible\) \{ outline: none; \}/);
  assert.match(css, /\.of main:focus \{ outline: none; \}/);
  // El título «Explicación» tras responder tampoco lo pinta.
  assert.match(practica, /\.insight h2:focus \{ outline: none; \}/);
});
