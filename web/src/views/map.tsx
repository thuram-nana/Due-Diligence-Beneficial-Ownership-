/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useEffect, useRef, useState } from "preact/hooks";
import { get } from "../api";
import { useDemo } from "../guide/state";
import { getLang, num, pct, t, when } from "../i18n";
import { go } from "../router";
import { Button, Busy, Dialog, Icon, Problem, country, place, useLoad } from "../ui";
import { Step, useGuide } from "./guide";

export const and = (xs: string[]) => new Intl.ListFormat(getLang(), { type: "conjunction" }).format(xs);
const short = (s: string, n: number) => s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s;

/** A share as people read it: "60%", "60 to 75%". */
export function share(s: [number, number] | null | undefined): string {
  if (!s) return t("map.no_share");
  const p = (x: number) => new Intl.NumberFormat(getLang(), { maximumFractionDigits: 2 }).format(x) + (getLang() === "fr" ? "\u202f%" : "%");
  return Math.abs(s[0] - s[1]) < 0.005 ? p(s[0]) : t("map.to", { a: p(s[0]), b: p(s[1]) });
}

type Ask = { focus: string[]; day: string; positions: boolean };
const memory: Record<string, Ask> = {};
/** What the map last showed, so that the report prints the same one. */
export const mapAsk = (id: string) => { const a = memory[id]; return a ? { focus: a.focus.join(","), day: a.day, positions: a.positions ? "1" : "" } : {}; };

/** The width the picture may take. */
const space = () => { const w = document.getElementById("app")?.clientWidth || window.innerWidth || 1240; return Math.max(300, Math.min(1176, w - (window.innerWidth > 760 ? 274 : 34))); };
/** Year or country and the sources, in as many words as the box has room for. */
const under = (n: any, w: number) => {
  const first = n.kind === "person" ? n.date?.slice(0, 4) : n.country?.code ?? n.country?.text, few = t("start.sources_n", { n: n.sources.length });
  return [[first, n.sources.join(" ")], [first, few], [few]].map(x => x.filter(Boolean).join(" · ")).find((x, i) => i === 2 || x.length * 6.5 < w - 8)!;
};

export function OwnershipMap({ data, item }: { data: any; item?: string }) {
  const id = data.id;
  const g = useGuide(data), last = g.on && g.decided;
  const [ask, setAsk] = useState<Ask>(() => item ? { focus: item.split("+"), day: "", positions: false } : memory[id] ?? { focus: [], day: "", positions: false });
  memory[id] = ask;
  const [room, setRoom] = useState(space);
  useEffect(() => {                                       // the phone is turned, or the window changes size
    let wait = 0;
    const f = () => { clearTimeout(wait); wait = window.setTimeout(() => setRoom(old => Math.abs(space() - old) > 24 ? space() : old), 250); };
    addEventListener("resize", f);
    return () => { clearTimeout(wait); removeEventListener("resize", f); };
  }, []);
  const { data: v, error, loading } = useLoad(() => data.sources.length ? get(`/cases/${id}/map`, { focus: ask.focus.join(","), day: ask.day, positions: ask.positions ? "1" : "", width: room }) : Promise.resolve(null), [id, ask, data.head.entries, room]);
  // After a first decision nothing on the whole map has an owner yet. The guide then starts from the two records just decided on.
  const empty = useRef<any>(null), lead = last && !item && !!g.pair && !empty.current && !ask.focus.length && !!v && !v.edges.length;
  useEffect(() => { if (lead) { empty.current = v; setAsk({ ...ask, focus: g.pair! }); } }, [lead]);
  const [chosen, choose] = useState<string | null>(null), card = useDemo("card");
  const [adding, add] = useState(false), finder = useDemo("finder");
  useEffect(() => { if (last) { g.saw(); return () => { delete memory[id]; }; } }, []);       // the report shows the whole map, not the guide's
  const from = (k: string) => { choose(null); setAsk({ ...ask, focus: [k] }); };
  const name = (k: string) => { const n = v?.nodes[k] ?? v?.others?.[k]; return !n ? k : n.kind === "unknown" ? t("map.unknown") : n.name || k; };
  const head = <header class="pagehead"><div><h1>{t("map.title")}</h1><p class="sub">{t("map.lead")}</p></div></header>;
  if (error) return <div class="page">{head}<Problem error={error}><Button g="map.reset" kind="quiet" onClick={() => setAsk({ focus: [], day: "", positions: false })}>{t("map.reset")}</Button></Problem></div>;
  if (lead || v && v === empty.current || loading && !v) return <div class="page">{head}<Busy /></div>;
  if (!v || !Object.keys(v.nodes).length) return <div class="page">{head}<p class="empty">{t("map.none")}</p></div>;
  const shown = chosen ?? (card ? v.common[0]?.node ?? v.focus[0] : null);
  const open = v.maybe.filter((m: any) => m.standing === "candidate").length;
  return (
    <div class="page mappage">
      {head}
      <section class="mapask" data-a="mapask">
        <div><h2>{t("map.from")}</h2>
          <ul class="chips">{v.focus.map((f: string) => <li key={f}><span><Icon name={v.nodes[f].kind === "person" ? "person" : "company"} /> {name(f)}</span>
            {v.focus.length > 1 && <button type="button" data-g="map.remove" aria-label={t("map.remove", { name: name(f) })} onClick={() => setAsk({ ...ask, focus: v.focus.filter((x: string) => x !== f) })}><Icon name="x" /></button>}</li>)}
            <li class="add"><button type="button" data-g="map.add" onClick={() => add(true)}><Icon name="plus" /> {t("map.add")}</button></li>
            {ask.focus.length > 0 && <li class="add"><button type="button" data-g="map.reset" onClick={() => setAsk({ ...ask, focus: [] })}>{t("map.reset")}</button></li>}</ul></div>
        <div class="mapset"><label data-g="map.day">{t("map.day")} <input type="date" value={ask.day || v.day} onChange={e => setAsk({ ...ask, day: e.currentTarget.value })} /></label>
          <label class="tick" data-g="map.positions"><input type="checkbox" checked={ask.positions} onChange={e => setAsk({ ...ask, positions: e.currentTarget.checked })} /> {t("map.positions")}</label></div>
      </section>

      {v.focus.length > 1 && <section class="common" data-a="common"><h2>{t("map.common")}</h2>
        {v.common.length ? <ul>{v.common.map((c: any) => { const n = v.nodes[c.node]; return <li key={c.node}><Icon name={n.kind === "person" ? "person" : "company"} label={t("kind." + n.kind)} />
          <div><button type="button" class="linklike" data-g="map.name" onClick={() => choose(c.node)}>{t(c.ways.includes("position") ? "map.common_position" : "map.common_own", { name: n.name, list: and(c.focus.map(name)) })}</button>
            {n.lists.map((s: string) => <p class="onlist" key={s}>{t("map.on_list", { source: n.records.find((r: any) => r.source === s).source_name, role: n.records.find((r: any) => r.source === s).role ?? "" })}</p>)}</div></li>; })}</ul> : <p>{t("map.common_none")}</p>}
        {open > 0 && <p class="hint">{t("map.common_maybe", { n: open })}</p>}</section>}

      {last && <Step n={5} focus title={t("g.read")} text={t(v.edges.length ? "g.read_text" : "g.read_none")} onClose={g.close}>
        <Button g="g.go" kind="main" onClick={() => { g.close(); go({ caseId: id, section: "matches" }); }}>{t("g.more")} <Icon name="right" /></Button>
        <Button g="g.go" onClick={() => { g.close(); go({ caseId: id, section: "report" }); }}>{t("over.go_report")}</Button></Step>}
      <Picture v={v} name={name} chosen={chosen} choose={choose} />
      {v.cut && <p class="problem"><Icon name="warn" /> <span>{t("map.cut")}</span></p>}

      <section data-a="chains"><h2>{t("map.chains")}</h2><p class="hint">{t("map.chains_why")}</p>
        <div class="chains">{v.chains.map((c: any) => <Chain key={c.start} c={c} name={name} v={v} choose={choose} />)}</div></section>

      {shown && <NodeCard id={id} v={v} k={shown} name={name} from={from} onClose={() => choose(null)} />}
      {(adding || finder) && <Finder id={id} onClose={() => add(false)} onPick={k => { add(false); setAsk({ ...ask, focus: [...new Set([...v.focus, k])] }); }} />}
    </div>
  );
}

function Chain({ c, name, v, choose }: { c: any; name: (k: string) => string; v: any; choose: (k: string) => void }) {
  const total = (e: any) => e.low === null ? t("map.chain_unknown") : !e.complete ? t("map.chain_least", { x: share([e.low, e.low]) }) : share([e.low, e.high]);
  return (
    <article class="chain"><h3>{name(c.start)}</h3>
      {!c.ends.length && !c.circles.length && <p class="none">{t("map.chain_none")}</p>}
      {!!c.ends.length && <ul>{c.ends.map((e: any) => (
        <li key={e.node}><p><button type="button" class="linklike" data-g="map.name" disabled={!v.nodes[e.node]} onClick={() => choose(e.node)}>{name(e.node)}</button> <b>{total(e)}</b></p>
          <details><summary data-g="map.steps">{t("map.steps", { n: Math.max(...e.paths.map((p: any) => p.steps.length)) })}</summary>
            {e.paths.map((p: any, i: number) => <p key={i} class="upward">{name(c.start)}{p.steps.map((s: any, j: number) => <> <span aria-hidden="true">←</span> {share(s.share)} {name(s.party)}</>)}
              {p.steps.length > 1 && p.low !== null && <><br /><code>{p.steps.map((s: any) => share(s.share)).join(" × ")} = {share([p.low, p.high])}</code></>}</p>)}</details></li>))}</ul>}
      {c.circles.map((r: string[], i: number) => <p key={i} class="problem"><Icon name="warn" /> <span>{t("map.chain_circle", { list: [...r, r[0]].map(name).join(" ← ") })}</span></p>)}
      {c.cut && <p class="hint">{t("map.chain_cut")}</p>}</article>
  );
}

function Picture({ v, name, chosen, choose }: { v: any; name: (k: string) => string; chosen: string | null; choose: (k: string) => void }) {
  const p = v.picture, box = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(1);
  const whole = () => { const w = box.current?.clientWidth ?? 0; return w ? Math.max(0.3, Math.min(1, w / p.w)) : 1; };
  const fit = () => setZoom(whole());
  useEffect(() => setZoom(Math.max(0.8, whole())), [p.w]);         // never so small at first that it cannot be read; "Fit" shows the whole
  const [wide, setWide] = useState(false);
  useEffect(() => { const b = box.current; setWide(!!b && b.scrollWidth > b.clientWidth + 2); }, [zoom, p]);
  const edge = Object.fromEntries(v.edges.map((e: any) => [e.id, e]));
  const maybe = Object.fromEntries(v.maybe.map((m: any) => [m.id, m]));
  const near = chosen ? new Set(v.edges.filter((e: any) => e.party === chosen || e.subject === chosen).map((e: any) => e.id)) : null;
  return (
    <section class="picture" data-a="picture">
      <div class="mapbar"><p class="hint" role="status">{wide ? t("map.slide") : ""}</p>
        <div class="zoom"><Button g="map.zoom" onClick={() => setZoom(z => Math.max(0.3, z / 1.25))} aria-label={t("map.zoom_out")}>−</Button><Button g="map.zoom" onClick={() => setZoom(z => Math.min(2, z * 1.25))} aria-label={t("map.zoom_in")}>+</Button><Button g="map.fit" onClick={fit}>{t("map.fit")}</Button></div></div>
      <div class="mapscroll" data-g="map.picture" ref={box} tabIndex={0} role="group" aria-label={t("map.picture", { n: p.boxes.length, links: p.lines.length })}>
        <svg class="map" width={p.w * zoom} height={p.h * zoom} viewBox={`0 0 ${p.w} ${p.h}`}>
          <g aria-hidden="true">
            {p.dashes.map((l: any) => <path key={l.id} class={"maybe " + maybe[l.id].standing} d={l.d} />)}
            {p.lines.map((l: any) => { const e = edge[l.id]; return <g key={l.id} class={"link " + e.kind + (near?.has(l.id) ? " on" : "")}><path d={l.d} /><path class="head" d="M0 0L-5 -9L5 -9Z" transform={`translate(${l.head[0]} ${l.head[1]}) rotate(${l.head[2]})`} />
              {e.declared_owner && <path class="star" transform={`translate(${l.label[0]} ${l.label[1] - 17})`} d="M0 -8Q1.2 -1.2 8 0Q1.2 1.2 0 8Q-1.2 1.2 -8 0Q-1.2 -1.2 0 -8Z" />}
              {e.kind === "own" && <><rect class="bg" x={l.label[0] - (e.share ? share(e.share).length * 4.2 + 5 : 52)} y={l.label[1] - 9} width={e.share ? share(e.share).length * 8.4 + 10 : 104} height="18" rx="3" /><text class={e.share ? "" : "missing"} x={l.label[0]} y={l.label[1] + 4.5} text-anchor="middle">{share(e.share)}</text></>}</g>; })}
          </g>
          {p.boxes.map((b: any) => { const n = v.nodes[b.id]; const lines = n.kind === "unknown" ? [t("map.unknown")] : b.lines; return (
            <g key={b.id} class={`node ${n.kind}${n.focus ? " focus" : ""}${n.ghost ? " ghost" : ""}${chosen === b.id ? " on" : ""}`} role="button" data-g="map.box" tabindex={0} aria-label={name(b.id)}
              onClick={() => choose(b.id)} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(b.id); } }}>
              <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={n.kind === "person" ? 18 : 3} />
              {lines.map((s: string, i: number) => <text key={i} class="nm" x={b.x + b.w / 2} y={b.y + 24 + i * 17} text-anchor="middle">{s}</text>)}
              <text class="sm" x={b.x + b.w / 2} y={b.y + 24 + lines.length * 17} text-anchor="middle">{under(n, b.w)}</text>
              {!!n.lists.length && <text class="sm flag" x={b.x + b.w / 2} y={b.y + 41 + lines.length * 17} text-anchor="middle">{short(n.roles[0] ?? n.lists[0], Math.floor(b.w / 7))}</text>}
            </g>); })}
        </svg></div>
      <div class="mapfoot"><ul class="legend"><li><svg width="34" height="10" aria-hidden="true"><path class="k-own" d="M0 5H34" /></svg> {t("map.legend_own")}</li>
        {v.edges.some((e: any) => e.kind === "position") && <li><svg width="34" height="10" aria-hidden="true"><path class="k-position" d="M0 5H34" /></svg> {t("map.legend_position")}</li>}
        {v.maybe.length > 0 && <li><svg width="34" height="10" aria-hidden="true"><path class="k-maybe" d="M0 5H34" /></svg> {t("map.legend_maybe")}</li>}
        {v.edges.some((e: any) => e.declared_owner) && <li><svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true"><path class="star" d="M0 -8Q1.2 -1.2 8 0Q1.2 1.2 0 8Q-1.2 1.2 -8 0Q-1.2 -1.2 0 -8Z" /></svg> {t("map.legend_owner")}</li>}</ul></div>
    </section>
  );
}

function Claims({ e, v }: { e: any; v: any }) {
  return <ul class="claims">{e.claims.flatMap((c: any) => c.interests.map((i: any, n: number) => (
    <li key={c.id + n} class={i.state === "ended" || i.state === "later" ? "past" : ""}>{t("int." + i.type)}{i.share && <> {share([i.share.exact ?? i.share.minimum ?? i.share.exclusiveMinimum ?? 0, i.share.exact ?? i.share.maximum ?? i.share.exclusiveMaximum ?? 100])}</>}
      {i.beneficialOwnershipOrControl === true && <>, {t("map.legend_owner").toLowerCase()}</>}
      <small> {[i.endDate && i.state === "ended" ? t("map.ended", { when: when(i.endDate) }) : i.startDate ? t(i.state === "later" ? "map.later" : "map.since", { when: when(i.startDate) }) : t("map.undated"),
        c.directness === "indirect" && t("map.indirect"), `${v.sourceNames?.[c.source] ?? c.source}, ${place(c.where)}`].filter(Boolean).join(" · ")}</small></li>)))}</ul>;
}

function NodeCard({ id, v, k, name, from, onClose }: { id: string; v: any; k: string; name: (k: string) => string; from: (k: string) => void; onClose: () => void }) {
  const n = v.nodes[k];
  if (!n) return null;
  const up = v.edges.filter((e: any) => e.subject === k), down = v.edges.filter((e: any) => e.party === k), maybe = v.maybe.filter((m: any) => m.a === k || m.b === k);
  const links = (list: any[], end: "party" | "subject", title: string) => list.length > 0 && <section><h3>{t(title)}</h3><ul class="linked">{list.map(e => <li key={e.id}><b>{name(e[end])}</b>{e.disagree && <small class="warn"> {t("map.disagree")}</small>}<Claims e={e} v={v} /></li>)}</ul></section>;
  const more = n.more_up + n.more_down;
  return (
    <Dialog wide a="nodecard" title={name(k)} onClose={onClose}>
      <div class="card">
        <p class="sub">{[t("kind." + (n.kind === "unknown" ? "person" : n.kind)), n.date, country(n.country)].filter(Boolean).join(" · ")}</p>
        {n.kind === "unknown" && <p>{t("why." + n.unknown.reason)}{n.unknown.description && <>: {n.unknown.description}</>}</p>}
        {n.names.length > 1 && <p>{t("map.also")}: {n.names.slice(1).join("; ")}</p>}
        {n.lists.map((s: string) => { const r = n.records.find((x: any) => x.source === s); return <p class="onlist" key={s}>{t("map.on_list", { source: r.source_name, role: r.role ?? "" })}</p>; })}
        {n.kind !== "unknown" && <div class="actions">{!n.focus || v.focus.length > 1 ? <Button g="map.start_here" kind="main" onClick={() => from(k)}>{t("map.start_here")}</Button> : null}{more > 0 && <span class="hint">{t("map.more", { n: more })}</span>}</div>}
        {maybe.length > 0 && <section><h3>{t("map.maybe")}</h3><ul class="linked">{maybe.map((m: any) => <li key={m.id}>{t("map.maybe_line", { name: name(m.a === k ? m.b : m.a), p: pct(m.p) })} <button type="button" class="linklike" data-g="map.review_it" onClick={() => go({ caseId: id, section: "matches", item: m.id })}>{t("map.review_it")}</button></li>)}</ul></section>}
        {links(up, "party", "map.owners")}{links(down, "subject", "map.holds")}
        {n.records.length > 0 && <section><h3>{t("map.records")}</h3><ul class="linked">{n.records.map((r: any) => <li key={r.id}><span class="sid">{r.id}</span> {r.name} <small>{r.source_name}{r.where[0] && <>, {place(r.where[0])}</>}</small></li>)}</ul></section>}
      </div>
    </Dialog>
  );
}

function Finder({ id, onPick, onClose }: { id: string; onPick: (k: string) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const { data, error } = useLoad(() => get(`/cases/${id}/points`, { text: q }), [id, q]);
  return (
    <Dialog a="finder" title={t("map.add")} onClose={onClose}>
      <label class="searchbox" data-g="map.find"><Icon name="search" /><span class="sr">{t("map.find")}</span><input type="search" data-autofocus value={q} placeholder={t("map.find")} onInput={e => setQ(e.currentTarget.value)} /></label>
      <Problem error={error} />
      <ul class="finder">{data?.items.map((n: any) => <li key={n.id}><button type="button" data-g="map.pick" onClick={() => onPick(n.id)}><Icon name={n.kind === "person" ? "person" : "company"} label={t("kind." + n.kind)} /> <span><b>{n.name}</b><small>{[n.date, country(n.country), n.sources.join(" ")].filter(Boolean).join(" · ")}</small></span></button></li>)}</ul>
      {data && data.total > data.items.length && <p class="hint">{num(data.items.length)} / {num(data.total)}</p>}
    </Dialog>
  );
}
