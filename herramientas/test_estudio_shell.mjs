import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const read = async path => readFile(new URL(`../app/${path}`, import.meta.url), "utf8");

test("armazón U2a: barra inferior de 5 destinos y hoja Más", async () => {
  const html = await read("estudio.html");
  const mjs = await read("estudio.mjs");
  for (const view of ["home", "guided", "study", "review"]) {
    assert.match(html, new RegExp(`id="primary-nav"[\\s\\S]*data-view="${view}"`));
  }
  assert.match(html, /id="mas-toggle"[^>]*aria-haspopup="dialog"/);
  assert.match(html, /id="mas-sheet"/);
  for (const view of ["exam", "agenda", "cases", "library", "priorities", "progress", "downloads"]) {
    assert.match(html, new RegExp(`id="mas-sheet"[\\s\\S]*data-view="${view}"`));
  }
  for (const theme of ["auto", "light", "dark"]) {
    assert.match(html, new RegExp(`name="of-theme" value="${theme}"`));
  }
  assert.match(html, /opofuente-tema-v1/);
  assert.match(mjs, /applyTheme/);
  assert.match(mjs, /closeMasSheet/);
  assert.equal(html.includes("sidebar"), false);
  assert.equal(html.includes("nav-toggle"), false);
});

test("armazón U2a: Inicio con datos reales y CSS enlazados", async () => {
  const [html, mjs, tokens, shell] = await Promise.all([
    read("estudio.html"), read("estudio.mjs"), read("estudio-tokens.css"), read("estudio-shell.css"),
  ]);
  assert.match(html, /estudio-tokens\.css/);
  assert.match(html, /estudio-shell\.css/);
  assert.match(html, /<body class="of">/);
  assert.match(mjs, /Tu estudio de hoy/);
  assert.match(mjs, /Continuar lectura/);
  assert.match(mjs, /allGuidedStudies\(\).*pdfTopics/s);
  assert.match(mjs, /Objetivo diario/);
  assert.match(mjs, /semana/);
  assert.match(tokens, /--of-brand: #12624e/);
  assert.match(tokens, /\[data-theme="dark"\]/);
  assert.match(tokens, /prefers-reduced-motion/);
  assert.match(shell, /\.mas-sheet/);
  assert.match(shell, /\.guided-topic/);
  assert.match(shell, /grid-template-columns: 44px/);
});
