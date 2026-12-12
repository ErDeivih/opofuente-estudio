let registration;

export function enableDownloads() {
  if (!("serviceWorker" in navigator)) return false;
  registration ??= navigator.serviceWorker.register("./estudio-sw.mjs")
    .then(() => navigator.serviceWorker.ready)
    .catch(error => { registration = undefined; throw error; });
  return true;
}

export async function downloadCommand(type, fields = {}, onProgress) {
  if (!enableDownloads()) throw Error("Abre la academia mediante su dirección HTTPS para usar las descargas.");
  const service = await registration;
  const channel = new MessageChannel();
  return new Promise((resolve, reject) => {
    let timer;
    const finish = (error, data) => {
      clearTimeout(timer);
      channel.port1.close();
      if (error) reject(error);
      else resolve(data);
    };
    const resetTimer = () => {
      clearTimeout(timer);
      timer = setTimeout(() => finish(Error("No se pudo confirmar la descarga. Comprueba el espacio y vuelve a intentarlo.")), 120000);
    };
    resetTimer();
    channel.port1.onmessage = ({ data }) => {
      if (data.progress !== undefined) {
        resetTimer();
        onProgress?.(data.progress, data.total);
      } else finish(data.ok ? null : Error(data.error), data);
    };
    service.active.postMessage({ type, ...fields }, [channel.port2]);
  });
}

export const megabytes = bytes => bytes < 50000 ? `${Math.max(1, Math.round(bytes / 1000))} kB` :
  new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 }).format(bytes / 1e6) + " MB";

export const downloadSize = (pack, withPdfs = true) => Object.values(pack.files).reduce((sum, size) => sum + size, 0) +
  (withPdfs ? pack.pdfs.reduce((sum, item) => sum + item.bytes, 0) : 0);

export const downloadAssets = packs => new Map(packs.flatMap(pack => pack.assets.map(asset => [asset.url, asset.bytes])));
