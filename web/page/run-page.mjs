/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// Runs the matching inside the built page's own Python, without a browser:
//   node web/page/run-page.mjs dist/page register.csv list.csv
// The first file is a source nobody described ("I don't know"), the second lists each person once.
// Prints one line of JSON: the engine the page holds, the run's summary, and the fingerprint of its result.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const root = resolve(process.argv[2]), files = process.argv.slice(3), exit = process.exit.bind(process), print = s => process.stdout.write(s + "\n");
const kinds = { ".wasm": "application/wasm", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json" };
const server = createServer(async (q, r) => {
  try { const b = await readFile(join(root, new URL(q.url, "http://x").pathname)); r.writeHead(200, { "content-type": kinds[extname(q.url)] ?? "text/plain" }); r.end(b); }
  catch { r.writeHead(404); r.end(); }
});
await new Promise(ok => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}/`, home = pathToFileURL(root).href + "/", real = globalThis.fetch;
globalThis.fetch = (u, o) => real(String(u?.url ?? u).replace(home, base), o);
const read = async (f, p) => p.exec(await readFile(join(root, f), "utf8"))[1];
const page = await read("index.html", /src="(page[\w-]*\.js)"/), worker = await read(page, /"(worker-\w+\.js)"/), runtime = await read(worker, /\.\/(runtime-\w+\.js)/);
console.warn = console.error = () => {};                    // it says that nothing can be kept here, which is so
globalThis.self = globalThis; globalThis.WorkerGlobalScope = Object; globalThis.location = new URL(base + worker);
process.browser = true;                                     // Python for the browser then takes the way it takes in a browser

const wait = new Map(); let n = 0;
const port = { postMessage(m) { wait.get(m.id)?.(m); } };
try {
  await (await import(pathToFileURL(join(root, runtime)).href)).serve(port);
  const call = (method, path, more = {}) => new Promise((ok, no) => { const id = ++n; wait.set(id, m => m.answer ? ok(m.answer) : no(new Error(m.failed))); port.onmessage({ data: { id, call: { method, path, ...more }, who: "Test Reviewer" } }); });
  const json = async (...a) => { const r = await call(...a), v = JSON.parse(new TextDecoder().decode(r.body)); if (r.status >= 400) throw new Error(JSON.stringify(v)); return v; };
  const { engine } = await json("GET", "/api/app");
  const { id } = await json("POST", "/api/cases", { json: { title: "A register nobody described" } });
  for (const [i, f] of files.entries()) {
    const up = await json("POST", `/api/cases/${id}/uploads`, { query: { name: `${i}.csv` }, bytes: new Uint8Array(await readFile(f)) }), once = i ? "yes" : "unknown";
    await json("POST", `/api/cases/${id}/sources`, { json: { upload: up.upload, mapping: up.suggested, about: { name: `List ${i}`, once_person: once, once_entity: once } } });
  }
  const t = Date.now(), job = await json("POST", `/api/cases/${id}/runs`, { json: {} });
  if (job.state !== "done") throw new Error("the run ended as " + JSON.stringify(job));
  const { run } = await json("GET", `/api/cases/${id}`);
  print(JSON.stringify({ engine, seconds: (Date.now() - t) / 1000, summary: run.summary, input_hash: run.input_hash, result_hash: run.result_hash }));
  exit(0);
} catch (e) { print(JSON.stringify({ failed: String(e?.message ?? e) })); exit(1); }
