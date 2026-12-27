# Third-party parts

| Part | Where | Licence | Copyright |
|---|---|---|---|
| Preact 11.3.0 | inside `sigil_dd/static/app.js` | MIT | Copyright (c) 2015-present Jason Miller |
| IBM Plex Sans and IBM Plex Mono (packaged by Fontsource 5.3.1 and 5.3.2) | `sigil_dd/static/fonts/` | SIL Open Font License 1.1, in `LICENSES/OFL-1.1.txt` | Copyright 2017 and 2019 IBM Corp. All rights reserved. |
| Beneficial Ownership Data Standard 0.4, five schema files, unchanged | `sigil_dd/bods/schema/` | Apache License 2.0, in `LICENSES/Apache-2.0.txt` | Copyright (C) 2016-2026 Open Ownership |
| Country names in English and French, from Unicode CLDR | `sigil_dd/data/countries.json` | Unicode License v3, in `LICENSES/Unicode-3.0.txt` | Copyright © 2016-2025 Unicode, Inc. |

In `SIGIL-Due-Diligence.html` and in the web page, which run without Python on the computer, there is also:

| Part | Licence | Copyright |
|---|---|---|
| Pyodide 314.0.8, Python for the browser. Source: https://github.com/pyodide/pyodide | Mozilla Public License 2.0, in `LICENSE` | The Pyodide contributors, Mozilla |
| Python 3.14 and the part of its standard library that the app uses | PSF License Agreement, in `LICENSES/PSF-Python-3.14.txt` | Copyright (c) 2001 Python Software Foundation. All Rights Reserved. |

Pyodide and Python are themselves built with these libraries: Emscripten (MIT), SQLite (public domain), zlib (zlib License), bzip2 (bzip2 License), liblzma (0BSD), Zstandard (BSD), Expat (MIT), libmpdec (BSD), HACL* (MIT). Python lists the notices of the ones it includes at https://docs.python.org/3/license.html. Their full texts have to be added here before any public release.

Used only to build or test, and not shipped: TypeScript (Apache-2.0), esbuild (MIT), pytest (MIT), jsdom (MIT), fake-indexeddb (Apache-2.0).

## MIT License (Preact)

The MIT License (MIT)

Copyright (c) 2015-present Jason Miller

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
