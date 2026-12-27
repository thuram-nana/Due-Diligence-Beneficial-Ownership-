/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// What the browser keeps, and what is said when it can't: the real program in Python, over a store that can be made
// full, slow or broken.   node test/keep.mjs [case ...]      Needs the built page in ../dist/page.
import "fake-indexeddb/auto";
import { readFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const page = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "dist", "page");
const disk = globalThis.fetch; globalThis.fetch = async (u, o) => String(u?.url ?? u).startsWith("file:") ? new Response(await readFile(fileURLToPath(String(u?.url ?? u))), { headers: { "Content-Type": String(u).endsWith(".wasm") ? "application/wasm" : "text/plain" } }) : disk(u, o);
const quiet = console.warn; console.warn = () => {}; const { exit } = process, node = process;
globalThis.self = globalThis; globalThis.WorkerGlobalScope = Object; globalThis.location = new URL("https://file.invalid/"); process.browser = true;      // Python for the browser then starts as in a browser
const { serve } = await import(join(page, "runtime.js")), { shelf } = await import(join(page, "shelf.js"));

let checks = 0, bad = 0; const ok = (what, x, more = "") => { checks++; if (!x) { bad++; console.log("BAD ", now, what, more); } };
let now = "", tabs = [];
const text = b => JSON.parse(new TextDecoder().decode(b));

/** One window of the app. `own.shelf` may stand between it and the store. */
async function open(wrap) {
  const said = [], waits = new Map(); let n = 0;
  const port = { postMessage(m) { if (m.id) { const w = waits.get(m.id); waits.delete(m.id); m.answer ? w.ok(m.answer) : w.no(new Error(m.failed)); } else { said.push(m); if (m.ready) up(); } } }; let up; const ready = new Promise(r => { up = r; });
  const real = shelf(), reads = []; const kept = { ...real, one: k => { reads.push(k); return real.one(k); } };
  const file = async f => new Uint8Array(await readFile(join(page, f)));
  const files = { wasm: await file("py/pyodide.asm.wasm"), lib: await file("py/stdlib.json"), app: await file("app.json"), lock: JSON.parse(await readFile(join(page, "parts.json"), "utf8")).lock };
  serve(port, { files, module: (await import(join(page, "py", "pyodide.asm.mjs"))).default, shelf: wrap ? wrap(kept) : kept });
  await ready;
  const call = (method, path, o = {}) => new Promise((ok, no) => { waits.set(++n, { ok, no }); port.onmessage({ data: { id: n, who: "Awa N.", call: { method, path: "/api" + path, ...o } } }); });
  const ask = async (method, path, json, o) => { const r = await call(method, path, { json, ...o }); return { status: r.status, ...(r.type.startsWith("application/json") ? text(r.body) : { bytes: r.body }) }; };
  const tab = { said, reads, ask, call, given: id => port.onmessage({ data: { given: id } }), store: () => said.findLast(m => m.store).store };
  tabs.push(tab); return tab;
}
const clear = async () => { const s = shelf(); for (const k of Object.keys(await s.marks())) await s.drop(k); };
const raw = async f => { const db = await new Promise((y, n) => { const r = indexedDB.open("sigil-due-diligence", 1); r.onupgradeneeded = () => r.result.createObjectStore("investigations"); r.onsuccess = () => y(r.result); r.onerror = n; }), tx = db.transaction("investigations", "readwrite"), s = tx.objectStore("investigations"); f(s); await new Promise((y, n) => { tx.oncomplete = y; tx.onabort = n; }); db.close(); };
const all = async () => { const out = {}; await raw(s => { s.openCursor().onsuccess = e => { const c = e.target.result; if (c) { out[c.key] = c.value; c.continue(); } }; }); return out; };
const make = async (a, title) => (await a.ask("POST", "/cases", { title })).id;
const edit = (a, id, title) => a.ask("PUT", `/cases/${id}`, { title });
/** A browser with room for so many bytes. */
const room = () => { const r = { left: Infinity }; r.wrap = s => ({ ...s, put: async (k, v, ...x) => { if (v.length > r.left) throw new DOMException("", "QuotaExceededError"); return s.put(k, v, ...x); } }); return r; };
/** Browsers with a limit, as they were measured. All refuse a save when what is kept and the new copy together pass it. WebKit then refuses everything and cannot be opened again until it is restarted. Chromium says nothing useful beforehand. */
const limited = (engine, quota) => { const r = { refused: 0, locked: false, quota }, no = () => { r.refused++; if (engine === "webkit") r.locked = true; return new DOMException(engine === "chromium" ? "" : "not enough space for domain", "QuotaExceededError"); };
  const usage = async s => Object.values(await s.marks()).reduce((a, x) => a + x.size, 0);
  r.wrap = s => ({ ...s, marks: async () => { if (r.locked && r.reloaded) throw new DOMException("Failed to OpenBackingStore in database because not enough space for domain", "QuotaExceededError"); return s.marks(); },
    put: async (k, v, ...x) => { if (r.locked || await usage(s) + v.length > r.quota) throw no(); return s.put(k, v, ...x); }, drop: async k => { if (r.locked) throw no(); return s.drop(k); },
    room: async () => r.locked ? { usage: 5242880, quota: 5242880 } : { usage: await usage(s), quota: engine === "chromium" ? 1e10 : r.quota } }); return r; };

const CASES = {
  async "work of earlier versions"() {
    const a = await open(), ids = []; for (let i = 0; i < 5; i++) ids.push(await make(a, "Old " + i)); const ex = (await a.ask("POST", "/cases/example", { lang: "fr" })).id; ids.push(ex);
    const before = (await a.ask("GET", "/cases")).cases;
    await raw(s => { for (const id of ids) s.delete("row:" + id); s.delete("mark:" + ids[0]); s.delete("mark:" + ids[1]); });      // as the first two versions of the page left it
    const b = await open(), after = await b.ask("GET", "/cases");
    ok("the list is the same", JSON.stringify(after.cases) === JSON.stringify(before), "\n" + before.map(x => x.title + " " + x.changed + JSON.stringify(x).length).join() + "\n" + after.cases.map(x => x.title + " " + x.changed + JSON.stringify(x).length).join()); ok("nothing is said to be missing", !after.unread && b.store().works && !b.store().unsaved.length);
    ok("every file was read once", b.reads.length === 6, b.reads.length); await b.ask("GET", "/cases"); ok("and not again", b.reads.length === 6, b.reads.length);
    ok("their sizes are known", Object.values(b.store().sizes).every(x => x > 50_000) && Object.keys(b.store().sizes).length === 6, JSON.stringify(b.store().sizes));
    ok("the oldest kind opens and is kept", (await edit(b, ids[0], "New name")).status === 200 && !b.store().unsaved.length);
    const v = await b.ask("GET", `/cases/${ex}/verify`); ok("the history of the example holds", v.ok, JSON.stringify(v).slice(0, 200));
    const c = await open(), l = (await c.ask("GET", "/cases")).cases; ok("the next day the list reads only what changed since", l.length === 6 && l.some(x => x.title === "New name") && c.reads.length <= 1, c.reads.length);
  },
  async "many investigations"() {
    const a = await open(), ids = []; let short = 0; for (let i = 0; i < 30; i++) { ids.push(await make(a, "Case " + i)); const l = (await a.ask("GET", "/cases")).cases; if (l.length !== i + 1 || l.some(x => !x.title)) short++; if (i % 3 === 0) await raw(s => { for (const id of ids) s.delete("row:" + id); }); }
    ok("the list is whole after each new one, whatever stands in memory", !short, short); await a.ask("GET", "/cases");
    const b = await open(), l = await b.ask("GET", "/cases"); ok("all are listed", l.cases.length === 30); ok("few are read", b.reads.length <= 28, b.reads.length);
    const c = await open(); await c.ask("GET", "/cases"); ok("the second time none is", c.reads.length === 0, c.reads.length);
    for (const id of ids) { const r = await c.ask("GET", "/cases/" + id); if (r.case?.title !== "Case " + ids.indexOf(id)) ok("each opens", false, JSON.stringify(r)); }
    for (const id of ids.slice(0, 6)) await edit(c, id, "Changed"); ok("each is kept after others came in between", (await (await open()).ask("GET", "/cases")).cases.filter(x => x.title === "Changed").length === 6);
    const { head } = await c.ask("GET", `/cases/${ids[3]}/verify`); ok("a history survives going out of memory and back", !!head);
  },
  async "no room left"() {
    const r = room(), a = await open(r.wrap), big = await make(a, "Big"), old = await make(a, "Old"), other = await make(a, "Other");
    for (const x of [old, other, old]) await a.ask("GET", "/cases/" + x);
    r.left = 1000; ok("the change itself works", (await edit(a, big, "Big, changed")).status === 200);
    ok("it is said at once, by name", a.store().unsaved.length === 1 && a.store().unsaved[0].title === "Big, changed" && a.store().full, JSON.stringify(a.store()));
    const f = a.store().failed; await edit(a, big, "Big, changed again"); ok("and again at the next one", a.store().failed === f + 1);
    ok("what was kept before is still whole", (await (await open()).ask("GET", "/cases/" + big)).case.title === "Big");
    r.left = -1; await edit(a, other, "Other, changed"); ok("both are named", a.store().unsaved.length === 2);
    for (const x of [old, other, old]) await a.ask("GET", "/cases/" + x); await a.ask("GET", "/cases"); ok("what is not kept never leaves the memory", (await a.ask("GET", "/cases/" + big)).case.title === "Big, changed again");
    const l = (await a.ask("GET", "/cases")).cases; ok("and stands in the list as it is", l.length === 3 && l.some(x => x.title === "Big, changed again") && l.some(x => x.title === "Other, changed"));
    a.given(other); ok("a file in the person's hands counts", a.store().unsaved.length === 1 && a.store().unsaved[0].id === big && a.store().full);
    await edit(a, other, "Other, changed twice"); ok("until the next change", a.store().unsaved.length === 2);
    r.left = Infinity; ok("deleting makes room", (await a.ask("DELETE", "/cases/" + old, undefined, { query: { title: "Old" } })).status === 200 && !a.store().unsaved.length && !a.store().full, JSON.stringify(a.store()));
    const b = await open(), m = (await b.ask("GET", "/cases")).cases.map(x => x.title).sort(); ok("and then all of it is kept", m.join() === "Big, changed again,Other, changed twice", m.join());
  },
  async "room for the small one only"() {
    const r = room(), a = await open(r.wrap), big = (await a.ask("POST", "/cases/example", {})).id, small = await make(a, "Small"); r.left = 200_000;
    await edit(a, big, "Example, changed"); await edit(a, small, "Small, changed"); ok("keeping the small one does not hide that the big one is not kept", a.store().unsaved.length === 1 && a.store().unsaved[0].id === big, JSON.stringify(a.store().unsaved));
    const b = await open(); ok("the small one is kept", (await b.ask("GET", "/cases/" + small)).case.title === "Small, changed");
    r.left = Infinity; await edit(a, small, "Small, once more"); ok("the next change takes the big one along", !a.store().unsaved.length); ok("it is kept", (await b.ask("GET", "/cases/" + big)).case.title === "Example, changed");
  },
  async "a new one that never fitted"() {
    const r = room(), a = await open(r.wrap); r.left = 10; const id = await make(a, "New"); ok("it can be used", (await a.ask("GET", "/cases/" + id)).case.title === "New"); ok("it is in the list", (await a.ask("GET", "/cases")).cases.length === 1); ok("and said not to be kept", a.store().unsaved[0].title === "New");
    const f = await a.call("GET", `/cases/${id}/file`, {}); ok("it can be saved as a file", new TextDecoder().decode(f.body.slice(0, 15)) === "SQLite format 3"); r.left = Infinity; await edit(a, id, "New, kept"); ok("later it is kept", (await (await open()).ask("GET", "/cases")).cases[0].title === "New, kept");
  },
  async "a full browser, as each engine is"() {
    for (const engine of ["webkit", "firefox", "chromium"]) {
      now = engine + ":"; await clear(); const r = limited(engine, 1_000_000), a = await open(r.wrap), ids = []; let res;
      for (let i = 0; i < 30; i++) { res = await a.ask("POST", "/cases", { title: "Case " + i }); if (res.error || a.store().unsaved.length) break; ids.push(res.id); }
      const n = ids.length; ok("it takes a good number first", n >= 5, n);
      if (engine === "chromium") ok("the one that no longer fits is said not to be kept", r.refused >= 1 && a.store().unsaved.length === 1 && !res.error, JSON.stringify(res)); else ok("it stops before the browser has to refuse", r.refused === 0 && res.error === "browser_full" && !a.store().unsaved.length, JSON.stringify([r.refused, res]));
      const l = (await a.ask("GET", "/cases")).cases; ok("the list is whole", l.length === n + (engine === "chromium" ? 1 : 0), l.length);
      await edit(a, ids[0], "Changed when full"); ok("a change with no room for its copy is named", a.store().unsaved.some(x => x.title === "Changed when full") && (engine === "chromium" || r.refused === 0), JSON.stringify([r.refused, a.store()]));
      const f = await a.call("GET", `/cases/${ids[0]}/file`, {}); ok("and can be saved as a file", f.status === 200 && new TextDecoder().decode(f.body.slice(0, 15)) === "SQLite format 3", f.status);
      const d = await a.ask("DELETE", "/cases/" + ids[1], undefined, { query: { title: "Case 1" } }), e = await a.ask("DELETE", "/cases/" + ids[2], undefined, { query: { title: "Case 2" } }); ok("deleting works, and makes room for what was not kept", d.status === 200 && e.status === 200 && !a.store().unsaved.length, JSON.stringify([d, e, a.store()]));
      r.reloaded = true; const b = await open(r.wrap), m = await b.ask("GET", "/cases"); ok("the next day all of it is there", !m.unread && m.cases.some(x => x.title === "Changed when full") && m.cases.length === l.length - 2, JSON.stringify(m).slice(0, 300));
    }
    now = "webkit, closed by another page:"; await clear(); const r = limited("webkit", 1_000_000), a = await open(r.wrap), id = await make(a, "Still there"); r.locked = true;
    ok("a delete that the browser refuses says so", (await a.ask("DELETE", "/cases/" + id, undefined, { query: { title: "Still there" } })).error === "not_deleted"); await edit(a, id, "Changed"); ok("a change is said not to be kept", a.store().unsaved.length === 1);
    r.reloaded = true; const b = await open(r.wrap); ok("after a reload the list says that the work is still there", (await b.ask("GET", "/cases")).unread === true && b.store().works); r.locked = false; ok("after a restart it is", (await b.ask("GET", "/cases")).cases[0].title === "Still there");
  },
  async "one investigation too large to add to"() {
    const a = await open(), id = await make(a, "Large"), big = new Uint8Array(400_000_001), s = shelf(), f = (await s.one(id)); big.set(f.file); await s.put(id, big, f.mark, "m2");
    const u = await a.ask("POST", `/cases/${id}/uploads`, undefined, { bytes: new TextEncoder().encode("name\nA B\n"), query: { name: "a.csv" } }); ok("a new list is refused, in words", u.status === 507 && u.error === "case_full", JSON.stringify(u)); ok("it still opens and changes", (await edit(a, id, "Large, changed")).status === 200 && !a.store().unsaved.length);
    const o = await make(a, "Another"); ok("another investigation takes it", (await a.ask("POST", `/cases/${o}/uploads`, undefined, { bytes: new TextEncoder().encode("name\nA B\n"), query: { name: "a.csv" } })).status === 200);
  },
  async "a browser that is slow to answer"() {
    const z = await open(), id = await make(z, "Here all along"); let slow = true;
    const a = await open(s => ({ ...s, marks: () => slow ? new Promise(() => {}) : s.marks() })), l = await a.ask("GET", "/cases");
    ok("an empty list is never shown as if it were all", l.unread === true && !l.cases.length && a.store().unread, JSON.stringify(l)); ok("opening it by its address says that it is still there", (await a.ask("GET", "/cases/" + id)).error === "kept_unread");
    const n = await make(a, "Meanwhile"); ok("new work can be done, and is said not to be kept", a.store().unsaved[0].title === "Meanwhile"); ok("and is listed", (await a.ask("GET", "/cases")).cases.length === 1);
    slow = false; const m = await a.ask("GET", "/cases"); ok("when the browser answers, everything is there", !m.unread && m.cases.length === 2 && !a.store().unread && !a.store().unsaved.length, JSON.stringify([m, a.store()]));
    ok("and kept", (await z.ask("GET", "/cases")).cases.length === 2 && (await z.ask("GET", "/cases/" + n)).case.title === "Meanwhile");
  },
  async "a store that fails to open"() {
    const z = await open(); await make(z, "Behind the fault"); let broken = true;
    const a = await open(s => ({ ...s, marks: async () => { if (broken) throw new DOMException("Internal error opening backing store for indexedDB.open.", "UnknownError"); return s.marks(); } }));
    ok("it says that the work is still there", (await a.ask("GET", "/cases")).unread && a.store().works); broken = false; ok("and finds it on the next try", (await a.ask("GET", "/cases")).cases[0].title === "Behind the fault");
    const b = await open(s => ({ ...s, marks: async () => { throw new Error("SecurityError: The operation is insecure."); } })); ok("a browser that keeps nothing says that instead", !b.store().works && !(await b.ask("GET", "/cases")).unread); await make(b, "Lost"); ok("and names what would be lost", b.store().unsaved[0].title === "Lost" && !b.store().full);
  },
  async "one investigation that cannot be read"() {
    const z = await open(), good = await make(z, "Good"), odd = await make(z, "Odd"); let broken = true; await raw(s => { s.delete("row:" + odd); s.delete("row:" + good); });
    const a = await open(s => ({ ...s, one: async k => { if (broken && k === odd) throw new DOMException("could not be read", "NotReadableError"); return s.one(k); } })), l = (await a.ask("GET", "/cases")).cases;
    ok("the others are listed, and it is shown as still there", l.length === 2 && l.find(x => x.id === odd).problem === "kept_unread" && l.find(x => x.id === good).title === "Good", JSON.stringify(l)); ok("opening it says why", (await a.ask("GET", "/cases/" + odd)).error === "kept_unread");
    ok("it is not touched", (await z.ask("GET", "/cases/" + odd)).case.title === "Odd"); broken = false; ok("later it opens", (await a.ask("GET", "/cases/" + odd)).case.title === "Odd"); await a.ask("GET", "/cases"); const c = await open(); ok("and is listed by name", (await c.ask("GET", "/cases")).cases.some(x => x.title === "Odd"));
    await raw(s => { s.put(new TextEncoder().encode("not an investigation"), good); s.put("x1", "mark:" + good); }); const d = await open(), m = (await d.ask("GET", "/cases")).cases; ok("a damaged one is marked, the others work", m.length === 2 && m.find(x => x.id === good).problem, JSON.stringify(m));
  },
  async "two windows"() {
    const a = await open(), b = await open(), id = await make(a, "Shared"); ok("the other window sees it", (await b.ask("GET", "/cases")).cases[0]?.title === "Shared"); await b.ask("GET", "/cases/" + id);
    await edit(a, id, "From a"); ok("and what changes in it", (await b.ask("GET", "/cases/" + id)).case.title === "From a" && (await b.ask("GET", "/cases")).cases[0].title === "From a");
    const two = await Promise.all([edit(a, id, "At once a"), edit(b, id, "At once b")]), won = two.filter(x => x.status === 200).length; ok("both at once: none is lost without a word", won === 2 || two.some(x => x.error === "case_locked"), JSON.stringify(two));
    const t = (await a.ask("GET", "/cases/" + id)).case.title; ok("both show the same afterwards", t === (await b.ask("GET", "/cases/" + id)).case.title && /^At once/.test(t));
    await b.ask("DELETE", "/cases/" + id, undefined, { query: { title: t } }); ok("deleted in one, gone in the other", (await a.ask("GET", "/cases")).cases.length === 0 && (await a.ask("GET", "/cases/" + id)).status === 404); ok("nothing of it stays behind", !Object.keys(await all()).length, Object.keys(await all()).join());
  },
  async "a delete that fails"() {
    const a = await open(s => ({ ...s, drop: async () => { throw new DOMException("no", "UnknownError"); } })), id = await make(a, "Stays"); const r = await a.ask("DELETE", "/cases/" + id, undefined, { query: { title: "Stays" } }); ok("it says so", r.status === 500 && r.error === "not_deleted"); ok("and the investigation is still there", (await a.ask("GET", "/cases")).cases[0]?.title === "Stays" && (await a.ask("GET", "/cases/" + id)).case?.title === "Stays");
  },
  async "the guide"() {
    const a = await open(), g = await a.ask("POST", "/guide", { lang: "en" }); await a.ask("GET", "/cases/" + g.id); ok("its example is neither kept nor said to be lost", !a.store().unsaved.length && !Object.keys(a.store().sizes).length && !Object.keys(await all()).length);
  },
};
for (const [name, run] of Object.entries(CASES)) if (process.argv.length < 3 || process.argv.slice(2).some(x => name.includes(x))) {
  now = name + ":"; try { await clear(); await run(); } catch (e) { bad++; console.log("STOPPED", now, e.stack); }
}
console.warn = quiet;
console.log(bad ? `${bad} of ${checks} checks did not hold` : `What the browser keeps holds: ${checks} checks`); exit.call(node, bad ? 1 : 0);
