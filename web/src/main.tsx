/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { render } from "preact";
import { httpTransport, kept, setTransport } from "./api";
import { App } from "./app";
import { setLang, type Lang } from "./i18n";
import { startRouter } from "./router";

const theme = kept("theme");
if (theme) document.documentElement.dataset.theme = theme;
setLang((kept("lang") || (navigator.language?.toLowerCase().startsWith("fr") ? "fr" : "en")) as Lang);
setTransport(httpTransport);
startRouter(true);
render(<App />, document.getElementById("app")!);
