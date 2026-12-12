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
  assert.match(mjs, /<section class="panel pr-review">/);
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
