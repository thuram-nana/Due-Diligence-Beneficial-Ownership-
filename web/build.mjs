/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// Builds the screens into ../sigil_dd/static. Nothing is loaded from the network at run time.
import { build } from "esbuild";
import { copyFile, mkdir, rm } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "..", "sigil_dd", "static");
const font = f => join(here, "node_modules", "@fontsource", f);

await rm(out, { recursive: true, force: true });
await mkdir(join(out, "fonts"), { recursive: true });
const common = { bundle: true, minify: true, target: ["es2020", "safari15", "firefox102", "chrome102"], charset: "utf8", legalComments: "none", absWorkingDir: here };
await build({ ...common, entryPoints: ["src/main.tsx"], outfile: join(out, "app.js"), format: "iife", jsx: "automatic", jsxImportSource: "preact", define: { "process.env.NODE_ENV": '"production"', PAGE_VERSION: '""', ONE_FILE: "false" },
  banner: { js: "/* SIGIL Due Diligence. Copyright 2026 SIGIL SARL. MPL-2.0: https://mozilla.org/MPL/2.0/. Includes Preact (MIT). Source: web/ */" } });
await build({ ...common, entryPoints: ["src/styles.css"], outfile: join(out, "styles.css"), external: ["fonts/*"],
  banner: { css: "/* SIGIL Due Diligence. Copyright 2026 SIGIL SARL. MPL-2.0: https://mozilla.org/MPL/2.0/. Source: web/ */" } });
for (const f of ["index.html", "icon.svg"]) await copyFile(join(here, "src", f), join(out, f));
await copyFile(join(here, "..", "sigil_dd", "report.css"), join(out, "report.css"));             // for the preview of the report
for (const w of [400, 500, 600]) {
  await copyFile(font(`ibm-plex-sans/files/ibm-plex-sans-latin-${w}-normal.woff2`), join(out, "fonts", `sans-${w}.woff2`));
  await copyFile(font(`ibm-plex-sans/files/ibm-plex-sans-latin-ext-${w}-normal.woff2`), join(out, "fonts", `sans-ext-${w}.woff2`));
}
for (const w of [400, 500]) await copyFile(font(`ibm-plex-mono/files/ibm-plex-mono-latin-${w}-normal.woff2`), join(out, "fonts", `mono-${w}.woff2`));
console.log("built", out);

// `node build.mjs page PYODIDE_FOLDER` also builds the page that runs without a server, into ../dist/page, and the
// app as one file that a double-click opens, ../dist/SIGIL-Due-Diligence.html
if (process.argv[2] === "page") {
  const { default: pagebuild } = await import("./page/build-page.mjs");
  await pagebuild({ here, out, common, pyodide: process.argv[3] });
}
