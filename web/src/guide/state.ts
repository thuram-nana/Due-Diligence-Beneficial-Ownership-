/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The guide's place in the app: which step is shown, where it opens, and what it opens for the person.
 *  It runs in an investigation of its own, made of invented data and kept apart. Nothing in it can be changed. */
import { useEffect, useState } from "preact/hooks";
import { api, keep, kept } from "../api";
import { getLang } from "../i18n";
import { at as whereNow, go, onBack, type Place } from "../router";
import { CHAPTERS, STOPS } from "./plan";

export interface Example { id: string; source: string; match: string; changed: string; row: any }
interface State { on: boolean; at: number; first: number; last: number; example?: Example; error?: unknown }

let state: State = { on: false, at: 0, first: 0, last: STOPS.length - 1 };
let from: Place = { section: "start" };
let left = kept("tour");                                   // "" never opened, a number: left at that step, "done": seen to the end or skipped
const listeners = new Set<() => void>();
const change = (s: Partial<State>) => { state = { ...state, ...s }; listeners.forEach(f => f()); };
const mark = (s: string) => { left = s; keep("tour", s); };

export function useTour(): State {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick(n => n + 1); listeners.add(f); f(); return () => { listeners.delete(f); }; }, []);
  return state;
}
export const touring = () => state.on;
export const isNew = () => !left;
/** The step at which the whole guide was left, if it was. */
export const leftAt = () => { const n = parseInt(left, 10); return n > 0 && n < STOPS.length ? n : 0; };
export const skip = () => { mark("done"); listeners.forEach(f => f()); };

/** True while the guide shows a step that needs this dialog or panel open. */
export function useDemo(name: string): boolean { const s = useTour(); return s.on && STOPS[s.at].show === name; }

export async function prepare(): Promise<void> {
  change({ error: undefined });
  try { const example = await api<Example>("POST", "/guide", { json: { lang: getLang() } }); change({ example }); open(); }
  catch (error) { change({ error }); }
}

/** Start the whole guide, at a step, or one chapter of it. */
export function begin(step = 0, chapter?: string) {
  const own = chapter ? STOPS.filter(s => s.chapter === chapter) : STOPS;
  if (!state.on) from = whereNow();
  const first = chapter ? STOPS.indexOf(own[0]) : 0;
  document.documentElement.classList.add("touring");
  change({ on: true, at: chapter ? first : step, first, last: STOPS.indexOf(own[own.length - 1]), example: undefined });
  if (!chapter) mark(String(step || 1));                   // opened: it does not greet the person a second time
  go(whereNow(), "again");                                 // one step of the browser's Back button for the whole guide
  onBack(() => { if (state.on) stop(); });
  prepare();
}
export function step(n: number) {
  if (n < state.first || n > state.last) return;
  change({ at: n });
  if (state.first === 0 && state.last === STOPS.length - 1) mark(n === state.last ? "done" : String(Math.max(1, n)));
  open();
}
function stop() { document.documentElement.classList.remove("touring"); change({ on: false, example: undefined }); }
/** Close the guide and return to the screen it was opened on, or go on somewhere else. */
export function finish(to?: Place) { stop(); go(to ?? from, "instead"); }

/** Bring up the screen that the step explains. */
function open() {
  const s = STOPS[state.at], x = state.example;
  if (!s.place) return;
  if (s.place === "start") return go({ section: "start" }, "instead");
  if (!x) return;                                          // still being made; prepare() opens it
  const item = s.item?.startsWith("$") ? x[s.item.slice(1) as "source" | "match" | "changed"] : s.item;
  go({ caseId: x.id, section: s.place, item }, "instead");
}
export const chapterAt = (n: number) => CHAPTERS.findIndex(c => c.id === STOPS[n].chapter);
