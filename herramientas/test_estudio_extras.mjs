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
  assert.match(css, /@media \(min-width: 900px\)/);
  assert.doesNotMatch(css, /background:\s*(white|#fff\b)/i, "fondos fijos sin token en el CSS U3b");
});
