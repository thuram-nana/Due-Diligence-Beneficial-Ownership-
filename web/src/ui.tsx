/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import type { ButtonHTMLAttributes, ComponentChildren } from "preact";
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "preact/hooks";
import { ApiError } from "./api";
import type { Key } from "./guide/plan";
import { touring } from "./guide/state";
import { getLang, has, t } from "./i18n";

export function Mark({ size = 40 }: { size?: number }) {
  return (
    <svg class="mark" width={size} height={size * 0.56} viewBox="0 0 540 300" aria-hidden="true" focusable="false">
      <g stroke="currentColor" stroke-width="10" stroke-linecap="round" fill="none">
        <path d="M5 112v74M5 149h534M539 112v74M155 5v288M118 5h74M118 293h74" />
      </g>
      <path class="star" d="M155 70Q164 140 234 149Q164 158 155 228Q146 158 76 149Q146 140 155 70Z" />
    </svg>
  );
}

const ICONS: Record<string, string> = {
  check: "M3 8.5l3.2 3.2L13 5", x: "M4 4l8 8M12 4l-8 8", dots: "M3.5 8h.01M8 8h.01M12.5 8h.01", plus: "M8 3v10M3 8h10",
  right: "M6 3l5 5-5 5", left: "M10 3L5 8l5 5", down: "M3 6l5 5 5-5", up: "M3 10l5-5 5 5", warn: "M8 2.5l6 11H2zM8 7v3M8 11.8h.01", file: "M4 2h5l3 3v9H4zM9 2v3h3",
  link: "M6.5 9.5l3-3M5 8L3.6 9.4a2.1 2.1 0 003 3L8 11M8 5l1.4-1.4a2.1 2.1 0 013 3L11 8", search: "M7 12A5 5 0 107 2a5 5 0 000 10zM10.6 10.6L14 14",
  person: "M8 8a2.7 2.7 0 100-5.4A2.7 2.7 0 008 8zM3 14c.4-3 2.3-4.3 5-4.3S12.6 11 13 14", company: "M3 14V3h6v11M9 7h4v7M5 6h2M5 9h2M2 14h12",
};
export const Icon = ({ name, label }: { name: string; label?: string }) => (
  <svg class="icon" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"
    role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : "true"} focusable="false"><path d={ICONS[name]} /></svg>
);

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const p = { ...e.params };
    if (typeof p.kind === "string") p.kind = t("kind." + p.kind);
    if (typeof p.target === "string") p.target = t("to." + p.target);
    return has("err." + e.code) ? t("err." + e.code, p) : t("err.internal");
  }
  return t("err.internal");
}

export const Problem = ({ error, children }: { error: unknown; children?: ComponentChildren }) =>
  error ? <p class="problem" role="alert"><Icon name="warn" /> <span>{errorText(error)}</span> {children}</p> : null;

export const Busy = ({ text }: { text?: string }) => <p class="busy" role="status"><span class="spin" aria-hidden="true" /> {text ?? t("app.loading_list")}</p>;

/** Load something, and load it again when `deps` change or reload() is called. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, set] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true });
  const turn = useRef(0);
  const reload = useCallback(async () => {
    const mine = ++turn.current;
    set(s => ({ ...s, loading: true }));
    try { const data = await load(); if (mine === turn.current) set({ data, loading: false }); }
    catch (error) { if (mine === turn.current) set({ error, loading: false }); }
  }, deps);
  useEffect(() => { reload(); return () => { turn.current++; }; }, [reload]);
  return { ...state, reload, put: (data: T) => { turn.current++; set({ data, loading: false }); } };
}

/** A button action that may fail: disables while running and keeps the error. */
/** True on a screen at least this wide, also after the window changes size. */
export function useWide(px: number): boolean {
  const q = window.matchMedia?.(`(min-width: ${px}px)`);
  const [wide, set] = useState(q ? q.matches : window.innerWidth >= px);
  useEffect(() => { const f = () => set(!!q?.matches); q?.addEventListener?.("change", f); return () => q?.removeEventListener?.("change", f); }, []);
  return wide;
}

export function useAct() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const run = useCallback(async (f: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await f(); return true; } catch (e) { setError(e); return false; } finally { setBusy(false); }
  }, []);
  return { busy, error, run, clear: () => setError(null) };
}

/* Every control names itself to the guide with `g`, so that none can be added without an explanation. */
type Btn = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "type" | "class"> & { g: Key; [data: `data-${string}`]: unknown; class?: string; kind?: "main" | "plain" | "danger" | "quiet"; disabled?: boolean; type?: "button" | "submit" };
export const Button = ({ g, kind = "plain", class: c, type = "button", ...p }: Btn) => <button type={type} data-g={g} class={`btn ${kind} ${c ?? ""}`} {...p} />;

export function Field({ g, label, hint, children }: { g: Key; label: string; hint?: string; children: (id: string, hintId?: string) => ComponentChildren }) {
  const id = useId(), h = id + "h";
  return <div class="field" data-g={g}><label for={id}>{label}</label>{hint && <p class="hint" id={h}>{hint}</p>}{children(id, hint ? h : undefined)}</div>;
}

/** `g` names the whole question, or each of its answers where these are explained one by one. */
export function Choices<V extends string>({ g, label, hint, name, value, options, onPick, row }: {
  g: Key | ((v: V) => Key); label: string; hint?: string; name: string; value: V | null | undefined; row?: boolean;
  options: { value: V; label: string; why?: string }[]; onPick: (v: V) => void }) {
  const id = useId();
  return (
    <fieldset class={"choices" + (row ? " row" : "")} data-g={typeof g === "string" ? g : undefined} aria-describedby={hint ? id : undefined}>
      <legend>{label}</legend>
      {hint && <p class="hint" id={id}>{hint}</p>}
      <div class="options">
        {options.map(o => (
          <label key={o.value} data-g={typeof g === "string" ? undefined : g(o.value)} class={"option" + (value === o.value ? " on" : "")}>
            <input type="radio" name={name + id} value={o.value} checked={value === o.value} onChange={() => onPick(o.value)} />
            <span><b>{o.label}</b>{o.why && <small>{o.why}</small>}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** A dialog that keeps the keyboard inside and gives it back when it closes. */
export function Dialog({ title, onClose, children, wide, a }: { a?: string; title: string; onClose: () => void; children: ComponentChildren; wide?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const id = useId();
  useLayoutEffect(() => {
    if (touring()) return;                                 // the guide shows it: the keyboard stays with the guide
    const before = document.activeElement as HTMLElement | null;
    const first = box.current?.querySelector<HTMLElement>("[data-autofocus],input,textarea,select,button");
    (first ?? box.current)?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.stopPropagation(); onClose(); }
      if (e.key !== "Tab" || !box.current) return;
      const all = [...box.current.querySelectorAll<HTMLElement>("a[href],button:not([disabled]),input:not([disabled]),select,textarea,[tabindex='0']")];
      if (!all.length) return;
      const a = document.activeElement;
      if (e.shiftKey && a === all[0]) { e.preventDefault(); all[all.length - 1].focus(); }
      else if (!e.shiftKey && a === all[all.length - 1]) { e.preventDefault(); all[0].focus(); }
    };
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("keydown", key); before?.focus?.(); };
  }, []);
  return (
    <div class="veil" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div class={"dialog" + (wide ? " wide" : "")} data-a={a} role="dialog" aria-modal="true" aria-labelledby={id} ref={box} tabIndex={-1}>
        <div class="dhead"><h2 id={id}>{title}</h2><button type="button" class="close" data-g="close" onClick={onClose} aria-label={t("act.close")}><Icon name="x" /></button></div>
        {children}
      </div>
    </div>
  );
}

export function Copy({ text, label }: { text: string; label?: string }) {
  const [done, set] = useState(false);
  return <button type="button" class="copy" data-g="copy" onClick={async () => { try { await navigator.clipboard.writeText(text); set(true); setTimeout(() => set(false), 1500); } catch { /* refused */ } }}
    aria-label={`${t("act.copy")} ${label ?? ""}`}>{done ? t("act.copied") : t("act.copy")}</button>;
}

export const Hash = ({ value, label }: { value: string; label?: string }) => (
  <span class="hash"><code title={value}>{value.slice(0, 12)}…{value.slice(-6)}</code> <Copy text={value} label={label} /></span>
);

export function Notes({ notes }: { notes: [string, Record<string, any>][] }) {
  if (!notes?.length) return null;
  return <ul class="notes">{notes.map(([code, p], i) => <li key={i}><Icon name="warn" /> <span>{t(code, p)}{p.where?.length ? <> <small>({p.where.map((w: any) => place(w)).join(", ")}{p.n > p.where.length ? "…" : ""})</small></> : null}</span></li>)}</ul>;
}

export function place(w: any): string {
  if (!w) return "";
  if (w.statement !== undefined || w.record !== undefined) return t("src.where_statement", { item: w.item });
  if (w.item !== undefined) return t("src.where_item", { item: w.item });
  if (w.sheet) return t("src.where_sheet_row", { sheet: w.sheet, row: w.row });
  return t("src.where_row", { row: w.row });
}
export const places = (ws: any[], max = 3) => ws.slice(0, max).map(place).join(", ") + (ws.length > max ? " " + t("src.where_more", { n: ws.length - max }) : "");

export const country = (c: { text?: string; code?: string | null } | null | undefined) => {
  if (!c) return "";
  let name = "";
  if (c.code && !/^X[A-J]$/.test(c.code)) { try { name = new Intl.DisplayNames([getLang()], { type: "region" }).of(c.code) ?? ""; } catch { /* unknown code */ } }
  const text = c.text && c.text.length > 3 ? c.text : name || c.text || c.code || "";
  return c.code && text !== c.code ? `${text} (${c.code})` : text;
};

/** An engine by its version and the start of its code's fingerprint: two copies can carry the same version. */
export const engineIs = (e: { name: string; version: string; code_sha256: string }) => t("m.engine_is", { name: e.name, version: e.version, code: e.code_sha256.slice(0, 8) });

export function Verdict({ value, follows, clash }: { value: string; follows?: string | null; clash?: boolean }) {
  const v = follows ?? value, icon = { supported: "check", rejected: "x", inconclusive: "dots" }[v];
  return <span class={"verdict " + v}>{icon && <Icon name={icon} />}{t("verdict." + v)}{follows && <em> · {t("verdict.implied")}</em>}{clash && <em> · {t("verdict.clash")}</em>}</span>;
}
