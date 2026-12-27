/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** How the screens talk to the program: over HTTP to the local server, or to the same
 *  program running inside this page. */
export interface Call { method: string; path: string; query?: Record<string, unknown>; json?: unknown; bytes?: Uint8Array }
export interface Answer { status: number; type: string; name: string | null; body: Uint8Array }
export interface Transport {
  /** "server": the program runs on this computer. "page": inside a web page. "file": inside the one file that a double-click opens. */
  mode: "server" | "page" | "file";
  call(c: Call, reviewer: string): Promise<Answer>;
  /** Hand a file to the person. False: the person did not want it after all. */
  give(name: string, type: string, body: Uint8Array): Promise<void | false>;
  /** The person has this investigation as a file now. */
  given?(id: string): void;
  open?(html: string): void;
}

export class ApiError extends Error {
  constructor(public code: string, public params: Record<string, unknown> = {}, public status = 0) { super(code); }
}

let transport: Transport;
export const setTransport = (x: Transport) => { transport = x; };
export const mode = () => transport.mode;

let reviewer = "";
export const getReviewer = () => reviewer;
export function setReviewer(name: string) {
  reviewer = name.trim();
  keep("reviewer", reviewer);
}

/** Small conveniences kept in this browser only; the app works without them. */
export function keep(key: string, value: string) { try { localStorage.setItem("sdd." + key, value); } catch { /* not available */ } }
export function kept(key: string): string { try { return localStorage.getItem("sdd." + key) ?? ""; } catch { return ""; } }

/** A change carries a name. The app asks for it when it is first needed, not before. */
let nameAsker: () => Promise<boolean> = async () => false;
export const setNameAsker = (f: () => Promise<boolean>) => { nameAsker = f; };
const NO_NAME = /\/(cases\/example|cases\/bring-in|guide(\/sample)?|uploads(\/.*)?)$/, NAMED_GET = /\/(evidence|export\/\w+)$/;
const signs = (c: Call) => c.method === "GET" ? NAMED_GET.test(c.path) : !NO_NAME.test(c.path);

async function raw(c: Call): Promise<Answer> {
  if (signs(c) && !reviewer && !(await nameAsker())) throw new ApiError("reviewer_needed", {}, 422);
  let a: Answer;
  try { a = await transport.call(c, reviewer); } catch { throw new ApiError("offline"); }
  if (a.status >= 400) {
    let e: { error?: string; params?: Record<string, unknown> } = {};
    try { e = JSON.parse(new TextDecoder().decode(a.body)); } catch { /* not JSON */ }
    throw new ApiError(e.error ?? (a.status === 403 ? "offline" : "internal"), e.params ?? {}, a.status);
  }
  return a;
}

export async function api<T = any>(method: string, path: string, opts: Omit<Call, "method" | "path"> = {}): Promise<T> {
  const a = await raw({ method, path: "/api" + path, ...opts });
  return JSON.parse(new TextDecoder().decode(a.body)) as T;
}
export const get = <T = any>(path: string, query?: Record<string, unknown>) => api<T>("GET", path, { query });

export async function download(path: string, query?: Record<string, unknown>) {
  const a = await raw({ method: "GET", path: "/api" + path, query });
  return (await transport.give(a.name ?? "file", a.type, a.body)) !== false;
}
/** The whole investigation as one file. Inside a web page it goes out as a ZIP, because other kinds are stopped there. */
export async function saveCase(id: string) {
  if (await download(`/cases/${id}/file`, mode() === "page" ? { as: "zip" } : undefined)) transport.given?.(id);
}
export async function textOf(path: string, query?: Record<string, unknown>) {
  return new TextDecoder().decode((await raw({ method: "GET", path: "/api" + path, query })).body);
}

export function queryString(q?: Record<string, unknown>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q ?? {})) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? "?" + s : "";
}

export const httpTransport: Transport = {
  mode: "server",
  async call(c, who) {
    const headers: Record<string, string> = { "X-SDD": "1", "X-Reviewer": encodeURIComponent(who) };
    let body: BodyInit | undefined;
    if (c.bytes) { body = new Blob([c.bytes as unknown as BlobPart]); headers["Content-Type"] = "application/octet-stream"; }
    else if (c.json !== undefined) { body = JSON.stringify(c.json); headers["Content-Type"] = "application/json"; }
    const r = await fetch(c.path + queryString(c.query), { method: c.method, headers, body, credentials: "same-origin" });
    const cd = r.headers.get("Content-Disposition") ?? "";
    const m = /filename\*=UTF-8''([^;]+)/.exec(cd);
    return { status: r.status, type: r.headers.get("Content-Type") ?? "", name: m ? decodeURIComponent(m[1]) : null, body: new Uint8Array(await r.arrayBuffer()) };
  },
  give: toDownloads,
};

/** The browser's ordinary way: the file goes to the person's downloads. */
export async function toDownloads(name: string, type: string, body: Uint8Array) {
    const url = URL.createObjectURL(new Blob([body as unknown as BlobPart], { type }));
    const a = document.createElement("a");
    a.href = url; a.download = name;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
