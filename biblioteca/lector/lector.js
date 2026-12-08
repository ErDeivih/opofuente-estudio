/* Biblioteca Opofuente: lector de temario en PDF, test por tema y bandeja de recursos. */
(() => {
  "use strict";
  const IND = window.OPO_INDICE || { temas: {}, programas: [] };
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const guardado = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem("bib:" + k)); localStorage.setItem("bib:" + k, JSON.stringify(v)); } catch { return null; } };
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const md = (t) => esc(t)
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,;:]|$)/g, "$1<i>$2</i>");

  let prog = guardado("prog") || "tai-2026";
  let actual = null;
  let mapaCyl = {};

  // ---------- pestañas ----------
  function vista(v) {
    $$(".pestanas button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.vista === v)));
    $$(".panel").forEach((p) => p.classList.toggle("activo", p.dataset.panel === v));
    if (v === "test") pintarTest();
    if (v === "bandeja") cargarBandeja();
    if (v === "estado") pintarEstado();
    if (v === "recursos") pintarRecursos();
    guardado("vista", v);
  }
  $$(".pestanas button").forEach((b) => b.addEventListener("click", () => vista(b.dataset.vista)));
  $("#menu").addEventListener("click", () => $("#lateral").classList.toggle("abierto"));

  // ---------- lista de temas ----------
  function temasDe(p) {
    const pr = (IND.programas || []).find((x) => x.id === p);
    return (pr ? pr.temas : []).map((id) => ({ id, ...(IND.temas[p + "/" + id] || { id, titulo: id, estado: "pendiente" }) }));
  }
  function pintarLista() {
    $$(".programas button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.prog === prog)));
    const f = $("#filtro").value.trim().toLowerCase();
    const cont = $("#listaTemas");
    cont.innerHTML = "";
    let grupo = null;
    for (const t of temasDe(prog)) {
      const txt = `${t.etiqueta} ${t.titulo} ${t.epigrafe}`.toLowerCase();
      if (f && !txt.includes(f)) continue;
      const g = t.bloque || "";
      if (g !== grupo) { grupo = g; const h = document.createElement("h3"); h.textContent = g; cont.append(h); }
      const b = document.createElement("button");
      b.className = "tema";
      b.dataset.id = t.id;
      if (actual && actual.id === t.id) b.setAttribute("aria-current", "true");
      const stats = guardado("stats:" + prog + "/" + t.id);
      const info = [t.paginas ? t.paginas + " pág." : "", t.preguntas ? t.preguntas + " preguntas" : "", stats ? `${stats.ok}/${stats.total} acertadas` : ""].filter(Boolean).join(" · ");
      b.innerHTML = `<b>${esc(t.etiqueta || t.id)}</b>${esc(t.titulo || "")}<small>${t.estado === "ok" ? esc(info) : '<span class="hueco">sin PDF todavía</span>'}${t.hueco ? ' · <span class="hueco">falta material CyL</span>' : ""}</small>`;
      b.addEventListener("click", () => abrir(t.id));
      cont.append(b);
    }
    $("#pieIndice").textContent = IND.actualizado ? `Temario construido el ${IND.actualizado}` : "Temario sin construir todavía.";
  }
  $$(".programas button").forEach((b) => b.addEventListener("click", () => { prog = b.dataset.prog; guardado("prog", prog); pintarLista(); }));
  $("#filtro").addEventListener("input", pintarLista);

  $("#abrirRepaso").addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    $("#visor").src = $("#abrirRepaso").href;
    vista("leer");
  });

  function abrir(id, apartado) {
    const t = IND.temas[prog + "/" + id];
    if (!t) return;
    actual = { ...t, id, prog };
    guardado("tema", { prog, id });
    $("#cabeceraTema").hidden = false;
    $("#etiquetaTema").textContent = `${t.etiqueta} · ${t.bloque || ""}`;
    $("#tituloTema").textContent = t.titulo;
    $("#epigrafeTema").textContent = t.epigrafe;
    const repaso = $("#abrirRepaso");
    repaso.hidden = !t.pdf || !t.partes?.includes("recurrencia");
    if (t.pdf) {
      const destino = apartado && /^[a-z0-9-]+$/.test(apartado) ? "#nameddest=" + apartado : "";
      const base = "../" + t.pdf + "?v=" + encodeURIComponent(t.huella || "");
      const url = base + destino;
      $("#visor").src = url;
      $("#visor").hidden = false;
      $("#bienvenida").hidden = true;
      $("#abrirPdf").href = url;
      $("#bajarPdf").href = url;
      if (!repaso.hidden) repaso.href = base + "#nameddest=prioridades-repaso";
    }
    $("#lateral").classList.remove("abierto");
    pintarLista();
    const v = $(".pestanas button[aria-selected=true]").dataset.vista;
    if (v === "test") pintarTest();
  }

  window.opoEnlacesPregunta = (q, programa = "tai-2026", tema = q.t) => {
    if (!tema || !IND.temas[`${programa}/${tema}`]) return "";
    const base = new URLSearchParams({ programa, tema });
    const lectura = new URLSearchParams(base);
    const apartado = q.t === tema && programa === "tai-2026" && /^[a-z0-9-]+$/.test(q.apartado || "");
    if (apartado) lectura.set("apartado", q.apartado);
    base.set("vista", "test");
    return `<div class="fila enlaces-estudio"><a href="?${esc(lectura)}" target="_blank" rel="noopener">${apartado ? "Leer apartado en el PDF" : "Leer tema en el PDF"}</a>
      <a href="?${esc(base)}" target="_blank" rel="noopener">Preguntas del tema</a></div>`;
  };

  // ---------- test del tema ----------
  let banco = null;
  let cargaBanco = null;
  function cargarBanco() {
    return cargaBanco ||= leerBanco();
  }
  async function leerBanco() {
    banco = {};
    try {
      const ind = await (await fetch("/app/estudio-datos/indice.json")).json();
      for (const b of ind.blocks) {
        const qs = await (await fetch("/app/estudio-datos/" + b.file)).json();
        for (const q of qs) {
          if (!q.t || !Number.isInteger(q.c) || !q.o) continue;
          let t = q.t;
          // El bloque I del banco histórico usa una numeración de temas distinta al anexo V.
          if (/^b1-t\d+$/.test(t)) continue;
          const m = /^cyl-soporte-2026-(especifico|comun)-t(\d+)/.exec(t);
          if (m) t = "cyl-" + (m[1] === "comun" ? "c" : "e") + m[2].padStart(2, "0");
          (banco[t] ||= []).push(q);
        }
      }
    } catch (e) { console.warn("Sin banco de la app", e); }
    try {
      const ind = await (await fetch("../preguntas/indice.json")).json();
      const sustituidas = new Set();
      for (const f of ind.fuentes || []) {
        const qs = await (await fetch("../preguntas/" + f.fichero)).json();
        for (const q of qs) {
          if (!q.t || q.anulada) continue;
          (banco[q.t] ||= []).push(q);
          if (q.enApp) sustituidas.add(q.enApp);
        }
      }
      for (const t of Object.keys(banco)) banco[t] = banco[t].filter((q) => !sustituidas.has(q.id));
    } catch (e) { console.warn("Sin bancos importados", e); }
    await Promise.all(["practica-tai-2026.json", "supuestos-rest28.json", "practica-cyl-temas.json", "supuesto-cyl-licencias.json"].map(async (fichero) => {
      const r = await fetch("../preguntas/" + fichero);
      if (!r.ok) return;
      for (const q of (await r.json()).flatMap((entrada) => entrada.preguntas || [entrada])) (banco[q.t] ||= []).push(q);
    })).catch((e) => console.warn("Sin uno de los bancos de práctica", e));
    try { mapaCyl = (await (await fetch("../programas/fuentes-por-tema.json")).json())["cyl-soporte-2026"] || {}; } catch { mapaCyl = {}; }
    return banco;
  }
  function preguntasDelTema() {
    if (!actual) return [];
    let ids = [actual.id];
    if (actual.prog === "cyl-soporte-2026") ids = ids.concat((mapaCyl[actual.id] || {}).tai || []);
    const vistos = new Set();
    return ids.flatMap((i) => banco[i] || []).filter((q) => !vistos.has(q.id) && vistos.add(q.id));
  }
  let sesion = null;
  async function pintarTest() {
    const cont = $("#test");
    if (!actual) { cont.innerHTML = '<p class="vacio">Elige un tema para practicar sus preguntas.</p>'; return; }
    cont.innerHTML = '<p class="vacio">Cargando preguntas…</p>';
    await cargarBanco();
    const todas = preguntasDelTema();
    if (!todas.length) { cont.innerHTML = `<p class="vacio">Todavía no hay preguntas asignadas a ${esc(actual.etiqueta)}.</p>`; return; }
    const incluir = Boolean(guardado("test:incluir-sin-explicacion"));
    const explicadas = todas.filter((q) => q.x?.trim());
    const qs = incluir ? todas : explicadas;
    const sinExplicacion = todas.length - explicadas.length;
    if (!qs.length) {
      cont.innerHTML = `<p class="vacio">Todavía no hay preguntas con explicación en este tema.</p>${opcionExplicaciones(incluir, sinExplicacion)}`;
      escucharExplicaciones();
      return;
    }
    const clave = actual.prog + "/" + actual.id;
    if (!sesion || sesion.clave !== clave || sesion.incluir !== incluir) {
      const fallos = new Set(guardado("fallos:" + clave) || []);
      const orden = qs.slice().sort((a, b) => (fallos.has(b.id) - fallos.has(a.id)) || Math.random() - 0.5);
      sesion = { clave, qs: orden, i: 0, ok: 0, hechas: 0, incluir, sinExplicacion };
    }
    pintarPregunta();
  }
  function opcionExplicaciones(incluir, cantidad) {
    return cantidad ? `<label class="suave"><input id="incluirSinExplicacion" type="checkbox" ${incluir ? "checked" : ""}> Incluir preguntas pendientes de explicación (${cantidad})</label>` : "";
  }
  function escucharExplicaciones() {
    $("#incluirSinExplicacion")?.addEventListener("change", (e) => {
      guardado("test:incluir-sin-explicacion", e.target.checked);
      pintarTest();
    });
  }
  function pintarPregunta() {
    const cont = $("#test");
    const s = sesion;
    const q = s.qs[s.i % s.qs.length];
    const stats = guardado("stats:" + s.clave) || { ok: 0, total: 0 };
    cont.innerHTML = `
      <div class="marcador"><span>Pregunta <b>${s.i + 1}</b> de ${s.qs.length}</span><span>En esta sesión: <b>${s.ok}/${s.hechas}</b></span><span>Histórico del tema: <b>${stats.ok}/${stats.total}</b></span></div>
      <div class="tarjeta">
        ${q.contexto ? `<details class="meta"><summary>Enunciado del supuesto</summary><p>${md(q.contexto)}</p></details>` : ""}
        <p class="enunciado">${md(q.e)}</p>
        <div id="opciones">${q.o.map((o, j) => `<button class="opcion" data-j="${j}"><b>${"abcdefgh"[j]})</b> ${md(o)}</button>`).join("")}</div>
        <div id="tras" hidden></div>
      </div>
      <div class="fila"><button class="boton-sec" id="saltar">Saltar</button><span class="suave">Teclas 1–${q.o.length} para responder, Intro para seguir.</span></div>
      ${opcionExplicaciones(s.incluir, s.sinExplicacion)}`;
    $$(".opcion", cont).forEach((b) => b.addEventListener("click", () => responder(+b.dataset.j)));
    $("#saltar").addEventListener("click", siguiente);
    escucharExplicaciones();
  }
  function responder(j) {
    const s = sesion;
    const q = s.qs[s.i % s.qs.length];
    if (!$("#tras").hidden) return;
    const bien = j === q.c;
    $$(".opcion").forEach((b) => {
      b.disabled = true;
      const k = +b.dataset.j;
      if (k === q.c) b.classList.add("correcta");
      else if (k === j) b.classList.add("fallada");
    });
    s.hechas++; if (bien) s.ok++;
    const st = guardado("stats:" + s.clave) || { ok: 0, total: 0 };
    st.total++; if (bien) st.ok++;
    guardado("stats:" + s.clave, st);
    const fallos = new Set(guardado("fallos:" + s.clave) || []);
    bien ? fallos.delete(q.id) : fallos.add(q.id);
    guardado("fallos:" + s.clave, [...fallos]);
    const tras = $("#tras");
    tras.hidden = false;
    const notas = (q.notas || []).map((n, k) => (n && k !== q.c ? `<li><b>${"abcdefgh"[k]})</b> ${md(n)}</li>` : "")).join("");
    tras.innerHTML = `<div class="explicacion"><b>${bien ? "Correcto." : "La correcta es la " + "abcdefgh"[q.c] + ")."}</b> ${q.x ? md(q.x) : "<i>Esta pregunta aún no tiene explicación.</i>"}
        ${notas ? `<p style="margin:10px 0 4px"><b>Por qué no las demás</b></p><ul style="margin:0;padding-left:18px">${notas}</ul>` : ""}
        ${q.refs && q.refs.length ? `<p class="meta">Referencias: ${q.refs.map((ref, i) => /^https?:\/\//.test(ref) ? `<a href="${esc(ref)}" target="_blank" rel="noopener">Fuente ${i + 1}</a>` : esc(ref)).join(" · ")}</p>` : ""}
        ${q.obsoleta ? `<p style="color:var(--mal)"><b>Ojo:</b> la norma ha cambiado desde este examen. ${md(q.nota_obsoleta || "")}</p>` : ""}</div>
      <div class="meta">${esc([q.f, q.keyState || q.proof || q.clave].filter(Boolean).join(" · "))}</div>
      ${window.opoEnlacesPregunta(q, actual.prog, actual.id)}
      <p><button class="boton" id="seguir">Siguiente</button></p>`;
    $("#seguir").addEventListener("click", siguiente);
    $("#seguir").focus();
    pintarLista();
  }
  function siguiente() { sesion.i = (sesion.i + 1) % sesion.qs.length; pintarPregunta(); }
  document.addEventListener("keydown", (e) => {
    if (!$('[data-panel="test"]').classList.contains("activo") || !sesion || e.target.matches("input,select,textarea")) return;
    if (/^[1-8]$/.test(e.key)) { const b = $$(".opcion")[+e.key - 1]; if (b && !b.disabled) b.click(); }
    if (e.key === "Enter" && $("#seguir") && (!e.target.matches("a,button") || e.target.id === "seguir")) { e.preventDefault(); siguiente(); }
  });

  // ---------- bandeja ----------
  let api = null;
  async function hayApi() {
    if (api !== null) return api;
    try { api = (await fetch("/api/bandeja")).ok; } catch { api = false; }
    $("#avisoApi").hidden = api;
    $("#formEnlace").hidden = !api;
    return api;
  }
  function opcionesTema(sel) {
    const ops = [];
    for (const p of IND.programas || []) {
      for (const id of p.temas) {
        const t = IND.temas[p.id + "/" + id] || {};
        ops.push(`<option value="${p.id}/${id}" ${sel === p.id + "/" + id ? "selected" : ""}>${p.id === "tai-2026" ? "TAI" : "CyL"} ${esc(t.etiqueta || id)} · ${esc((t.titulo || "").slice(0, 60))}</option>`);
      }
    }
    return ops.join("");
  }
  async function cargarBandeja() {
    const cont = $("#listaBandeja");
    if (!(await hayApi())) { cont.innerHTML = ""; return; }
    const reg = await (await fetch("/api/bandeja")).json();
    const es = (reg.entradas || []).slice().reverse();
    if (!es.length) { cont.innerHTML = '<p class="suave">Aún no has subido nada.</p>'; return; }
    cont.innerHTML = es.map((e) => {
      const sug = (e.sugerencias || [])[0];
      const chips = [
        `<span class="chip">${esc(e.tipo)}</span>`,
        `<span class="chip ${e.estado === "asignado" ? "ok" : "ambar"}">${esc(e.estado)}</span>`,
        e.duplicado_exacto ? '<span class="chip ok">copia exacta</span>' : e.en_fondo ? '<span class="chip">coincidencia por revisar</span>' : "",
        e.parece_test ? `<span class="chip">parece un test</span>` : "",
      ].join("");
      const asig = (e.asignado || []).map((a) => `${esc(a.tema)} (${esc(a.rol)})`).join(", ");
      const urls = (e.urls || []).filter((u) => /^https?:\/\//.test(u));
      return `<div class="item-bandeja" data-id="${esc(e.id)}">
        <h4>${esc(e.nombre)}</h4>
        <div>${chips} <span class="suave">${(e.bytes / 1024 / 1024).toFixed(2)} MB · ${esc(e.subido)}</span></div>
        ${e.duplicado_exacto ? `<p class="suave">Mismo contenido que «${esc(e.duplicado_exacto.nombre)}». ${e.duplicado_exacto.usos.length ? "Uso registrado: " + esc(e.duplicado_exacto.usos.join(", ")) : ""}</p>` : e.en_fondo ? `<p class="suave">Posible coincidencia con «${esc(e.en_fondo)}» del fondo.</p>` : ""}
        ${asig ? `<p class="suave">Asignado a: ${asig}</p>` : ""}
        ${urls.length ? `<p class="suave">${urls.map((url, i) => `<a href="${esc(url)}" target="_blank" rel="noopener" title="${esc(url)}">Fuente web${i ? " " + (i + 1) : ""}</a>`).join(" · ")}</p>` : ""}
        ${e.estado !== "descartado" ? `<div class="fila" style="margin-top:8px">
          <select class="selTema">${opcionesTema(sug && sug.tema)}</select>
          <select class="selRol">
            <option value="anexo">Material añadido (tal cual)</option>
            <option value="desarrollo">Desarrollo</option>
            <option value="resumen">Resumen</option>
            <option value="extra">Ampliación</option>
            <option value="test" ${e.parece_test ? "selected" : ""}>Test</option>
          </select>
          <button class="boton asignar">Añadir al tema</button>
          <button class="boton-sec descartar">Descartar</button></div>
          ${sug ? `<p class="suave">Sugerencia: ${(e.sugerencias || []).map((s) => esc(s.tema)).join(", ")}</p>` : ""}` : ""}
      </div>`;
    }).join("");
    $$(".asignar", cont).forEach((b) => b.addEventListener("click", async () => {
      const it = b.closest(".item-bandeja");
      b.disabled = true; b.textContent = "Añadiendo…";
      const r = await fetch("/api/asignar", { method: "POST", body: JSON.stringify({ id: it.dataset.id, tema: $(".selTema", it).value, rol: $(".selRol", it).value }) });
      const j = await r.json();
      b.textContent = j.error ? "Error: " + j.error : j.ya_asignado ? "Ya estaba añadido a este tema" : "Añadido. Reconstruyendo el tema…";
      setTimeout(cargarBandeja, 1500);
    }));
    $$(".descartar", cont).forEach((b) => b.addEventListener("click", async () => {
      await fetch("/api/descartar", { method: "POST", body: JSON.stringify({ id: b.closest(".item-bandeja").dataset.id }) });
      cargarBandeja();
    }));
  }
  async function subir(files) {
    if (!(await hayApi())) return;
    for (const f of files) {
      const cont = $("#listaBandeja");
      const p = document.createElement("p");
      p.className = "suave";
      p.textContent = `Subiendo ${f.name}…`;
      cont.prepend(p);
      const r = await fetch("/api/subir", { method: "POST", headers: { "X-Nombre": encodeURIComponent(f.name) }, body: f });
      const j = await r.json();
      p.textContent = j.error ? `${f.name}: ${j.error}` : j.repetido ? `${f.name}: ya estaba en la bandeja.` : `${f.name}: recibido.`;
    }
    cargarBandeja();
  }
  const zona = $("#zona");
  async function subirEnlace(url) {
    if (!(await hayApi()) || !url) return;
    const estado = $("#estadoEnlace");
    const boton = $("#formEnlace button");
    if (boton.disabled) return;
    boton.disabled = true;
    estado.hidden = false;
    estado.textContent = "Importando enlace…";
    try {
      const r = await fetch("/api/enlace", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || "No se ha podido leer el enlace.");
      estado.textContent = j.repetido ? "El contenido ya estaba en la bandeja." : "Recurso recibido. Revisa el tema sugerido antes de añadirlo.";
      $("#formEnlace").reset();
      await cargarBandeja();
    } catch (e) {
      estado.textContent = e.message;
    } finally {
      boton.disabled = false;
    }
  }
  $("#formEnlace").addEventListener("submit", (e) => {
    e.preventDefault();
    subirEnlace($("#urlRecurso").value.trim());
  });
  ["dragenter", "dragover"].forEach((ev) => zona.addEventListener(ev, (e) => { e.preventDefault(); zona.classList.add("encima"); }));
  ["dragleave", "drop"].forEach((ev) => zona.addEventListener(ev, (e) => { e.preventDefault(); zona.classList.remove("encima"); }));
  zona.addEventListener("drop", (e) => {
    const archivos = [...e.dataTransfer.files];
    if (archivos.length) return subir(archivos);
    const urls = e.dataTransfer.getData("text/uri-list").split(/\r?\n/);
    const url = urls.find((l) => l && !l.startsWith("#")) || e.dataTransfer.getData("text/plain").trim();
    if (url) subirEnlace(url);
  });
  $("#ficheros").addEventListener("change", (e) => subir([...e.target.files]));

  // ---------- recursos del fondo ----------
  const REC = window.OPO_RECURSOS || { recursos: [], resumen: {} };
  const CLASES = { test: "Tests y exámenes", soluciones: "Plantillas y soluciones", supuesto: "Supuestos prácticos", temario: "Temario y apuntes", resumen: "Resúmenes y esquemas", norma: "Normativa", tarjetas: "Tarjetas", otro: "Otros" };
  function filaRecurso(r, p) {
    const chips = [r.paginas ? r.paginas + " pág." : "", r.necesita_ocr ? '<span class="chip ambar">necesita OCR</span>' : "", !r.legible ? '<span class="chip">dentro de un ZIP</span>' : ""].filter(Boolean).join(" ");
    const nombre = r.legible ? `<a href="/api/fichero?id=${encodeURIComponent(r.id)}" target="_blank" rel="noopener">${esc(r.nombre)}</a>` : esc(r.nombre);
    return `<div class="item-bandeja"><h4>${nombre}</h4><div class="suave">${esc(r.origen)}${p ? " · afinidad " + p.toFixed(2) : ""} ${chips}</div></div>`;
  }
  function pintarRecursos() {
    const cont = $("#listaRecursos");
    const R = REC.resumen || {};
    $("#resumenRecursos").textContent = REC.recursos.length
      ? `Fondo catalogado el ${REC.generado}: ${R.documentos} documentos, ${R.con_texto} con texto, ${R.necesitan_ocr} pendientes de OCR.`
      : "El fondo aún no está catalogado (biblioteca/herramientas/catalogar_recursos.py).";
    const q = $("#buscaRecurso").value.trim().toLowerCase();
    if (q) {
      const hits = REC.recursos.filter((r) => r.nombre.toLowerCase().includes(q)).slice(0, 200);
      cont.innerHTML = `<p class="suave">${hits.length} resultado(s)</p>` + hits.map((r) => filaRecurso(r)).join("");
      return;
    }
    if (!actual) { cont.innerHTML = '<p class="vacio">Elige un tema para ver los recursos del fondo relacionados, o busca por nombre.</p>'; return; }
    const clave = actual.prog + "/" + actual.id;
    const lista = REC.recursos.map((r) => ({ r, t: (r.temas || []).find((t) => t.tema === clave) })).filter((x) => x.t).sort((a, b) => b.t.p - a.t.p);
    if (!lista.length) { cont.innerHTML = '<p class="vacio">No hay recursos del fondo asociados a este tema todavía.</p>'; return; }
    const grupos = {};
    for (const x of lista) (grupos[x.r.clase] ||= []).push(x);
    cont.innerHTML = Object.keys(CLASES).filter((c) => grupos[c]).map((c) =>
      `<details ${c === "test" || c === "temario" ? "open" : ""}><summary><b>${CLASES[c]}</b> (${grupos[c].length})</summary>${grupos[c].slice(0, 60).map((x) => filaRecurso(x.r, x.t.p)).join("")}</details>`).join("");
  }
  $("#buscaRecurso").addEventListener("input", pintarRecursos);

  // ---------- estado ----------
  function pintarEstado() {
    const filas = [];
    let ok = 0, pag = 0, huecos = 0;
    for (const p of IND.programas || []) {
      for (const id of p.temas) {
        const t = IND.temas[p.id + "/" + id] || {};
        if (t.estado === "ok") { ok++; pag += t.paginas || 0; }
        if (t.hueco) huecos++;
        filas.push(`<tr><td>${p.id === "tai-2026" ? "TAI" : "CyL"}</td><td>${esc(t.etiqueta || id)}</td><td>${esc(t.titulo || "")}</td><td>${t.paginas || "—"}</td><td>${esc((t.partes || []).filter((x, i, a) => a.indexOf(x) === i).join(", "))}</td><td>${t.hueco ? '<span class="chip ambar">falta</span> ' + esc(t.hueco) : ""}${t.estado === "error" ? '<span class="chip ambar">error</span>' : ""}</td></tr>`);
      }
    }
    $("#estado").innerHTML = `<div class="tarjeta"><b>${ok}</b> temas en PDF · <b>${pag.toLocaleString("es")}</b> páginas · <b>${huecos}</b> temas de CyL con material pendiente.<br><span class="suave">Construido el ${esc(IND.actualizado || "—")}.</span></div>
      <div class="tarjeta"><b>Inventario de fuentes</b> · <a href="../../informes/inventario-recursos.txt" target="_blank" rel="noopener">Abrir registro de uso y archivo</a><p id="resumenInventario" class="suave"></p>
        <form id="buscarInventario" class="formulario-enlace">
          <label for="consultaInventario">Busca por nombre, origen, tema o estado</label>
          <div class="fila"><input id="consultaInventario" type="search" required maxlength="120" placeholder="Anki, Telegram, b2-t06…"><button class="boton">Buscar</button></div>
        </form>
        <p id="estadoBusqueda" class="suave" role="status" hidden></p><ul id="resultadosInventario" class="resultados-inventario" hidden></ul>
      </div>
      <table><thead><tr><th></th><th>Tema</th><th>Título</th><th>Pág.</th><th>Partes</th><th>Pendiente</th></tr></thead><tbody>${filas.join("")}</tbody></table>`;
    fetch("/api/inventario").then((r) => r.ok ? r.json() : null).then((d) => {
      const n = $("#resumenInventario");
      if (!n || !d?.resumen?.archivos) return;
      const i = d.resumen;
      n.textContent = `${i.archivos.toLocaleString("es")} entradas de archivos · ${i.web} registros web · ${i.grupos_sha256} grupos de copias exactas · ${(i.por_integracion["original archivado"] || 0)} originales archivados`;
    }).catch(() => {});
    $("#buscarInventario").addEventListener("submit", buscarInventario);
  }

  async function buscarInventario(evento) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const q = formulario.querySelector("input").value.trim();
    if (!q) return;
    const boton = formulario.querySelector("button");
    const estado = $("#estadoBusqueda");
    const lista = $("#resultadosInventario");
    boton.disabled = true;
    lista.hidden = true;
    estado.hidden = false;
    estado.textContent = "Buscando…";
    try {
      const respuesta = await fetch("/api/inventario?" + new URLSearchParams({ q }));
      if (!respuesta.ok) throw new Error("Inventario no disponible");
      const { total, resultados } = await respuesta.json();
      if (!Array.isArray(resultados)) throw new Error("Inventario no disponible");
      estado.textContent = total === 0 ? "No hay coincidencias." : total > resultados.length ?
        `Se muestran ${resultados.length} de ${total.toLocaleString("es")} coincidencias.` :
        total === 1 ? "1 coincidencia." : `${total} coincidencias.`;
      lista.innerHTML = resultados.map((r) => `<li><b>${esc(r.nombre)}</b><div class="suave">${esc((r.origenes || []).join(" · "))}</div><div>${esc([r.clase, r.lectura, r.integracion].filter(Boolean).join(" · "))}</div><small>${esc(r.ruta)}${r.miembro ? " › " + esc(r.miembro) : ""}</small></li>`).join("");
      lista.hidden = resultados.length === 0;
    } catch {
      estado.textContent = "No se ha podido consultar el inventario.";
    } finally {
      boton.disabled = false;
    }
  }

  // ---------- arranque ----------
  const inicio = new URLSearchParams(location.search);
  const solicitado = inicio.get("programa") + "/" + inicio.get("tema");
  pintarLista();
  const ult = guardado("tema");
  if (IND.temas[solicitado]) {
    prog = inicio.get("programa");
    abrir(inicio.get("tema"), inicio.get("apartado"));
  } else if (ult && ult.prog === prog && IND.temas[prog + "/" + ult.id]) abrir(ult.id);
  const v = IND.temas[solicitado] ? (inicio.get("vista") === "test" ? "test" : "leer") : guardado("vista");
  if (v && v !== "leer") vista(v);
})();
