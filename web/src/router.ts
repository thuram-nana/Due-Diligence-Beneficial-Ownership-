/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** Which screen is open. Kept in the address as #/case/section/item where the address is ours. */
import { useEffect, useState } from "preact/hooks";

export interface Place { caseId?: string; section: string; item?: string }
const SECTIONS = ["overview", "sources", "matches", "map", "checks", "report", "history", "guide"];

function read(): Place {
  const [caseId, section, item] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  if (caseId === "guide") return { section: "guide", item: section || undefined };
  if (!caseId || !/^[a-z0-9]{12}$/.test(caseId)) return { section: "start" };
  return { caseId, section: SECTIONS.includes(section) ? section : "overview", item: item || undefined };
}

let place: Place = { section: "start" };
let mirror = false;                       // write the address bar? only on the local server
const listeners = new Set<() => void>();
export const at = (): Place => place;
let backed: () => void = () => {};
/** Told when the person presses the browser's Back button, or changes the address. */
export const onBack = (f: () => void) => { backed = f; };

export function startRouter(useAddress: boolean) {
  mirror = useAddress;
  const back = (p: Place) => { place = p; backed(); listeners.forEach(f => f()); };
  if (mirror) {
    place = read();
    addEventListener("hashchange", () => back(read()));
    addEventListener("popstate", () => back(read()));
    return;
  }
  // Inside someone else's page the address is not ours, but the Back button still is: each screen is one step
  try { history.replaceState({ sdd: place }, ""); } catch { /* not allowed here: Back leaves the page, and everything recorded is kept */ }
  addEventListener("popstate", e => back(e.state?.sdd ?? { section: "start" }));
}
/** "again" adds a step to the browser's history even where the screen stays; "instead" takes the place of the last one. */
export function go(p: Place, how?: "again" | "instead") {
  const same = p.caseId === place.caseId && p.section === place.section && p.item === place.item;
  place = p;
  if (mirror) {
    const hash = "#/" + [p.caseId, p.caseId || p.section === "guide" ? p.section : undefined, p.item].filter(Boolean).join("/");
    if (how === "instead") history.replaceState(null, "", hash); else if (how || location.hash !== hash) history.pushState(null, "", hash);
  } else if (!same || how) {
    try { how === "instead" ? history.replaceState({ sdd: p }, "") : history.pushState({ sdd: p }, ""); } catch { /* as above */ }
  }
  listeners.forEach(f => f());
  document.getElementById("main")?.scrollTo?.(0, 0);
}
export function usePlace(): Place {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick(n => n + 1); listeners.add(f); return () => { listeners.delete(f); }; }, []);
  return place;
}
