/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// Opens the built app in jsdom, against the real program on this computer. No browser is needed: nothing is drawn,
// but every screen, every button and every answer of the program is the real one.   Needs: npm ci, and Python 3.10 or newer.
import { JSDOM, VirtualConsole } from "jsdom";
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const built = join(root, "sigil_dd", "static");

export async function server() {
  const p = spawn(process.env.PYTHON ?? "python3", ["-u", "-m", "sigil_dd", "--no-browser", "--folder", mkdtempSync(join(tmpdir(), "sdd-test-")), "--port", "8860"], { cwd: root });
  let out = ""; p.stderr.on("data", d => process.stderr.write("[program] " + d));
  const link = await new Promise((ok, no) => { p.stdout.on("data", d => { out += d; const m = /http:\S+/.exec(out); if (m) ok(m[0]); }); p.on("exit", no); });
  const r = await fetch(link, { redirect: "manual" });
  return { stop: () => p.kill(), base: new URL(link).origin, cookie: r.headers.get("set-cookie").split(";")[0] };
}

export async function open(srv, { lang = "en", width = 1536, kept = {}, hash = "" } = {}) {
  const errors = [], calls = [], vc = new VirtualConsole();
  vc.on("jsdomError", e => { if (!/Not implemented/.test(e.message)) errors.push(e.message + (e.detail?.stack ?? "")); }); vc.on("error", (...a) => errors.push(a.join(" ")));
  const html = readFileSync(join(built, "index.html"), "utf8").replace(/<script.*?<\/script>/, "").replace(/<link rel="stylesheet".*?>/, "");
  const w = new JSDOM(html, { url: srv.base + "/" + hash, runScripts: "outside-only", pretendToBeVisual: true, virtualConsole: vc }).window, d = w.document;
  w.fetch = async (path, o = {}) => {
    const body = o.body && typeof o.body !== "string" ? Buffer.from(await o.body.arrayBuffer()) : o.body;
    const r = await fetch(srv.base + path, { method: o.method, headers: { ...o.headers, cookie: srv.cookie, origin: srv.base }, body }); calls.push([o.method, path, r.status]); return r; };
  Object.assign(w, { Blob, TextDecoder, TextEncoder, Uint8Array, innerWidth: width });
  w.URL.createObjectURL = () => "blob:x"; w.URL.revokeObjectURL = () => {}; w.HTMLAnchorElement.prototype.click = () => {};
  w.HTMLElement.prototype.scrollTo = () => {}; w.HTMLElement.prototype.scrollIntoView = () => {};
  w.matchMedia = q => { const m = /min-width: (\d+)px/.exec(q); return { matches: !!m && width >= +m[1], addEventListener() {}, removeEventListener() {} }; };
  for (const [k, v] of Object.entries({ lang, ...kept })) w.localStorage.setItem("sdd." + k, v);
  w.eval(readFileSync(join(built, "app.js"), "utf8"));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, what, ms = 20_000) => { for (const t = Date.now(); ;) { let v; try { v = f(); } catch { v = null; } if (v) return v; if (Date.now() - t > ms) throw new Error(`waited in vain for ${what}\n${d.body.textContent.slice(0, 500)}`); await sleep(15); } };
  const $ = (s, r = d) => r.querySelector(s), $$ = (s, r = d) => [...r.querySelectorAll(s)];
  const press = async (s, r) => { const b = await until(() => { const x = typeof s === "string" ? $(s, r) : s; return x && !x.disabled ? x : null; }, "button " + s); b.dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true })); await sleep(25); return b; };
  const type = async (el, v) => { const T = { TEXTAREA: w.HTMLTextAreaElement, SELECT: w.HTMLSelectElement }[el.tagName] ?? w.HTMLInputElement; Object.getOwnPropertyDescriptor(T.prototype, "value").set.call(el, v); el.dispatchEvent(new w.Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true })); await sleep(25); };
  const key = async k => { (d.activeElement ?? d.body).dispatchEvent(new w.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true })); await sleep(25); };
  return { w, d, $, $$, errors, calls, sleep, until, press, type, key };
}
