/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** How full the browser is, where it keeps the work itself (the one file and the web page), and when to say so. */
import { useEffect, useState } from "preact/hooks";
import { getLang, t } from "./i18n";

export interface Store {
  /** Does this browser keep work at all? */
  works: boolean;
  /** It may hold work, but it did not hand it over. */
  unread: boolean;
  /** Changes that stand in this window only, and that the person has not saved as a file since. */
  unsaved: { id: string; title: string }[];
  /** Some change was refused for want of room, also where the person has the file. */
  full: boolean;
  /** How often keeping failed: a note that was closed comes back with the next failure. */
  failed: number;
  /** Bytes of each investigation. */
  sizes: Record<string, number>;
  /** What the browser itself says, where it says anything. */
  room: { usage: number; quota: number } | null;
}

/** When the warnings start: for one investigation, for all together, and as a share of what the browser says it gives. The second
 *  number of each pair is the last warning. Chosen from what was measured on 26 December 2026 in Chromium, Edge, Firefox and
 *  WebKit, which is full at 1,000 MiB: see docs/TEST_RESULTS.md. The runtime stops shortly before the browser would. */
export const LIMITS = { one: 250_000_000, all: [500_000_000, 800_000_000], share: [0.7, 0.85] };

let now: Store = { works: true, unread: false, unsaved: [], full: false, failed: 0, sizes: {}, room: null };
const listeners = new Set<(s: Store) => void>();
export const storeNow = () => now;
export const setStore = (s: Store) => { now = s; listeners.forEach(f => f(s)); };
export function useStore(): Store {
  const [s, set] = useState(now);
  useEffect(() => { listeners.add(set); set(now); return () => { listeners.delete(set); }; }, []);
  return s;
}

export const used = (s: Store) => Object.values(s.sizes).reduce((a, b) => a + b, 0);
/** How full is the browser? 0: there is room. 1: time to make some. 2: the last warning. A save writes the new version beside the old one, so the largest investigation counts twice. */
export const near = (s: Store) => used(s) >= LIMITS.all[1] || next(s) >= LIMITS.share[1] ? 2 : used(s) >= LIMITS.all[0] || next(s) >= LIMITS.share[0] ? 1 : 0;
/** Is that by what the browser says it gives, and not only by our own measure? */
export const tight = (s: Store) => next(s) >= LIMITS.share[0];
const next = (s: Store) => s.room ? (s.room.usage + Math.max(0, ...Object.values(s.sizes))) / s.room.quota : 0;
export const size = (bytes: number) => bytes >= 1e9 ? t("room.gb", { n: (bytes / 1e9).toLocaleString(getLang(), { maximumFractionDigits: 1 }) }) : t("room.mb", { n: (Math.max(bytes, 1e5) / 1e6).toLocaleString(getLang(), { maximumFractionDigits: bytes < 1e7 ? 1 : 0 }) });
