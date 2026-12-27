/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// Runs the program inside the page: starts Python (Pyodide), puts the program's own files in
// place, brings back the investigations kept in this browser, and answers the screens.
// Used by worker.js, or directly by the page where workers are not available.
import { loadPyodide } from "./py/pyodide.mjs";
import { shelf } from "./shelf.js";

const here = new URL("./", import.meta.url).href;
const FOLDER = "/investigations";

/** Fetch one of the page's own files and say how far it is. A connection that drops is tried again. */
async function bring(name, size, got) {
  for (let turn = 0; ; turn++) {
    let n = 0;
    try {
      const b = await once(name, size, k => { n += k; got(k); }, turn ? "reload" : "no-cache");
      if (size && b.length !== size) throw new Error(`${name}: ${b.length} of ${size} bytes`);
      return b;
    } catch (err) {
      got(-n);
      if (turn === 3) throw Object.assign(new Error(String(err?.message ?? err)), { net: true });
      await new Promise(r => setTimeout(r, 800 * 2 ** turn));
    }
  }
}
async function once(name, size, got, cache) {
  const r = await fetch(here + name, { cache });                // "no-cache" asks whether the stored copy is still the newest; "reload" does not use it
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  if (!r.body?.getReader) { const all = new Uint8Array(await r.arrayBuffer()); got(size); return all; }
  const parts = []; let n = 0;
  for (const reader = r.body.getReader(); ;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value); n += value.length; got(value.length);
  }
  const all = new Uint8Array(n); let at = 0;
  for (const p of parts) { all.set(p, at); at += p.length; }
  return all;
}

/** Python, its library and the program, each from the page's own files. */
async function fetched(say) {
  const { parts, lock, app: program = "app.json" } = JSON.parse(new TextDecoder().decode(await bring("parts.json", 0, () => {})));
  const total = Object.values(parts).reduce((a, b) => a + b, 0); let n = 0;
  const [wasm, lib, app] = await Promise.all(["py/pyodide.asm.wasm", "py/stdlib.json", program].map(f => bring(f, parts[f], k => { n += k; say(Math.min(1, n / total)); })));
  return { wasm, lib, app, lock };
}

const CRC = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[i] = c; } return t; })();
function crc(b) { let c = 0xffffffff; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }

/** Python reads its standard library from one ZIP. The page carries it as readable text and packs it here. */
export function pack(files) {
  const enc = new TextEncoder(), parts = [], list = []; let at = 0;
  for (const [name, text] of Object.entries(files)) {
    const n = enc.encode(name), b = enc.encode(text), c = crc(b);
    const head = new DataView(new ArrayBuffer(30));
    head.setUint32(0, 0x04034b50, true); head.setUint16(4, 20, true); head.setUint16(6, 0x800, true); head.setUint16(12, 0x21, true);
    head.setUint32(14, c, true); head.setUint32(18, b.length, true); head.setUint32(22, b.length, true); head.setUint16(26, n.length, true);
    parts.push(new Uint8Array(head.buffer), n, b);
    const dir = new DataView(new ArrayBuffer(46));
    dir.setUint32(0, 0x02014b50, true); dir.setUint16(4, 20, true); dir.setUint16(6, 20, true); dir.setUint16(8, 0x800, true); dir.setUint16(14, 0x21, true);
    dir.setUint32(16, c, true); dir.setUint32(20, b.length, true); dir.setUint32(24, b.length, true); dir.setUint16(28, n.length, true); dir.setUint32(42, at, true);
    list.push(new Uint8Array(dir.buffer), n);
    at += 30 + n.length + b.length;
  }
  const size = list.reduce((a, x) => a + x.length, 0), end = new DataView(new ArrayBuffer(22)), count = list.length / 2;
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, count, true); end.setUint16(10, count, true); end.setUint32(12, size, true); end.setUint32(16, at, true);
  const all = new Uint8Array(at + size + 22); let o = 0;
  for (const p of [...parts, ...list, new Uint8Array(end.buffer)]) { all.set(p, o); o += p.length; }
  return all;
}

const ID = /^\/api\/cases\/([a-z0-9]{12})(\/|$)/, OPEN = 2;       // how many investigations stay in memory: the one in use and the one before
const within = (ms, p, reset) => { let timer; return Promise.race([p, new Promise((_, no) => { timer = setTimeout(() => { reset?.(); no(new Error("this browser does not answer")); }, ms); })]).finally(() => clearTimeout(timer)); };
const json = (status, error) => ({ status, type: "application/json", name: null, body: new TextEncoder().encode(JSON.stringify({ error, params: {} })) });

/** `own`: everything at hand, for the app that is one file. Then nothing is fetched. */
export async function serve(port, own) {
  const tell = (m, t) => port.postMessage(m, t ?? []);
  tell({ hello: true });
  let answer, py, keep = null, refresh, away, rowOf;
  const mine = new Map();              // the investigations in memory, last used last, each with its mark as this tab last read or saved it
  const unsaved = new Map();           // changed here, but the browser did not keep it: the title, and whether the person has it as a file
  const odd = new Map();               // investigations that could not be read, with their mark, so that they are not tried again at each list
  let known = {}, unread = false, asked = 0, failed = 0, room = null, said = "";
  const path = id => `${FOLDER}/${id}.sdd`, there = id => py.FS.analyzePath(path(id)).exists;
  port.onmessage = async e => {
    const { id, call, who, given } = e.data;
    if (given) { const x = unsaved.get(given); if (x) { x.given = true; news(); } return; }          // the person has it as a file now
    try { const a = await (await ready)(call, who); tell({ id, answer: a }, [a.body.buffer]); }
    catch (err) { console.error(err); tell({ id, failed: String(err?.message ?? err) }); if (answer) tell({ stopped: true }); }   // Python itself answers every fault of the program, so this one ended Python: no memory left
    if (answer) news();
  };
  const ready = (async () => {
    // Python is a WebAssembly program. Ask first whether this page may run one, so a refusal is said and not waited for.
    await WebAssembly.compile(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0]));
    const { wasm, lib, app, lock } = own?.files ?? await fetched(k => tell({ progress: k }));
    const read = b => JSON.parse(new TextDecoder().decode(b)), zip = pack(read(lib));
    tell({ progress: 1 });
    // Python's loader asks for these two by address: hand over what is already here
    const ours = globalThis.fetch;
    globalThis.fetch = (u, o) => { const s = String(u?.url ?? u);
      return s.endsWith("pyodide.asm.wasm") ? Promise.resolve(new Response(wasm, { headers: { "Content-Type": "application/wasm" } })) :
        s.endsWith("stdlib.zip") ? Promise.resolve(new Response(zip)) : ours.call(globalThis, u, o); };
    try {
      const late = new Promise((_, no) => setTimeout(() => no(new Error("Python did not start within two minutes.")), 120_000));
      py = await Promise.race([late, loadPyodide({ indexURL: here + "py/", stdLibURL: here + "py/stdlib.zip", lockFileContents: JSON.stringify(lock), packageBaseUrl: here + "py/", ...(own && { createPyodideModule: own.module }) })]);
    } finally { globalThis.fetch = ours; }
    for (const [name, text] of Object.entries(read(app))) {
      const path = "/app/" + name;
      py.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
      py.FS.writeFile(path, text);
    }
    py.FS.mkdirTree(FOLDER);
    // A browser that keeps nothing says so at once. One that is slow or fails may well hold work: then the app says that, and asks again at each call.
    try { keep = own?.shelf ?? shelf(); known = await within(PATIENCE, keep.marks(), keep.reset); }
    catch (err) { console.warn("The work kept in this browser cannot be read:", err); if (none(err)) keep = null; else { unread = true; asked = Date.now(); } }
    py.runPython(`import sys; sys.path.insert(0, "/app"); from sigil_dd import page; page.start("${FOLDER}")`);
    [answer, refresh, away, rowOf] = ["call", "refresh", "away", "row"].map(f => py.runPython("page." + f));
    if (keep && !unread) room = await keep.room();
    news(); tell({ ready: true });
    return handle;
  })();
  ready.catch(err => { console.error(err); tell({ broken: String(err?.message ?? err), net: !!err?.net }); });

  /** Tells the screens what they need for their notes on the browser's room. */
  function news() {
    const sizes = Object.fromEntries(Object.entries(known).map(([k, x]) => [k, x.size]));
    const m = { works: !!keep, unread, unsaved: [...unsaved].filter(([, x]) => !x.given).map(([id, x]) => ({ id, title: x.title })), full: !!keep && unsaved.size > 0, failed, sizes, room };
    if (JSON.stringify(m) !== said) { said = JSON.stringify(m); tell({ store: m }); }
  }

  let line = Promise.resolve(), patience = 5000;
  /** One call at a time; with a lock where the browser has them, so that two tabs do not work on one investigation at once. */
  function handle(c, who) {
    const run = async () => {
      const locks = globalThis.navigator?.locks;
      if (!keep || !locks) return work(c, who);
      // A tab that the phone has put to sleep can hold the lock for ever. After a few seconds go on without it: the marks still keep one tab from overwriting another.
      const wait = new AbortController(), timer = setTimeout(() => { patience = 300; wait.abort(); }, patience); let begun = false;
      try { return await locks.request("sigil-due-diligence", { signal: wait.signal }, () => { begun = true; clearTimeout(timer); return work(c, who); }); }
      catch (e) { if (begun) throw e; return work(c, who); }
      finally { clearTimeout(timer); }
    };
    const out = line.then(run); line = out.catch(() => {}); return out;
  }

  async function work(c, who) {
    const id = ID.exec(c.path)?.[1], list = c.method === "GET" && c.path === "/api/cases";
    if (keep) {
      await catch_up(list);
      if (id && !mine.has(id) && !there(id) && (known[id] || unread)) {
        try { if (unread || !await load(id)) return json(503, "kept_unread"); }
        catch (err) { console.warn(err); return json(503, "kept_unread"); }
      }
      if (mine.has(id)) { const m = mine.get(id); mine.delete(id); mine.set(id, m); }
      if (list) await rows();
      const no = await no_room(c, id); if (no) return no;
    }
    const body = c.bytes ?? (c.json === undefined ? null : new TextEncoder().encode(JSON.stringify(c.json)));
    const out = answer(c.method, c.path, JSON.stringify(c.query ?? {}), body, who), a = out.toJs();
    out.destroy();
    const res = { status: a[0], type: a[1], name: a[2] || null, body: new Uint8Array(a[3]) };
    if (list && keep && res.status === 200) await listed(res);
    if (res.status < 400 && (c.method !== "GET" || res.name)) return await put_away(c, res);
    return res;
  }

  /** Would what comes in now make the investigation too large for a browser, or not fit beside the rest? Then it is refused before it begins, with nothing half done. */
  async function no_room(c, id) {
    if (c.method !== "POST" || !/^\/api\/cases(\/bring-in|\/example|\/[a-z0-9]{12}\/(uploads|sources))?$/.test(c.path)) return null;
    const now = id ? there(id) ? py.FS.stat(path(id)).size : 0 : 0, more = c.bytes?.length ?? 100_000;       // an empty investigation takes almost that
    if (id && now >= STOP) return json(507, "case_full");
    room = await keep.room();
    return room && room.usage + now + more > room.quota * END ? json(507, "browser_full") : null;
  }

  /** Lets go of the investigations used longest ago, but never of what is kept nowhere else. */
  function trim(most) { let n = mine.size; for (const k of [...mine.keys()]) if (n > most && !unsaved.has(k)) { let_go(k); n--; } }
  /** Reads one investigation from the shelf into memory. */
  async function load(id, most = OPEN - 1) {
    const got = await within(LONG, keep.one(id), keep.reset);
    if (!got) return false;
    trim(most);
    py.FS.writeFile(path(id), got.file, { canOwn: true });           // the bytes themselves, not a second copy
    mine.set(id, got.mark);
    if (known[id]) known[id].size = got.file.length;
    return true;
  }
  function let_go(id) { refresh(id); try { py.FS.unlink(path(id)); } catch { /* already gone */ } mine.delete(id); }

  /** What stands on the shelf now. What another tab changed or deleted since is let go here, and read again when it is needed. */
  async function catch_up(list) {
    const before = Object.keys(known).length;
    try { known = await within(unread && (!list || Date.now() - asked < 3000) ? 1000 : PATIENCE, keep.marks(), keep.reset); }
    catch (err) { console.warn(err); unread = true; asked = Date.now(); return; }
    const first = unread; unread = false;
    for (const [k, m] of [...mine]) if (known[k]?.mark !== m && !unsaved.has(k)) let_go(k);
    if (unsaved.size && (first || Object.keys(known).length < before)) await again();
  }

  /** The list needs a few words on every investigation. They stand on the shelf beside it; those of an older version of the app are made here, one investigation at a time. */
  async function rows() {
    for (const [k, x] of Object.entries(known)) if (!x.row && !mine.has(k)) {
      if (odd.get(k)?.mark === x.mark) { x.row = odd.get(k).row; continue; }
      try { if (!await load(k, Infinity)) { delete known[k]; continue; } x.row = JSON.parse(rowOf(k)); }
      catch (err) { console.warn(err); x.row = { id: k, title: "", problem: "kept_unread" }; }
      if (x.row.problem) odd.set(k, { mark: x.mark, row: x.row });
      else if (mine.has(k)) await keep.note(k, mine.get(k), x.size, x.row).catch(() => {});
      if (mine.has(k)) let_go(k);
    }
    away(JSON.stringify(Object.fromEntries(Object.entries(known).filter(([k]) => !there(k)).map(([k, x]) => [k, x.row ?? { id: k, title: "", problem: "kept_unread" }]))));
  }
  async function listed(res) {
    const says = JSON.parse(new TextDecoder().decode(res.body));
    for (const r of says.cases) if (mine.has(r.id) && !unsaved.has(r.id) && known[r.id] && !known[r.id].row && !r.problem) await keep.note(r.id, mine.get(r.id), known[r.id].size, r).catch(() => {});
    if (unread) res.body = new TextEncoder().encode(JSON.stringify({ ...says, unread }));
  }

  /** Puts the file as it now stands on the shelf. False: another tab has saved since. */
  async function save(id) {
    // The new version stands beside the old one for a moment, so there has to be room for both. It is better not to ask for more than there is: WebKit then closes the whole store until it is restarted.
    const size = py.FS.stat(path(id)).size; room = await keep.room();
    if (room && room.usage + size > room.quota * END) throw new Error("no room left in this browser");
    const to = `${Date.now()}-${Math.random()}`, bytes = py.FS.readFile(path(id)), sent = keep.put(id, bytes, mine.get(id), to);
    sent.then(ok => { if (ok && unsaved.has(id)) mine.set(id, to); }, () => {});              // it came after all: the next save starts from it
    if (!await within(LONG + size / 1000, sent)) return false;
    mine.delete(id); mine.set(id, to); unsaved.delete(id); known[id] = { mark: to, size, row: null };
    trim(OPEN);
    return true;
  }
  /** There may be room now for what was not kept before. */
  async function again() { for (const k of [...unsaved.keys()]) if (there(k)) try { await save(k); } catch { return; } }

  /** After every change, the investigation's file as it now stands goes on the shelf. */
  async function put_away(c, res) {
    let id = ID.exec(c.path)?.[1];
    if (!id && c.path.startsWith("/api/cases")) id = JSON.parse(new TextDecoder().decode(res.body)).id;
    if (!id) return res;
    if (c.method === "DELETE") {
      if (keep && known[id]) { try { await keep.drop(id); } catch (err) { console.warn(err); mine.delete(id); return json(500, "not_deleted"); } delete known[id]; }
      mine.delete(id); unsaved.delete(id);
      if (keep) { await again(); room = await keep.room(); }
      return res;
    }
    if (!there(id)) return res;          // the guide's own example: it is made anew each time, not kept
    const before = unsaved.size;
    try {
      if (!keep || unread) throw new Error("not kept");
      if (await save(id)) { if (before) await again(); room = await keep.room(); return res; }
      if (!unsaved.has(id)) { let_go(id); return json(409, "case_locked"); }                    // another tab was faster: its version stays, and this change is refused
    } catch (err) { if (keep) console.warn(err); }
    // Not kept. The change stands in this window only: the screens say so until it is kept, or until the person has it as a file.
    unsaved.set(id, { title: title(id), given: false }); failed++;
    return res;
  }
  function title(id) { try { return JSON.parse(rowOf(id)).title; } catch { return ""; } }
  return ready;
}
/** Does this error mean that the browser keeps nothing here at all? */
const none = err => /SecurityError|no store|NotSupportedError|did not allow mutations/.test(`${err?.name} ${err?.message}`);
/** Where to stop, from what was measured in Chromium, Edge, Firefox and WebKit on 26 December 2026 (docs/TEST_RESULTS.md): Firefox and WebKit refuse a save once what is kept and the new copy together pass the browser's own limit. */
const STOP = 400_000_000, END = 0.95;
const PATIENCE = 8000, LONG = 60_000;            // for a few words, and for a whole investigation: a slow disk takes a while over a large one
