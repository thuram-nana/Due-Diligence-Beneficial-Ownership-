/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// The whole app as one file, dist/SIGIL-Due-Diligence.html, that a double-click opens: the screens, the program,
// Python for the browser and its library. It is made from the page that build-page.mjs has just built and checked.
import { build } from "esbuild";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

export const NAME = "SIGIL-Due-Diligence.html";
// Nothing may be fetched from anywhere (connect-src and default-src say none). Scripts and styles stand in the file
// itself, a worker is made from it, and Python is a WebAssembly program, which older browsers count as "eval".
const RULES = "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob:; worker-src blob:; style-src 'unsafe-inline'; font-src data:; img-src data: blob:; connect-src 'none'; form-action 'none'; base-uri 'none'";

export default async function ({ here, common, page, version }) {
  const out = join(page, "..", NAME), read = f => readFile(join(page, f), "utf8");
  const one = { ...common, write: false, format: "iife" };
  const js = async (entry, more) => (await build({ ...one, entryPoints: [entry], ...more })).outputFiles[0].text;
  const screens = await js("src/page.tsx", { jsx: "automatic", jsxImportSource: "preact", define: { "process.env.NODE_ENV": '"production"', PAGE_VERSION: JSON.stringify(version), ONE_FILE: "true" }, external: ["./runtime.js"] });
  const program = await js(join(page, "onefile.js"), { define: { "import.meta.url": '"https://this.file.invalid/"' }, external: ["node:*", "ws"], logLevel: "error",
    // Python's loader first asks whether this worker can fetch scripts, as old ones do. It cannot, and it need not: all is here.
    banner: { js: 'if (typeof WorkerGlobalScope === "function" && self instanceof WorkerGlobalScope) self.importScripts = () => { throw new TypeError("nothing is fetched"); };' } });

  let css = await read("styles.css");
  for (const m of new Set(css.match(/url\(["']?fonts\/[^)]+\)/g))) {
    const f = /fonts\/[\w.-]+/.exec(m)[0];
    css = css.replaceAll(m, `url(data:font/woff2;base64,${(await readFile(join(page, f))).toString("base64")})`);
  }
  const packed = async (id, bytes) => `<script type="application/octet-stream" id="part-${id}">${gzipSync(bytes, { level: 9 }).toString("base64")}</script>`;
  const plain = (id, type, s) => { if (/<\/script/i.test(s)) throw new Error(id + " would end its own element"); return `<script type="${type}" id="part-${id}">${s}</script>`; };
  const safe = s => s.replace(/<\/script/gi, "<\\/script").replace(/<!--/g, "<\\!--");
  const icon = "data:image/svg+xml;base64," + (await readFile(join(here, "src", "icon.svg"))).toString("base64");
  const lock = JSON.stringify(JSON.parse(await read("parts.json")).lock);
  if (/<\/style/i.test(css)) throw new Error("the styles would end their own element");

  const html = `<!DOCTYPE html>
<!-- SIGIL Due Diligence ${version}. Copyright 2026 SIGIL SARL. Mozilla Public License 2.0: https://mozilla.org/MPL/2.0/
Double-click this file. It opens in your browser, needs no installation and sends nothing. The licences of everything in it stand at its end. -->
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${RULES}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>SIGIL Due Diligence</title>
<link rel="icon" href="${icon}">
<style>${css}</style>
</head>
<body>
<div id="app"><main class="boot" id="main"><h1>SIGIL Due Diligence</h1><p id="boot-text">Starting. This takes a few seconds.<br><span lang="fr">Démarrage. Cela prend quelques secondes.</span></p></main></div>
<noscript>This app needs JavaScript. Cette application a besoin de JavaScript.</noscript>
${plain("report.css", "text/css", await read("report.css"))}
${plain("lock.json", "application/json", lock)}
${await packed("app.json", await readFile(join(page, "app.json")))}
${await packed("program.js", program)}
${await packed("library.json", await readFile(join(page, "py", "stdlib.json")))}
${await packed("python.wasm", await readFile(join(page, "py", "pyodide.asm.wasm")))}
${plain("notices", "text/plain", (await read("notices.txt")))}
<script>${safe(screens)}</script>
</body>
</html>
`;
  await writeFile(out, html);
  console.log(`one file: ${NAME}, ${(Buffer.byteLength(html) / 1e6).toFixed(1)} MB`);
}
