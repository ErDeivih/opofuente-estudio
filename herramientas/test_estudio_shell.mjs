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

test("armazón U4: Más agrupado y sin accesos repetidos en la cabecera", async () => {
  const html = await read("estudio.html");
  const sheet = html.match(/id="mas-sheet"[\s\S]*?<\/section>/)?.[0] ?? "";
  assert.match(sheet, /<h3 class="mas-group-title">Práctica<\/h3>/);
  assert.match(sheet, /<h3 class="mas-group-title">Consulta<\/h3>/);
  assert.match(sheet, /<h3 class="mas-group-title">Mi estudio<\/h3>/);
  assert.match(sheet, /Biblioteca sin conexión/);
  assert.match(sheet, /data-view="progress"/);
  assert.match(sheet, /data-view="downloads"/);
  // Una sola aparición de cada destino secundario (nada en la cabecera de marca).
  assert.equal((html.match(/data-view="progress"/g) ?? []).length, 1);
  assert.equal((html.match(/data-view="downloads"/g) ?? []).length, 1);
  const header = html.match(/<header class="bar shell-bar">[\s\S]*?<\/header>/)?.[0] ?? "";
  assert.equal(/data-view=/.test(header), false);
});

test("armazón U2a: Inicio con datos reales y CSS enlazados", async () => {
  const [html, mjs, tokens, shell] = await Promise.all([
    read("estudio.html"), read("estudio.mjs"), read("estudio-tokens.css"), read("estudio-shell.css"),
  ]);
  assert.match(html, /estudio-tokens\.css/);
  assert.match(html, /estudio-shell\.css/);
  assert.match(html, /<body class="of">/);
  assert.match(mjs, /Tu estudio de hoy/);
  assert.match(mjs, /siguientePaso\(libraryChoice\.program, estudios, directory\?\.pdfTopics/);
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

test("inicio y sesiones U4-C: siguiente paso de B, presupuesto y salida local", async () => {
  const mjs = await read("estudio.mjs");
  // Inicio consume siguientePaso(programa, estudios, temas) y reanuda con open(id, true).
  assert.match(mjs, /guided\.open\(paso\.temaId, true\)/);
  assert.match(mjs, /id="home-review"/);
  assert.match(mjs, /Repasar pendientes \(\$\{number\.format\(due\)\}\)/);
  assert.doesNotMatch(mjs, /home-control|home-cards|home-next|id="quick"|Después de leer/);
  // Señal de sesión del contrato: C pone practica/examen y la retira al salir.
  assert.match(mjs, /setSesion\(s\.mode === "exam" \? "examen" : "practica"\)/);
  assert.match(mjs, /class="session-exit" id="exit-session"/);
  assert.match(mjs, /function exitSession\(\)/);
  // Resultado libre: Repasar fallos manda; sin afines como acción principal.
  assert.match(mjs, /Repasar fallos \(\$\{missed\.length\}\)/);
  assert.doesNotMatch(mjs, /variant-result/);
  // Hoja de respuestas plegada con el recuento en el resumen.
  assert.match(mjs, /class="exam-sheet" id="exam-sheet"/);
  assert.match(mjs, /s\.sheetOpen = sheet\.open/);
});

test("armazón U4: sesión sin marco global, una cabecera y heredados en oscuro", async () => {
  const [tokens, shell] = await Promise.all([read("estudio-tokens.css"), read("estudio-shell.css")]);
  // body[data-sesion]: sin barra inferior, sin cabecera de marca y sin huecos.
  assert.match(shell, /body\.of\[data-sesion\] \.dock/);
  assert.match(shell, /body\.of\[data-sesion\] \.shell-bar/);
  assert.match(shell, /body\.of\[data-sesion\] main \{ padding-bottom:/);
  assert.match(shell, /body\.of\[data-sesion\] \{( )?padding-left: 0/);
  assert.match(shell, /display: none/);
  // Una cabecera por pantalla: Inicio e Índice del tema ocultan la de marca.
  assert.match(shell, /\.of:has\(\.of-home\) \.shell-bar/);
  assert.match(shell, /\.of:has\(\.guided-header\) \.shell-bar/);
  // Heredados de estudio.css aliasados a los tokens solo en oscuro.
  assert.match(tokens, /--muted: var\(--of-sub\)/);
  assert.match(tokens, /--paper: var\(--of-sheet\)/);
  assert.match(tokens, /\[data-theme="dark"\] :is\(\.quiet/);
  // La ilustración de Inicio cede sitio al título en tablet vertical.
  assert.match(tokens, /@media \(max-width: 900px\)/);
  assert.match(tokens, /\.of \.session-exit/);
});

test("distracciones U5-F3: Repaso, pregunta ⋯, simulacro, Inicio, Temario y marca", async () => {
  const [mjs, shell] = await Promise.all([read("estudio.mjs"), read("estudio-shell.css")]);
  // (1) Repaso: panel con aire y una sola acción primaria según haya falladas.
  assert.match(mjs, /class="panel pad pr-review"/);
  assert.match(mjs, /button\(`Repetir falladas \(\$\{number\.format\(wrong\.length\)\}\)`, "mistakes", "primary"\)/);
  assert.match(mjs, /button\("Tarjetas rápidas", "review-cards", wrong\.length \? "secondary" : "primary"\)/);
  assert.match(mjs, /button\(`Repasar pendientes \(\$\{number\.format\(due\.length\)\}\)`, "due", "secondary"\)/);
  // (2) Pregunta en test: Salir visible; Marcar/Saltar/apuntes/qué repasar en el menú «⋯».
  assert.match(mjs, /class="session-exit" id="exit-session"/);
  assert.match(mjs, /class="session-more question-more" id="question-more"/);
  assert.match(mjs, /Más acciones de la pregunta/);
  assert.match(mjs, /id="mark-label"/);
  assert.match(mjs, /id="repasar-question"/);
  assert.match(mjs, /class="study-aid" id="study-aid" hidden/);
  assert.match(mjs, /questionMeta\(q, !exam && reveal\)/);
  assert.match(mjs, /aria-label="Marcar como duda"/);
  assert.match(mjs, /aria-label="Marcar como errata"/);
  // (3) Simulacro: primaria Siguiente (Entregar en la última) y resto en «Más acciones».
  assert.match(mjs, /class="session-more exam-more" id="exam-more"/);
  assert.match(mjs, /<summary>Más acciones<\/summary>/);
  assert.match(mjs, /button\("Entregar", "submit-exam", "primary"\)/);
  assert.match(mjs, /id="next">Siguiente<\/button>/);
  assert.match(mjs, /button\("Entregar simulacro", "submit-exam-sheet", "primary"\)/);
  // (4) Mi progreso sin datos: sin panel «Detalle» vacío.
  assert.match(mjs, /const hasDetail = attempts > 0/);
  assert.match(mjs, /\$\{weekPanel\(filas\.map\(row => row\.updated\)\)\}\$\{detalle\}/);
  // (5) Inicio sin repaso pendiente: no se pinta nada (U6-G1, ember 5).
  assert.doesNotMatch(mjs, /home-today/);
  assert.doesNotMatch(mjs, /ninguna pregunta por repasar/);
  // (6) Temario: dos acciones principales por tarjeta y el resto bajo «Más».
  assert.match(mjs, /data-guided-topic="\$\{esc\(t\.id\)\}">Estudiar<\/button>/);
  assert.match(mjs, /title="\$\{t\.pages\} páginas">Temario PDF<\/button>/);
  assert.match(mjs, /class="topic-more"><summary>Más<\/summary>/);
  // (7)+(8) Marco: la marca no se repite en Temas y <main> no deja outline al enfocar.
  assert.match(shell, /\.of:has\(\.guided-catalog-head\) \.shell-bar/);
  assert.match(shell, /\.of main#principal:focus/);
  assert.match(shell, /\.session-more-list/);
  assert.match(shell, /\.topic-more > summary/);
});

test("U6-G1 SW: shell v10 y activate purga opofuente-* salvo vigentes y legacy", async () => {
  const sw = await read("estudio-sw.mjs");
  assert.match(sw, /opofuente-estudio-shell-v10/);
  assert.doesNotMatch(sw, /opofuente-estudio-shell-v9"/);
  const handlers = {};
  const deleted = [];
  let claimed = false;
  globalThis.self = {
    registration: { scope: "https://example.test/app/" },
    location: { origin: "https://example.test" },
    addEventListener: (type, fn) => { handlers[type] = fn; },
    skipWaiting: async () => {},
    clients: { claim: async () => { claimed = true; } },
  };
  globalThis.caches = {
    keys: async () => ["opofuente-estudio-shell-v2", "opofuente-estudio-shell-v8", "opofuente-estudio-shell-v9",
      "opofuente-estudio-shell-v10", "opofuente-descargas-v1", "opofuente-descargas-indice-v1", "opofuente-estudio-v1", "otra-cache"],
    delete: async name => { deleted.push(name); },
    open: async () => { throw Error("no usado en activate"); },
    match: async () => undefined,
    has: async () => false,
  };
  await import("../app/estudio-sw.mjs");
  let waited;
  handlers.activate({ waitUntil: promise => { waited = promise; } });
  await waited;
  assert.equal(claimed, true);
  assert.deepEqual([...deleted].sort(), ["opofuente-estudio-shell-v2", "opofuente-estudio-shell-v8", "opofuente-estudio-shell-v9"]);
});

test("U6-G1 Más: inert al abrir, foco contenido y backdrop fuera del tabulador", async () => {
  const [html, mjs] = await Promise.all([read("estudio.html"), read("estudio.mjs")]);
  assert.match(html, /class="mas-backdrop"[^>]*tabindex="-1"/);
  assert.match(mjs, /querySelector\("\.shell-bar"\)\?\.toggleAttribute\("inert", true\)/);
  assert.match(mjs, /main\.toggleAttribute\("inert", true\)/);
  assert.match(mjs, /get\("primary-nav"\)\?\.toggleAttribute\("inert", true\)/);
  assert.match(mjs, /toggleAttribute\("inert", false\)/);
  assert.match(mjs, /masSheet\?\.addEventListener\("keydown"/);
  assert.match(mjs, /event\.key !== "Tab"/);
});

test("U6-G1 simulacro: defecto por programa, Anterior en el pie y reloj 1 s/250 ms", async () => {
  const mjs = await read("estudio.mjs");
  // Defecto por programa (indice.json → convocatorias) y aviso sin dato oficial.
  assert.match(mjs, /cyl-soporte-2026"[\s\S]*?\{ minutes: 97, denom: 4 \} : \{ minutes: 120, denom: 3 \}/);
  assert.match(mjs, /chosen\?\.minutes \?\? formato\.minutes/);
  assert.match(mjs, /chosen\?\.denom \?\? formato\.denom/);
  assert.match(mjs, /Los campos sin dato oficial usan valores ajustables\./);
  assert.doesNotMatch(mjs, /chosen\?\.minutes \?\? 60/);
  // «Anterior» fuera del menú «Más acciones» y visible junto a la primaria del pie.
  const examMore = mjs.match(/const examMore = exam \? `<details[\s\S]*?<\/details>`/)?.[0] ?? "";
  assert.equal(examMore.includes("Anterior"), false);
  assert.match(mjs, /\$\{examMore\}\$\{exam && s\.index \? button\("Anterior", "previous"\) : ""\}\$\{examPrimary\}/);
  // Reloj: 1 s normal y 250 ms solo en el último minuto.
  assert.match(mjs, /countdown = setInterval\(tick, remaining <= 60 \? 250 : 1000\)/);
  assert.doesNotMatch(mjs, /setInterval\(tick, 250\)/);
});

test("U6-G1 Inicio: pastilla-botón de programa y texto del control veraz", async () => {
  const [mjs, shell] = await Promise.all([read("estudio.mjs"), read("estudio-shell.css")]);
  assert.match(mjs, /<button type="button" class="label" id="home-program" aria-label="Cambiar de programa/);
  assert.doesNotMatch(mjs, /<span class="label">\$\{esc\(programLabel\)\}<\/span>/);
  assert.match(mjs, /libraryChoice\.program = libraryChoice\.program === "cyl-soporte-2026" \? "tai-2026" : "cyl-soporte-2026";\s*\n\s*home\(\);/);
  assert.match(mjs, /Lectura guiada con un control con preguntas del apartado\./);
  assert.match(shell, /\.of-home button\.label \{[^}]*min-height: 44px/);
});

test("U6-G1 fallada única (needsRetry) y regex de negativos en plural", async () => {
  const mjs = await read("estudio.mjs");
  assert.doesNotMatch(mjs, /c\.last === false/);
  assert.match(mjs, /const wrong = all\.filter\(progress\.needsRetry\)/);
  assert.match(mjs, /progress\.needsRetry\(c\) && \(!bloques\.size/);
  assert.ok((mjs.match(/progress\.needsRetry/g) ?? []).length >= 4);
  const literal = mjs.match(/const questionPrompt[^;]+/)?.[0].match(/\/(?:\\.|[^/])+\/[a-z]*/)?.[0];
  assert.ok(literal, "regex de questionPrompt localizable");
  const promptRegex = new Function(`return ${literal}`)();
  const mark = text => text.replace(promptRegex, word => `<mark>${word}</mark>`);
  for (const word of ["incorrecta", "incorrecto", "incorrectas", "incorrectos", "incorrectas/os",
    "falsa", "falso", "falsas", "falsos", "falsas/os", "excepto", "FALSAS"]) {
    assert.ok(mark(`Señale la opción ${word}`).includes(`<mark>${word}</mark>`), word);
  }
  assert.equal(mark("incorrectamente"), "incorrectamente");
});

test("U6-G1 descargas: un registro fallido no se cachea y se reintenta", async () => {
  const descargas = await import("../app/estudio-descargas.mjs");
  let attempts = 0;
  const originalNavigator = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  Object.defineProperty(globalThis, "navigator", { configurable: true, value: { serviceWorker: {
    register: async () => { attempts++; if (attempts === 1) throw Error("sin service worker"); return {}; },
    ready: Promise.resolve({ active: { postMessage() {} } }),
  } } });
  try {
    assert.equal(descargas.enableDownloads(), true);
    await assert.rejects(() => descargas.downloadCommand("packs-list"), /sin service worker/);
    assert.equal(attempts, 1);
    assert.equal(descargas.enableDownloads(), true);
    assert.equal(attempts, 2);
    await new Promise(resolve => setTimeout(resolve, 0));
  } finally {
    if (originalNavigator) Object.defineProperty(globalThis, "navigator", originalNavigator);
    else delete globalThis.navigator;
  }
});

test("U6-H contraste P1/P2: primario sin acotar, enlace en feature, Marcar cerrado y Detalle", async () => {
  const [tokens, shell, mjs] = await Promise.all([
    read("estudio-tokens.css"), read("estudio-shell.css"), read("estudio.mjs"),
  ]);
  // P1 raíz: el primario sin regla acotada (hoja/resultado de examen) no hereda
  // la tinta sobre el fondo heredado; par --brand/blanco en ambos temas.
  assert.match(tokens, /\.of \.button\.primary \{\s*background: var\(--brand\); color: #fff; \}/);
  // P1 Inicio: el enlace secundario dentro de la tarjeta oscura va en lima.
  assert.match(tokens, /\.of \.feature \.link \{ color: var\(--of-lime\); \}/);
  // P2 fantasma: con «Marcar» cerrado, #doubt/#report no ocupan nada medible.
  assert.match(shell, /\.mark-menu:not\(\[open\]\) > \.marking \{ display: none; \}/);
  assert.match(mjs, /id="doubt" aria-label="Marcar como duda"/);
  assert.match(mjs, /id="report" aria-label="Marcar como errata"/);
  // P2 Detalle: sin datos de ningún tipo no se pinta; con datos, abierto.
  assert.match(mjs, /const hasDetail = attempts > 0 \|\| assisted > 0 \|\| resolved > 0 \|\| rows\.length > 0 \|\| leidos > 0 \|\| controles > 0 \|\| fallos > 0;/);
  assert.match(mjs, /<details class="panel" open>\s*<summary>Detalle<\/summary>/);
});
