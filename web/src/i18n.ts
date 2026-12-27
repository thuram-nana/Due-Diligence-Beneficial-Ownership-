/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import en from "../../sigil_dd/i18n/en.json";
import fr from "../../sigil_dd/i18n/fr.json";

export type Lang = "en" | "fr";
const TEXTS: Record<Lang, Record<string, string>> = { en, fr };
let lang: Lang = "en";

export const getLang = () => lang;
export function setLang(l: Lang) {
  lang = l;
  document.documentElement.lang = l;
}

const TURNS = /[\u202a-\u202e\u2066-\u2069]/g, OTHER_WAY = /[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]/;
/** A name inside a sentence must not turn the rest of it round. */
const calm = (s: string) => { const c = s.replace(TURNS, ""); return OTHER_WAY.test(c) ? `\u2068${c}\u2069` : c; };

/** A text in the current language. "one|many" picks by `n`; {x} is filled from params. */
export function t(key: string, params: Record<string, unknown> = {}): string {
  let s = TEXTS[lang][key] ?? TEXTS.en[key] ?? key;
  if (s.includes("|")) {
    const [one, many] = s.split("|");
    const n = Number(params.n);
    s = n === 1 || (lang === "fr" && n === 0) ? one : many;
  }
  return s.replace(/\{(\w+)\}/g, (_, k) => {
    const v = params[k];
    return typeof v === "number" ? num(v) : v == null ? "" : calm(String(v));
  }).replace(/([^.])\.\.(?!\.)/g, "$1.");              // "... S.A.." has one stop too many
}
export const has = (key: string) => key in TEXTS.en;

export const num = (n: number, digits = 0) =>
  new Intl.NumberFormat(lang, { maximumFractionDigits: digits }).format(n);

export function when(iso: string | null | undefined): string {
  if (!iso) return "";
  const dayOnly = iso.length === 10;
  const d = new Date(dayOnly ? iso + "T12:00:00" : iso);
  if (isNaN(+d)) return iso;
  return new Intl.DateTimeFormat(lang, dayOnly ? { dateStyle: "medium" } : { dateStyle: "medium", timeStyle: "short" }).format(d);
}

/** A probability as people read it: never "100%", because an estimate is never certain. */
export function pct(p: number): string {
  if (p >= 0.999) return lang === "fr" ? "plus de 99,9 %" : "over 99.9%";
  if (p > 0 && p < 0.001) return lang === "fr" ? "moins de 0,1 %" : "under 0.1%";
  return new Intl.NumberFormat(lang, { style: "percent", maximumFractionDigits: p > 0.99 || p < 0.01 ? 1 : 0 }).format(p);
}
