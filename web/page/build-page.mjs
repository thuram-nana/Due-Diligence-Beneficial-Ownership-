/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// The page that runs without a server: the screens, the program's own source as text, and
// Python for the browser (Pyodide, MPL-2.0). Everything is served from the page's own files.
import { build } from "esbuild";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cp, copyFile, mkdir, readFile, readdir, rm, stat, writeFile } from "node:fs/promises";
import { join, relative } from "node:path";
import onefile from "./build-onefile.mjs";

async function* walk(dir) {
  for (const e of (await readdir(dir, { withFileTypes: true })).sort((a, b) => a.name < b.name ? -1 : 1)) {
    if (e.name === "__pycache__") continue;
    const p = join(dir, e.name);
    if (e.isDirectory()) yield* walk(p); else yield p;
  }
}

export default async function ({ here, out, common, pyodide }) {
  const version = (process.env.PAGE_VERSION || new Date().toISOString().slice(0, 16).replace("T", " ")) + " UTC";
  const root = join(here, ".."), to = join(root, "dist", "page");
  await rm(to, { recursive: true, force: true });
  await mkdir(join(to, "py"), { recursive: true });
  await build({ ...common, entryPoints: ["src/page.tsx"], outfile: join(to, "page.js"), format: "iife", jsx: "automatic", jsxImportSource: "preact", define: { "process.env.NODE_ENV": '"production"', PAGE_VERSION: JSON.stringify(version), ONE_FILE: "false" }, minify: false, external: ["./runtime.js"],
    banner: { js: "/* SIGIL Due Diligence. Copyright 2026 SIGIL SARL. MPL-2.0: https://mozilla.org/MPL/2.0/. Includes Preact (MIT). Built from web/src */" } });
  await cp(join(out, "fonts"), join(to, "fonts"), { recursive: true });
  for (const f of ["styles.css", "report.css"]) await copyFile(join(out, f), join(to, f));
  for (const f of ["index.html", "worker.js", "runtime.js", "shelf.js", "onefile.js"]) await copyFile(join(here, "page", f), join(to, f));
  for (const f of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm"]) await copyFile(join(pyodide, f), join(to, "py", f));

  const app = {};
  for (const top of ["sigil_dd", "engine"]) for await (const p of walk(join(root, top))) {
    const name = relative(root, p).replaceAll("\\", "/");
    if (/^sigil_dd\/static\/|^sigil_dd\/(server|__main__)\.py$|\.md$/.test(name)) continue;
    app[name.replace(/^engine\//, "engine/")] = await readFile(p, "utf8");
  }
  await writeFile(join(to, "app.json"), JSON.stringify(app));

  const lib = JSON.parse(execFileSync("python3", [join(root, "tools", "page_library.py"), join(pyodide, "python_stdlib.zip"), join(to, "app.json")], { maxBuffer: 1 << 28 }).toString());
  await writeFile(join(to, "py", "stdlib.json"), JSON.stringify(lib));

  const parts = {};
  for (const f of ["py/pyodide.asm.wasm", "py/stdlib.json", "app.json"]) parts[f] = (await stat(join(to, f))).size;
  const lock = { info: JSON.parse(await readFile(join(pyodide, "pyodide-lock.json"), "utf8")).info, packages: {} };
  await writeFile(join(to, "parts.json"), JSON.stringify({ parts, lock }));
  await writeFile(join(to, "version.json"), JSON.stringify({ version }));

  // Every file of ours gets a second name that changes with its content, and only those names are used. So a new
  // page never meets an old file that a browser still holds. The plain names stay for a page that is itself old.
  const named = {};
  const again = async (f, swap = []) => {
    let s = await readFile(join(to, f), "utf8");
    for (const [a, b] of swap) { if (!s.includes(a)) throw new Error(`${f}: ${a} not found`); s = s.replaceAll(a, b); }
    const n = f.replace(/\.(\w+)$/, "-" + createHash("sha256").update(s).digest("hex").slice(0, 10) + ".$1");
    await writeFile(join(to, n), s); named[f] = n;
  };
  await again("app.json");
  await writeFile(join(to, "parts.json"), JSON.stringify({ parts: { ...parts, [named["app.json"]]: parts["app.json"] }, app: named["app.json"], lock }).replace(/"app\.json":\d+,/, ""));
  await again("parts.json");
  await writeFile(join(to, "parts.json"), JSON.stringify({ parts, lock }));
  await again("shelf.js");
  await again("runtime.js", [["\"parts.json\"", `"${named["parts.json"]}"`], ["./shelf.js", "./" + named["shelf.js"]]]);
  await again("worker.js", [["./runtime.js", "./" + named["runtime.js"]]]);
  await again("report.css");
  await again("page.js", [["\"report.css\"", `"${named["report.css"]}"`], ["\"worker.js\"", `"${named["worker.js"]}"`], ["\"./runtime.js\"", `"./${named["runtime.js"]}"`]]);
  await again("styles.css");
  const index = (await readFile(join(to, "index.html"), "utf8")).replace("styles.css", named["styles.css"]).replace("page.js", named["page.js"]);
  await writeFile(join(to, "index.html"), index);
  // Stops the build when a file of the engine, or a module that any of its functions imports, is not in the page
  console.log(execFileSync("python3", [join(root, "tools", "page_check.py"), to], { stdio: ["ignore", "pipe", "inherit"] }).toString().trim());
  const notice = [await readFile(join(root, "NOTICE"), "utf8"), await readFile(join(root, "THIRD_PARTY_NOTICES.md"), "utf8")];
  for (const f of ["../LICENSE", ...(await readdir(join(root, "LICENSES"))).sort()]) notice.push(`==== ${f.replace("../", "")} ====`, await readFile(join(root, "LICENSES", f), "utf8"));
  await writeFile(join(to, "notices.txt"), notice.join("\n\n"));
  await onefile({ here, common, page: to, version });
  await rm(join(to, "onefile.js"));                        // only a part of the one file
  let n = 0, size = 0;
  for await (const p of walk(to)) { n++; size += (await stat(p)).size; }
  console.log(`page: ${n} files, ${(size / 1e6).toFixed(1)} MB; library ${(parts["py/stdlib.json"] / 1e6).toFixed(1)} MB, ${Object.keys(lib).length} files; program ${(parts["app.json"] / 1e6).toFixed(2)} MB; version ${version}`);
}
