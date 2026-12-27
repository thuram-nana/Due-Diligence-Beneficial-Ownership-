/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// The program for the one file that a double-click opens (SIGIL-Due-Diligence.html). There is no server and no
// second file: Python and the program come out of the page itself. The same text runs as a worker, so that the
// screens stay live while the matching works, or inside the page where a browser allows no worker.
import { serve } from "./runtime.js";
import createPyodideModule from "./py/pyodide.asm.mjs";

if (typeof WorkerGlobalScope === "function" && self instanceof WorkerGlobalScope) {
  // The browser may keep nothing for a worker of a file that was opened by a double-click. The page keeps it instead.
  const asked = new Map(); let n = 0, heard = () => {};
  const far = name => (...args) => new Promise((ok, no) => { asked.set(++n, { ok, no }); self.postMessage({ shelf: name, args, k: n }, name === "put" ? [args[1].buffer] : []); });      // a file moves over, it is not copied
  const port = { postMessage: (m, t) => self.postMessage(m, t), set onmessage(f) { heard = f; } };
  self.onmessage = e => {
    const { files, k, value, failed } = e.data;
    if (files) serve(port, { files, module: createPyodideModule, shelf: Object.fromEntries(["marks", "one", "put", "note", "drop", "room", "reset"].map(x => [x, far(x)])) });
    else if (k) { const a = asked.get(k); asked.delete(k); failed ? a.no(new Error(failed)) : a.ok(value); }
    else heard(e);
  };
  self.postMessage({ hello: true });
} else globalThis.sddServe = (port, files, shelf) => serve(port, { files, module: createPyodideModule, shelf });
