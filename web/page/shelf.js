/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** Investigations kept in this browser between visits. Everything works without it; then work is lost on reload.
 *  One store holds, for each investigation: its file under its id; "mark:id", which changes with each save, so that
 *  two tabs notice each other; and "row:id", its size and what the list says of it, so that the list needs none of
 *  the files. The first versions wrote no "row:", and the very first no "mark:". Both are still read. */
export function shelf() {
  const ask = r => new Promise((ok, no) => { r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
  let open;
  const db = () => open ??= new Promise((ok, no) => {
    if (!globalThis.indexedDB) throw new Error("no store");
    const r = indexedDB.open("sigil-due-diligence", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("investigations");
    r.onsuccess = () => { r.result.onclose = () => { open = undefined; }; ok(r.result); }; r.onerror = r.onblocked = () => no(r.error);
  }).catch(e => { open = undefined; throw e; });                    // so that the next question tries again
  const store = async mode => (await db()).transaction("investigations", mode).objectStore("investigations");
  const ended = s => { const p = new Promise((ok, no) => { const t = s.transaction; t.oncomplete = () => ok(true); t.onabort = t.onerror = () => no(t.error ?? new Error("not saved")); }); p.catch(() => {}); return p; };      // whoever waits hears of it; nobody has to
  const mark = k => "mark:" + k, row = k => "row:" + k, all = p => IDBKeyRange.bound(p, p + "\uffff");
  return {
    /** { id: { mark, size, row } }. The row counts only when it was made from this very version of the file. */
    marks: async () => {
      const s = await store("readonly"), [keys, marks, rows] = await Promise.all([ask(s.getAllKeys()), ask(s.getAll(all("mark:"))), ask(s.getAll(all("row:")))]);
      const at = (p, list) => { const names = keys.filter(k => k.startsWith(p)); return k => list[names.indexOf(p + k)]; }, m = at("mark:", marks), r = at("row:", rows), out = {};
      for (const k of keys) if (/^[a-z0-9]{12}$/.test(k)) { const now = m(k) ?? "first", of = r(k); out[k] = { mark: now, size: of?.mark === now ? of.size : 0, row: of?.mark === now ? of.row : null }; }
      return out;
    },
    one: async k => { const s = await store("readonly"), [file, m] = await Promise.all([ask(s.get(k)), ask(s.get(mark(k)))]); return file && { file: new Uint8Array(file), mark: m ?? "first" }; },
    /** Saves only over the version this tab started from. */
    put: async (k, v, from, to) => {
      const s = await store("readwrite"), old = await ask(s.get(mark(k))), there = await ask(s.getKey(k));
      if ((there === undefined ? undefined : old ?? "first") !== from) return false;
      const done = ended(s); s.put(v, k); s.put(to, mark(k)); s.put({ mark: to, size: v.length, row: null }, row(k)); return done;
    },
    /** What the list says of an investigation, unless it has changed since. */
    note: async (k, m, size, says) => { const s = await store("readwrite"); if ((await ask(s.getKey(k))) === undefined || ((await ask(s.get(mark(k)))) ?? "first") !== m) return false; const done = ended(s); s.put({ mark: m, size, row: says }, row(k)); return done; },
    drop: async k => { const s = await store("readwrite"), done = ended(s); s.delete(k); s.delete(mark(k)); s.delete(row(k)); return done; },
    /** What the browser says it has given and would give, in bytes. Many say nothing, and none is exact. */
    room: async () => { try { const e = await navigator.storage.estimate(); return e?.quota ? { usage: e.usage ?? 0, quota: e.quota } : null; } catch { return null; } },
    /** The browser never answered: ask it anew next time. */
    reset: async () => { open = undefined; },
  };
}
