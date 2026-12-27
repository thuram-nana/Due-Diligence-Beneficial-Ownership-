/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// The one file that a double-click opens, started as it stands on the disk: its own worker, its own Python, its own
// library. Walks the guide, does the work on a file of one's own, closes, opens again and finds everything there.
//   node test/onefile.mjs [en|fr] [worker|none|silent|nostore|old]     needs dist/SIGIL-Due-Diligence.html (see build.mjs)
import { IDBFactory, IDBKeyRange, IDBObjectStore } from "fake-indexeddb";
import { JSDOM, VirtualConsole } from "jsdom";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { Worker as Thread } from "node:worker_threads";
import { root } from "./app.mjs";

const node = process, { exit } = node;
const lang = process.argv[2] ?? "en", how = process.argv[3] ?? "worker";
const html = readFileSync(join(root, "dist", "SIGIL-Due-Diligence.html"), "utf8");
const plan = JSON.parse(readFileSync(join(root, "web", "src", "guide", "plan.json"), "utf8")), stops = plan.chapters.flatMap(c => c.stops.map(s => ({ ...s, chapter: c.id })));
let bad = 0, checks = 0;
const ok = (yes, what) => { checks++; if (!yes) { bad++; console.log("NOT SO:", what); } };

// What stands in the file. The browser is told to fetch nothing, and nothing in the page asks for it.
const rules = /http-equiv="Content-Security-Policy" content="([^"]+)"/.exec(html)[1];
ok(/default-src 'none'/.test(rules) && /connect-src 'none'/.test(rules) && !/https?:|\*/.test(rules), "the rules let nothing be fetched");
const shell = html.replace(/<script type="[^"]+" id="part-[\s\S]*?<\/script>/g, "").replace(/<!--[\s\S]*?-->/, "");
ok(!/(src|href)="(?!data:)/.test(shell.replace(/<script>[\s\S]*<\/script>/, "")), "a second file is named");
ok(html.split("<script>").length === 2 && html.trim().endsWith("</html>"), "the file is whole");

/** A worker as a browser runs it: a thread of its own that knows only what a worker knows. */
const inside = `
  const { parentPort, workerData } = require("node:worker_threads"), vm = require("node:vm");
  delete globalThis.process; globalThis.self = globalThis; globalThis.WorkerGlobalScope = Object; globalThis.importScripts = () => {};
  globalThis.location = new URL("blob:null/0000"); globalThis.postMessage = (m, t) => parentPort.postMessage(m, t); globalThis.fetch = u => { parentPort.postMessage({ fetched: String(u) }); return Promise.reject(new TypeError("refused")); };
  parentPort.on("message", data => self.onmessage && self.onmessage({ data })); console.warn = console.error = console.log = () => {};
  vm.runInThisContext(workerData, { importModuleDynamically: () => { throw new Error("refused"); } });`;

function open(shelf, kept = {}, page = html) {
  const errors = [], saved = [], fetched = [], threads = [], vc = new VirtualConsole();
  vc.on("jsdomError", e => { if (!/Not implemented/.test(e.message)) errors.push(e.message + (e.detail?.stack ?? "")); }); vc.on("error", (...a) => errors.push(a.join(" ")));
  const script = /<script>([\s\S]*)<\/script>\s*<\/body>/.exec(page)[1];
  const w = new JSDOM(page.replace(/<script>[\s\S]*<\/script>\s*<\/body>/, "</body>").replace(/<style>[\s\S]*?<\/style>/, ""), { url: "https://file.invalid/", runScripts: "outside-only", pretendToBeVisual: true, virtualConsole: vc }).window, d = w.document;
  Object.assign(w, { TextDecoder, TextEncoder, Uint8Array, ArrayBuffer, Blob, Response, MessageChannel, WebAssembly, innerWidth: 1536 });
  if (how !== "old") w.DecompressionStream = DecompressionStream;
  if (how !== "nostore") { w.indexedDB = shelf; w.IDBKeyRange = IDBKeyRange; } else Object.defineProperty(w, "indexedDB", { get() { return { open() { throw new Error("SecurityError"); } }; } });
  const blobs = new Map(); let n = 0;
  w.URL.createObjectURL = b => { const u = "blob:null/" + ++n; blobs.set(u, b); return u; }; w.URL.revokeObjectURL = () => {};
  w.HTMLAnchorElement.prototype.click = function () { saved.push({ name: this.download, blob: blobs.get(this.href) }); };
  w.Worker = class {
    constructor(u) {
      if (how === "none") throw new Error("SecurityError: no worker here");
      if (how === "silent") { setTimeout(() => this.onerror?.({ preventDefault() {} }), 30); return; }
      blobs.get(u).text().then(code => {
        this.t = new Thread(inside, { eval: true, workerData: code }); threads.push(this.t);
        this.t.on("message", data => { if (data.fetched) fetched.push(data.fetched); else this.onmessage?.({ data }); }); this.t.on("error", e => { errors.push("worker: " + e.stack); this.onerror?.({ message: String(e), preventDefault() {} }); });
      });
    }
    postMessage(m, t) { this.t.postMessage(m, t?.filter(x => x instanceof ArrayBuffer)); }
    terminate() { this.t?.terminate(); }
  };
  w.fetch = u => { fetched.push(String(u)); return Promise.reject(new TypeError("refused")); };
  w.HTMLElement.prototype.scrollTo = w.HTMLElement.prototype.scrollIntoView = () => {};
  w.matchMedia = q => { const m = /min-width: (\d+)px/.exec(q); return { matches: !!m && 1536 >= +m[1], addEventListener() {}, removeEventListener() {} }; };
  for (const [k, v] of Object.entries({ lang, ...kept })) w.localStorage.setItem("sdd." + k, v);
  if (how === "none" || how === "silent") {                    // the page does the work itself: the same text, inside the page
    const add = d.head.append.bind(d.head);
    d.head.append = s => { if (s.tagName !== "SCRIPT") return add(s); const f = globalThis.fetch; globalThis.fetch = u => { fetched.push(String(u)); return Promise.reject(new TypeError("refused")); }; globalThis.location = new URL("https://file.invalid/"); Object.assign(globalThis, { window: w, document: d, addEventListener: w.addEventListener.bind(w), removeEventListener: w.removeEventListener.bind(w) }); delete globalThis.process; (0, eval)(s.textContent); w.sddServe = globalThis.sddServe; };
  }
  w.eval(script);
  const sleep = ms => new Promise(r => setTimeout(r, ms)), $ = (s, r = d) => r.querySelector(s), $$ = (s, r = d) => [...r.querySelectorAll(s)];
  const until = async (f, what, ms = 60_000) => { for (const t = Date.now(); ;) { let v; try { v = f(); } catch { v = null; } if (v) return v; if (Date.now() - t > ms) throw new Error(`waited in vain for ${what}\n${d.body.textContent.replace(/[A-Za-z0-9+/=]{200,}/g, "…").slice(0, 400)}\n${errors}`); await sleep(15); } };
  const press = async (s, r) => { const b = await until(() => { const x = typeof s === "string" ? $(s, r) : s; return x && !x.disabled ? x : null; }, "button " + s); b.dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true })); await sleep(25); return b; };
  const type = async (el, v) => { const T = { TEXTAREA: w.HTMLTextAreaElement, SELECT: w.HTMLSelectElement }[el.tagName] ?? w.HTMLInputElement; Object.getOwnPropertyDescriptor(T.prototype, "value").set.call(el, v); el.dispatchEvent(new w.Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true })); await sleep(25); };
  return { stop: () => threads.at(-1).emit("message", { stopped: true }), w, d, $, $$, sleep, until, press, type, errors, saved, fetched, close: () => threads.forEach(t => t.terminate()) };
}

/** What the person is told about the browser's room, in the order it would happen. */
async function room(shelf) {
  const T = JSON.parse(readFileSync(join(root, "sigil_dd", "i18n", lang + ".json"), "utf8")), start = k => T[k].split("{")[0].trim();
  const note = async (a, kind) => { const n = await a.until(() => a.$(`.pagenote[data-note=${kind}]`), "the note " + kind); globalThis.shown?.(a, kind); return n; }, closes = a => { const e = new a.w.Event("beforeunload", { cancelable: true }); a.w.dispatchEvent(e); return e.defaultPrevented; };
  const real = IDBObjectStore.prototype.put, rename = async (a, to) => { await a.press("[data-g='over.edit']"); await a.type(a.$("[data-g='case.title'] input"), to); await a.press("[data-g='save']"); await a.sleep(60); if (a.$("[data-g='reviewer.start']")) await a.press("[data-g='reviewer.start']"); await a.until(() => a.$(".pagehead h1")?.textContent === to, "the new title"); };
  const a = open(shelf, { tour: "done", reviewer: "Awa N." }); await a.until(() => a.$(".caserow"), "the list"); ok(!a.$(".pagenote"), "nothing is said while there is room"); ok(a.$(".private").textContent.includes(start("room.used")), "the first screen says how much the work takes: " + a.$(".private").textContent);
  await a.press(".caserow"); await a.until(() => a.$(".nextstep"), "overview"); ok(!closes(a), "closing is free while everything is kept");
  // full
  IDBObjectStore.prototype.put = function (v, k) { if (v?.length > 1000) { this.transaction.abort(); throw new DOMException("", "QuotaExceededError"); } return real.call(this, v, k); };
  await rename(a, "Mine, changed"); let n = await note(a, "unsaved"); ok(n.textContent.includes("Mine, changed") && n.getAttribute("role") === "alert", "a change that was not kept is named: " + n.textContent); ok(closes(a), "the browser asks before the window is closed");
  await a.press(".pagenote [data-g='close']"); ok(!a.$(".pagenote"), "the note can be closed"); await rename(a, "Mine, again"); n = await note(a, "unsaved"); ok(true, "and comes back with the next change that is not kept");
  const files = a.saved.length; await a.press(".pagenote [data-g='over.save_file']"); await a.until(() => a.saved.length === files + 1, "the file"); await note(a, "full"); ok(/\.sdd$/.test(a.saved.at(-1).name) && !closes(a), "its button saves the file, and then the window can be closed");
  await a.press("[data-g='top.brand']"); await a.until(() => a.$(".caserow"), "the list"); ok(/\d (MB|Mo)/.test(a.$(".caserow").textContent.replace(/\s/g, " ")), "the list gives the size of each: " + a.$(".caserow").textContent); globalThis.shown?.(a, "list");
  IDBObjectStore.prototype.put = real; await a.press(".caserow"); await a.until(() => a.$(".nextstep"), "overview"); await rename(a, "Mine"); await a.until(() => !a.$(".pagenote"), "no note once it is kept"); ok(!a.errors.length, a.errors.join("\n")); a.close();
  // nearly full, by the browser's own count
  const b = open(shelf, { tour: "done", reviewer: "Awa N." }); Object.defineProperty(b.w.navigator, "storage", { value: { estimate: async () => ({ usage: 75e6, quota: 1e8 }) } }); n = await note(b, "near"); await b.until(() => b.$(".caserow"), "the list");
  ok(n.getAttribute("role") === "status" && !closes(b), "it warns while there is still room: " + n.textContent); for (const k of ["case.save_file", "case.delete"]) ok(n.textContent.includes(T[k]), "and names the button " + T[k]); b.close();
  const z = open(shelf, { tour: "done", reviewer: "Awa N." }); Object.defineProperty(z.w.navigator, "storage", { value: { estimate: async () => ({ usage: 90e6, quota: 1e8 }) } }); n = await note(z, "last"); ok(n.getAttribute("role") === "alert" && n.textContent.includes(T["room.last"]), "the last warning is plainer: " + n.textContent);
  z.w.navigator.storage.estimate = async () => ({ usage: 96e6, quota: 1e8 }); await z.until(() => z.$("[data-g='start.new']"), "the first screen"); await z.press("[data-g='start.new']"); await z.type(z.$("[data-g='case.title'] input"), "One too many"); await z.press("[data-g='case.create']"); await z.sleep(60); if (z.$("[data-g='reviewer.start']")) await z.press("[data-g='reviewer.start']"); await z.until(() => z.$(".problem"), "the refusal"); ok(z.$(".problem").textContent.includes(start("err.browser_full")), "then nothing more is added, and it says why: " + z.$(".problem").textContent); z.close();
  // one investigation that is too large for comfort: the same one, with empty bytes at its end
  const most = +/one: ([\d_]+)/.exec(readFileSync(join(root, "web", "src", "room.ts"), "utf8"))[1].replaceAll("_", ""), db = await new Promise(y => { const r = shelf.open("sigil-due-diligence", 1); r.onsuccess = () => y(r.result); });
  const swap = async f => { const s = db.transaction("investigations", "readwrite").objectStore("investigations"), ask = r => new Promise(y => { r.onsuccess = () => y(r.result); }), k = (await ask(s.getAllKeys())).find(x => /^[a-z0-9]{12}$/.test(x)), done = new Promise(y => { s.transaction.oncomplete = y; }); s.put(f(await ask(s.get(k))), k); await done; };
  let plain; await swap(v => { plain = v; const x = new Uint8Array(most + 5e6); x.set(v); return x; });
  const c = open(shelf, { tour: "done", reviewer: "Awa N." }); await c.press(".caserow"); n = await note(c, "big"); ok(n.getAttribute("role") === "status" && /\d (MB|Mo)/.test(n.textContent.replace(/\s/g, " ")), "a large investigation is named as such when it is open: " + n.textContent);
  await c.press("[data-g='top.brand']"); await c.until(() => c.$(".caserow"), "the list"); ok(!c.$(".pagenote[data-note=big]"), "and only then"); ok(!c.errors.length, c.errors.join("\n")); c.close(); await swap(() => plain);
  // much work, by the sizes noted beside it, in a browser that gives plenty
  const sized = async n => { const s = db.transaction("investigations", "readwrite").objectStore("investigations"), ask = r => new Promise(y => { r.onsuccess = () => y(r.result); }), k = (await ask(s.getAllKeys())).find(x => x.startsWith("row:")), v = await ask(s.get(k)), done = new Promise(y => { s.transaction.oncomplete = y; }); s.put({ ...v, size: n }, k); await done; };
  for (const [n, kind] of [[499e6, ""], [5e8, "near"], [8e8, "last"]]) { await sized(n); const g = open(shelf, { tour: "done", reviewer: "Awa N." }); Object.defineProperty(g.w.navigator, "storage", { value: { estimate: async () => ({ usage: n, quota: 1e10 }) } }); await g.until(() => g.$(".caserow"), "the list"); const x = g.$(".pagenote"); ok((x?.dataset.note ?? "") === kind && (!kind || x.textContent.includes(start("room.much"))), `at ${n / 1e6} MB: ${x?.textContent}`); g.close(); }
  await sized(3e5);
  // the program runs out of memory
  const e = open(shelf, { tour: "done", reviewer: "Awa N." }); await e.until(() => e.$(".caserow"), "the list"); e.stop(); await e.until(() => e.$(".boot .problem"), "the words"); ok(e.$(".boot .problem").textContent.includes(start("room.stopped")), "it says that the work is still there: " + e.$(".boot .problem").textContent); globalThis.shown?.(e, "stopped");
  await e.press("[data-g='retry']"); await e.until(() => e.$(".caserow"), "the list after starting again"); ok(e.$(".caserow b").textContent === "Mine", "and it starts again with everything"); ok(!e.errors.length, e.errors.join("\n")); e.close(); db.close();
}

try {
  if (how === "update") {                                    // node test/onefile.mjs en update OLD.html: work of an earlier version of the file, opened in this one
    const shelf = new IDBFactory(), a = open(shelf, { tour: "done" }, readFileSync(node.argv[4], "utf8"));
    await a.press("[data-g='start.demo']"); await a.until(() => a.$(".detail .compare"), "the example in the old version"); a.$("[data-g='d.supported'] input").click(); await a.sleep(40); await a.press("[data-g='d.quick']"); await a.press("[data-g='d.save']"); await a.type(await a.until(() => a.$("[data-g='reviewer.name'] input"), "the name"), "Awa N."); await a.press("[data-g='reviewer.start']"); await a.sleep(400);
    for (const title of ["First of mine", "Second of mine"]) { await a.press("[data-g='top.brand']"); await a.press("[data-g='start.new']"); await a.type(a.$("[data-g='case.title'] input"), title); await a.press("[data-g='case.create']"); await a.until(() => a.$(".nofile"), "its first screen"); }
    await a.press("[data-g='top.brand']"); await a.until(() => a.$$(".caserow").length === 3, "three in the old version"); const were = a.$$(".caserow").map(x => x.textContent); a.close();
    const b = open(shelf, { tour: "done", reviewer: "Awa N." }); await b.until(() => b.$$(".caserow").length === 3, "three in this version"); ok(b.$$(".caserow").map(x => x.textContent).join("|") === were.join("|"), "the list is the same: " + b.$$(".caserow").map(x => x.textContent)); ok(!b.$(".pagenote"), "nothing is said to be wrong");
    for (const n of [0, 1, 2]) { await b.press("[data-g='top.brand']"); await b.until(() => b.$$(".caserow").length === 3, "the list"); const title = b.$$(".caserow b")[n].firstChild.textContent; await b.press(b.$$(".caserow")[n]); await b.until(() => b.$(".pagehead h1")?.textContent === title, title);
      await b.press("[data-g='side.history']"); await b.press("[data-g='h.verify']"); await b.until(() => b.$(".checked.good"), "its history holds"); ok(true, title + ": opens, and its history is unchanged"); }
    ok(!b.errors.length, b.errors.join("\n")); b.close();
    const c = open(shelf, { tour: "done" }, readFileSync(node.argv[4], "utf8")); await c.until(() => c.$$(".caserow").length === 3, "three in the old version again"); ok(!c.$(".pagenote"), "and the old version still opens what this one has touched"); c.close(); throw null;
  }
  const shelf = new IDBFactory(), t0 = Date.now(), a = open(shelf);
  if (how === "old") { await a.until(() => a.$(".problem"), "the words for an old browser"); ok(/recent Chrome|version récente/.test(a.$(".problem").textContent), "it says what to do"); throw null; }
  await a.until(() => a.$("[data-a~=welcome]"), "the welcome"); console.log(`started in ${Date.now() - t0} ms (${how})`);
  await a.press("[data-a~=welcome] [data-g='tour.begin']");
  for (const [i, s] of stops.entries()) {
    const id = `${s.chapter}.${s.id}`, c = await a.until(() => { const c = a.$(`.tour[data-stop='${id}']`); return c && c.dataset.found !== "wait" && a.$(".say", c) ? c : null; }, id);
    ok(c.dataset.found === (s.at ? "yes" : "none"), `step ${i + 1} ${id} does not find its part of the screen`);
    ok(!!a.$(".pagenote") === (how === "nostore"), `step ${i + 1}: a word on what the browser keeps`);
    if (i < stops.length - 1) await a.press("[data-next]", c);
  }
  await a.press("[data-next]", a.$(".tour"));
  ok(!a.$(".caselist"), "the guide leaves nothing behind");
  ok(a.$("[data-g='top.theme']") && a.$(".private"), "a button for dark, and a word on where the work is kept");
  // An investigation of one's own, with a file from the disk
  await a.press("[data-g='start.new']"); await a.type(a.$("[data-g='case.title'] input"), "Mine"); await a.press("[data-g='case.create']");
  await a.type(await a.until(() => a.$("[data-g='reviewer.name'] input"), "the name"), "Awa N."); await a.press("[data-g='reviewer.start']");
  for (const [f, once] of [["novaria-companies.csv", 0], ["novaria-officers-and-shareholders.csv", 1]]) {
    await a.press("[data-g='src.add']"); const box = await a.until(() => a.$("input[type=file]"), "the file box"), body = readFileSync(join(root, "sigil_dd", "demo", f));
    Object.defineProperty(box, "files", { value: [{ name: f, arrayBuffer: async () => new Uint8Array(body).buffer }], configurable: true }); box.dispatchEvent(new a.w.Event("change", { bubbles: true }));
    await a.until(() => a.$("[data-g='src.once']"), "the question"); for (const q of a.$$("[data-g='src.once']")) { a.$$("input", q)[once].click(); await a.sleep(40); }
    await a.press("[data-g='src.add_it']"); await a.until(() => a.$$(".sources > li").length === once + 1, "the source");
  }
  await a.press("[data-g='side.matches']"); await a.press("[data-g='run.start']"); await a.until(() => a.$(".matchlist li"), "matches"); await a.press("[data-g='list.open']");
  await a.until(() => a.$(".compare"), "a match"); a.$("[data-g='d.supported'] input").click(); await a.sleep(40); await a.press("[data-g='d.quick']"); const m = a.$(".steps code").textContent; await a.press("[data-g='d.save']"); await a.until(() => a.$(".steps code")?.textContent !== m, "the next match");
  await a.press("[data-g='side.map']"); await a.until(() => a.$("svg.map"), "the map");
  await a.press("[data-g='side.report']"); await a.until(() => a.$(".sheet")?.shadowRoot?.querySelector(".report"), "the report"); ok(a.$(".sheet").shadowRoot.querySelector("style").textContent.length > 1000, "the report has its look");
  await a.press("[data-g='rv.report']"); await a.until(() => a.saved.length === 1, "the saved report"); ok(/\.html$/.test(a.saved[0].name) && (await a.saved[0].blob.text()).includes("Mine"), "the report is saved: " + a.saved[0].name);
  await a.press("[data-g='side.overview']"); await a.press("[data-g='over.save_file']"); await a.until(() => a.saved.length === 2, "the saved investigation"); ok(/\.sdd$/.test(a.saved[1].name) && (await a.saved[1].blob.slice(0, 15).text()) === "SQLite format 3", "the investigation is saved: " + a.saved[1].name);
  ok(!!a.$(".pagenote") === (how === "nostore"), "it says when the browser keeps nothing");
  ok(!a.fetched.length, "something was asked for: " + a.fetched); ok(!a.errors.length, a.errors.join("\n")); a.close();
  if (how === "worker") await room(shelf);
  if (how === "worker") {                                    // closed, and opened again the next day
    const b = open(shelf, { tour: "done" }); await b.until(() => b.$(".caserow"), "the list after opening the file again");
    ok(b.$(".caserow b").textContent === "Mine" && b.$$(".caserow").length === 1 && !b.$("[data-a~=welcome]"), "the investigation is still there, and no welcome");
    await b.press(".caserow"); await b.until(() => b.$(".nextstep"), "overview"); ok(/1\b/.test(b.$(".progress p").textContent), "with its decision"); ok(!b.errors.length, b.errors.join("\n")); b.close();
  }
} catch (e) { if (e) { bad++; console.log("STOPPED:", e.message); } }
console.log(bad ? `${bad} of ${checks} checks did not hold` : `The one file holds (${lang}, ${how}): ${checks} checks`);
exit.call(node, bad ? 1 : 0);
