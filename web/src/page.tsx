/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The app as one web page, or as one file: the same screens, with the program running inside. */
import { render } from "preact";
import { useEffect, useState } from "preact/hooks";
import { ApiError, kept, setTransport, toDownloads, type Answer, type Call, type Transport } from "./api";
import { App } from "./app";
import { setLang, t, type Lang } from "./i18n";
import { able, startFile } from "./onefile";
import { startRouter } from "./router";
import { setStore, storeNow, type Store } from "./room";
import { Button, Mark } from "./ui";

declare const PAGE_VERSION: string;
declare const ONE_FILE: boolean;
type Port = { postMessage(m: any, t?: Transferable[]): void; onmessage: ((e: MessageEvent) => void) | null };
let port: Port;
const waiting = new Map<number, { ok: (a: Answer) => void; no: (e: unknown) => void }>();
let count = 0;
const listeners = new Set<(s: any) => void>();
let state = { progress: 0, ready: false, stopped: false, broken: "", net: false, old: false, newer: false };
const change = (s: Partial<typeof state>) => { state = { ...state, ...s }; listeners.forEach(f => f(state)); };

function listen(e: MessageEvent) {
  const m = e.data;
  if (m.id !== undefined) {
    const w = waiting.get(m.id); waiting.delete(m.id);
    if (m.answer) w?.ok(m.answer); else w?.no(new Error(m.failed));
  } else if ("progress" in m) change({ progress: m.progress });
  else if (m.ready) change({ ready: true });
  else if (m.store) setStore(m.store as Store);
  else if (m.stopped) { stop?.(); change({ ready: false, stopped: true }); }
  else if (m.broken) change({ broken: m.broken, net: !!m.net });
}

/** Ends the program and gives its memory back. Missing where the page does the work itself: then only loading the page again does. */
let stop: (() => void) | undefined;

/** A worker keeps the screens live while the matching runs. Where it cannot start, the page does the work itself. */
function start() {
  if (ONE_FILE) {
    if (!able()) return change({ broken: "This browser is too old for this file.", old: true });
    startFile(listen).then(p => { port = p; stop = "terminate" in p ? () => (p as Worker).terminate() : undefined; }, e => change({ broken: String(e) }));
    return;
  }
  let alive = false;
  const inPage = async () => {
    if (alive) return;
    alive = true; stop = undefined;
    const ch = new MessageChannel();
    port = ch.port1; port.onmessage = listen;
    const address = "./runtime.js";
    try { (await import(address)).serve(ch.port2); } catch (e) { change({ broken: String(e) }); }
  };
  try {
    const w = new Worker("worker.js", { type: "module" });
    port = w; stop = () => w.terminate();
    w.onmessage = e => { alive = true; listen(e); };
    w.onerror = () => { if (!alive) { w.terminate(); inPage(); } };
    setTimeout(() => { if (!alive) { w.terminate(); inPage(); } }, 15_000);
  } catch { inPage(); }
}

let saver: any = null;
const transport: Transport = {
  mode: ONE_FILE ? "file" : "page",
  call: (c: Call, who: string) => new Promise((ok, no) => { const id = ++count; waiting.set(id, { ok, no }); port.postMessage({ id, call: c, who }, c.bytes ? [c.bytes.buffer as ArrayBuffer] : []); }),
  given: id => port.postMessage({ given: id }),
  async give(name, type, body) {
    if (ONE_FILE) return toDownloads(name, type, body);
    if (!saver) throw new ApiError("download_here");
    try { await saver.save({ filename: name, data: new Blob([body as unknown as BlobPart]) }); }
    catch (e: any) {
      if (e?.code === "declined") return false;
      throw new ApiError(e?.code === "host_unavailable" ? "download_app" : e?.code === "rejected_extension" ? "download_type" : "download_here");
    }
  },
};

const again = () => { if (state.stopped && !stop) return location.reload(); waiting.clear(); change({ broken: "", net: false, stopped: false, progress: 0 }); start(); };
// Closing the window would lose what the browser could not keep: the browser asks first.
addEventListener("beforeunload", e => { if (storeNow().unsaved.length) { e.preventDefault(); e.returnValue = true; } });

function Page() {
  const [s, set] = useState(state);
  useEffect(() => { listeners.add(set); set(state); return () => { listeners.delete(set); }; }, []);
  if (s.ready) return <App newer={s.newer} />;
  if (s.stopped) return (
    <main class="boot" id="main"><Mark size={180} /><h1>{t("app.name")}</h1>
      <p class="problem" role="alert"><span>{t("room.stopped")} {storeNow().unsaved.map(x => t("room.stopped_lost", { title: x.title })).join(" ")}</span></p>
      <Button g="retry" kind="main" onClick={again}>{t("act.retry")}</Button>
    </main>
  );
  return (
    <main class="boot" id="main"><Mark size={180} /><h1>{t("app.name")}</h1>
      {s.broken ? <><p class="problem" role="alert"><span>{t(s.old ? "app.failed_old" : s.net ? "app.failed_net" : "app.failed")}</span></p><Button g="retry" kind="main" onClick={again}>{t("act.retry")}</Button><pre class="raw">{s.broken}</pre></> :
        <><p role="status">{t(s.progress < 1 && !ONE_FILE ? "app.loading_python" : "app.loading")}</p><progress max={1} value={s.progress < 1 ? s.progress : undefined} aria-label={t("app.loading")} /></>}
      <p class="hint">{t(ONE_FILE ? "app.file_of" : "app.copy_of", { v: PAGE_VERSION })}</p>
    </main>
  );
}

setLang((kept("lang") || (navigator.language?.toLowerCase().startsWith("fr") ? "fr" : "en")) as Lang);
const theme = kept("theme");
if (ONE_FILE && theme) document.documentElement.dataset.theme = theme;
setTransport(transport);
startRouter(false);
if (!ONE_FILE) (globalThis as any).claude?.use?.("downloads").then((d: any) => { saver = d; }, () => {});
document.getElementById("app")!.textContent = "";
render(<Page />, document.getElementById("app")!);
start();
// Is this an old copy? The newest version's date stands in a small file that is never taken from the browser's store.
if (!ONE_FILE) (async () => { try { const r = await fetch("version.json", { cache: "no-store" }), v = r.ok ? await r.json() : null; if (v?.version && v.version !== PAGE_VERSION) change({ newer: true }); } catch { /* no answer: nothing to say */ } })();
