/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** What the guide covers: every screen, and every button and field on it. plan.json holds the order and,
 *  for each control, the text that stands on it, so that the guide always names a button as it is written.
 *  tests/test_guide.py stops when a control is missing here or has no explanation. */
import { t } from "../i18n";
import plan from "./plan.json";

/** One control of the app. Each carries its key as data-g; Button, Field and Choices will not compile without one. */
export type Key = keyof typeof plan.labels;
export interface Stop { id: string; chapter: string; at?: string; place?: string; item?: string; show?: string; picture?: string; keys: Key[] }

export const CHAPTERS = plan.chapters.map(c => ({ id: c.id, stops: (c.stops as any[]).map(s => ({ keys: [], ...s, chapter: c.id }) as Stop) }));
export const STOPS = CHAPTERS.flatMap(c => c.stops);
export const WORDS = plan.words;

/** The name of a control: the words on it, or what to call it where it has none or they change. */
export const label = (k: Key) => { const own = (plan.labels as Record<string, string>)[k]; return own ? t(own) : t("name." + k); };

/** The chapter that explains the screen now open. */
export const chapterOf = (section: string, item?: string) => section === "matches" && item ? "match" : CHAPTERS.some(c => c.id === section) ? section : "idea";
