/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The app as one file that a double-click opens. Python, the program and the styles stand in the page as
 *  packed text; this takes them out and starts the program. Nothing is fetched, and the page's own rules
 *  forbid it to: see the Content-Security-Policy in page/build-onefile.mjs. */
import { shelf } from "../page/shelf.js";

type Port = { postMessage(m: any, t?: Transferable[]): void; onmessage: ((e: MessageEvent) => void) | null };
const text = (id: string) => document.getElementById("part-" + id)!.textContent!.trim();

async function unpack(id: string): Promise<Uint8Array> {
  const s = atob(text(id)), b = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i);
  return new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
}
const words = (b: Uint8Array) => new TextDecoder().decode(b);

/** The style sheet of the report, for its preview. */
export const reportStyles = () => text("report.css");
/** Can this browser open the file at all? */
export const able = () => typeof DecompressionStream === "function" && typeof WebAssembly === "object" && typeof indexedDB !== "undefined";

export async function startFile(listen: (e: MessageEvent) => void): Promise<Port> {
  const code = words(await unpack("program.js"));
  const files = async () => ({ wasm: await unpack("python.wasm"), lib: await unpack("library.json"), app: await unpack("app.json"), lock: JSON.parse(text("lock.json")) });
  let kept: ReturnType<typeof shelf> | undefined;
  const keep = () => kept ??= shelf();
  try {
    const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" })), w = new Worker(url);
    const lives = await new Promise<boolean>(ok => { w.onmessage = () => ok(true); w.onerror = e => { e.preventDefault?.(); ok(false); }; setTimeout(() => ok(false), 15_000); });
    URL.revokeObjectURL(url);
    if (lives) {
      w.onmessage = async e => {
        const { shelf: name, args, k } = e.data;
        if (!name) return listen(e);
        // the error whole, with its name: Chromium's error for a full disk has no words
        try { const value: any = await (keep() as any)[name](...args); w.postMessage({ k, value }, value?.file ? [value.file.buffer] : []); } catch (err) { w.postMessage({ k, failed: String(err) || "failed" }); }
      };
      const f = await files();
      w.postMessage({ files: f }, [f.wasm.buffer as ArrayBuffer, f.lib.buffer as ArrayBuffer, f.app.buffer as ArrayBuffer]);
      return w;
    }
    w.terminate();
  } catch (e) { console.warn("No worker here; the page does the work itself.", e); }
  const s = document.createElement("script"); s.textContent = code; document.head.append(s);
  const ch = new MessageChannel(), port = ch.port1; port.onmessage = listen;
  (globalThis as any).sddServe(ch.port2, await files(), keep());
  return port;
}
