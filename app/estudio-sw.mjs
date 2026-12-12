const SHELL_CACHE = "opofuente-estudio-shell-v10";
const CONTENT_CACHE = "opofuente-descargas-v1";
const RECORD_CACHE = "opofuente-descargas-indice-v1";
const LEGACY_CACHE = "opofuente-estudio-v1";
const BASE = self.registration.scope;
const SHELL = [
  "estudio.html", "estudio.css", "estudio-tokens.css", "estudio-shell.css", "estudio-tema.css", "estudio-practica.css", "estudio-extras.css", "estudio.mjs", "estudio-progreso.mjs", "estudio-orientacion.mjs", "estudio-pdf.mjs", "estudio-recorrido.mjs",
  "estudio-tema.mjs", "estudio-tema-vista.mjs", "estudio-descargas.mjs", "estudio.webmanifest", "estudio-icon-192.png", "estudio-icon-512.png",
  "vendor/ts-fsrs.mjs", "vendor/pdfjs/pdf.min.mjs", "vendor/pdfjs/pdf.worker.min.mjs",
];
const MANIFEST = "estudio-datos/indice.json";
const CHUNK = /^estudio-datos\/(?:descarga|haddouche)-[a-z0-9-]+-[a-f0-9]{16}\.json$/;
const FIGURE = /^estudio-datos\/figuras\/[\w.-]+\.(?:png|jpe?g|webp|gif|svg)$/;
const PDF = /^pdf\/(?:tai-2026|cyl-soporte-2026|lecturas)\/[a-z0-9-]+\.pdf$/;
const RECORD = id => new URL("estudio-datos/.descarga-" + id, BASE).href;

self.addEventListener("install", event => {
  event.waitUntil(caches.open(SHELL_CACHE)
    .then(cache => cache.addAll([...SHELL, MANIFEST].map(path => new URL(path, BASE))))
    .then(() => self.skipWaiting()));
});

const CURRENT_CACHES = [SHELL_CACHE, CONTENT_CACHE, RECORD_CACHE];

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names
      .filter(name => name.startsWith("opofuente-") && !CURRENT_CACHES.includes(name) && name !== LEGACY_CACHE)
      .map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});

async function core(request) {
  const cache = await caches.open(SHELL_CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) await cache.put(request, response.clone());
    if (response.status < 500) return response;
    return await cache.match(request) ?? response;
  } catch (error) {
    const saved = await cache.match(request);
    if (saved) return saved;
    throw error;
  }
}

self.addEventListener("fetch", event => {
  const { request } = event;
  const target = new URL(request.url);
  if (request.method !== "GET" || target.origin !== self.location.origin) return;
  const relative = request.url.startsWith(BASE) ? target.pathname.slice(new URL(BASE).pathname.length) : "";
  if (relative === MANIFEST || SHELL.includes(relative)) {
    event.respondWith(core(request));
    return;
  }
  if (!relative.startsWith("estudio-datos/") && !target.pathname.endsWith(".pdf")) return;
  event.respondWith((async () => {
    const cache = await caches.open(CONTENT_CACHE);
    const saved = await cache.match(request);
    if (saved) return saved;
    try {
      const response = await fetch(request);
      if (response.status < 500) return response;
      return await legacyMatch(request) ?? response;
    } catch (error) {
      const old = await legacyMatch(request);
      if (old) return old;
      throw error;
    }
  })());
});

function legacyMatch(request) {
  return caches.match(request, { cacheName: LEGACY_CACHE });
}

async function records() {
  const index = await caches.open(RECORD_CACHE);
  return Promise.all((await index.keys()).map(async key => (await index.match(key)).json()));
}

async function prune(content, downloads) {
  const inUse = new Set(downloads.flatMap(pack => pack.assets.map(({ url }) => url)));
  await Promise.all((await content.keys()).filter(key => !inUse.has(key.url)).map(key => content.delete(key)));
}

async function overview() {
  const content = await caches.open(CONTENT_CACHE);
  const index = await caches.open(RECORD_CACHE);
  const existing = [];
  for (const pack of await records()) {
    if ((await Promise.all(pack.assets.map(({ url }) => content.match(url)))).every(Boolean)) existing.push(pack);
    else await index.delete(RECORD(pack.id));
  }
  await prune(content, existing);
  return existing;
}

function packAssets(pack, manifest, withPdfs) {
  const assets = Object.entries(pack.files).map(([path, bytes]) => {
    if (!(CHUNK.test(path) || FIGURE.test(path))) throw Error("Archivo de descarga inválido.");
    return { url: new URL(path, BASE).href, bytes };
  });
  const pdfBase = manifest.pdfBase && new URL(manifest.pdfBase, BASE);
  if (withPdfs && pdfBase) for (const pdf of pack.pdfs) {
    if (!PDF.test(pdf.path) || !/^[a-f0-9]+$/i.test(pdf.version)) throw Error("Ruta de PDF inválida.");
    const url = new URL(pdf.path, pdfBase);
    if (url.origin !== self.location.origin) throw Error("El PDF tiene que pertenecer a la academia.");
    url.searchParams.set("v", pdf.version);
    assets.push({ url: url.href, bytes: pdf.bytes });
  }
  return assets;
}

async function save(id, withPdfs, reply) {
  const manifest = await (await core(new Request(new URL(MANIFEST, BASE)))).json();
  const pack = manifest.downloads?.find(item => item.id === id);
  if (!pack) throw Error("Esta descarga ya no está disponible.");
  const content = await caches.open(CONTENT_CACHE);
  const index = await caches.open(RECORD_CACHE);
  const assets = packAssets(pack, manifest, withPdfs);
  let loaded = 0;
  try {
    for (const asset of assets) {
      if (!await content.match(asset.url)) {
        const response = await fetch(asset.url, { cache: "no-store" });
        if (!response.ok) throw Error("No se pudo guardar todo el material. Vuelve a intentarlo con conexión.");
        const blob = await response.blob();
        if (blob.size !== asset.bytes) throw Error("El material cambió durante la descarga. Recarga e inténtalo de nuevo.");
        await content.put(asset.url, new Response(blob, { headers: { "Content-Type": response.headers.get("Content-Type") || blob.type } }));
      }
      loaded += asset.bytes;
      reply.postMessage({ progress: loaded, total: assets.reduce((sum, item) => sum + item.bytes, 0) });
    }
    await index.put(RECORD(id), new Response(JSON.stringify({ id, file: pack.file, title: pack.title, kind: pack.kind,
      count: pack.count, group: pack.group, block: pack.block, assets,
      withPdfs: Boolean(withPdfs && manifest.pdfBase && pack.pdfs.length),
      savedAt: Date.now() }), { headers: { "Content-Type": "application/json" } }));
  } finally {
    await prune(content, await records());
  }
}

let queue = Promise.resolve();
self.addEventListener("message", event => {
  const { type, id, withPdfs } = event.data ?? {};
  const reply = event.ports[0];
  if (!reply || !["packs-list", "packs-save", "packs-delete", "packs-delete-legacy"].includes(type)) return;
  if (id !== undefined && !/^[a-z0-9-]{1,140}$/.test(id)) return;
  const task = queue.then(async () => {
    if (type === "packs-save") await save(id, withPdfs, reply);
    if (type === "packs-delete") await (await caches.open(RECORD_CACHE)).delete(RECORD(id));
    if (type === "packs-delete-legacy") await caches.delete(LEGACY_CACHE);
    reply.postMessage({ ok: true, packs: await overview(), legacy: await caches.has(LEGACY_CACHE) });
  }).catch(error => {
    reply.postMessage({ ok: false, error: error.name === "QuotaExceededError" ?
      "No queda espacio para esta descarga. Libera una descarga y vuelve a intentarlo." : error.message });
  });
  queue = task;
  event.waitUntil(task);
});
