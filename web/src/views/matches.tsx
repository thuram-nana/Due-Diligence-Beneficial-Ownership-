/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useEffect, useRef, useState } from "preact/hooks";
import { api, download, get, getReviewer } from "../api";
import { touring, useDemo } from "../guide/state";
import { getLang, num, pct, t, when } from "../i18n";
import { go } from "../router";
import { Button, Busy, Choices, Dialog, Field, Hash, Icon, Problem, Verdict, country, engineIs, places, useAct, useLoad, useWide } from "../ui";
import { Step, ToMap, useGuide, type Way } from "./guide";
import { Pager, RawRow } from "./sources";

type Filters = { verdict?: string; view?: string; kind?: string; source?: string; text?: string };
const memory: Record<string, { f: Filters; start: number }> = {};

export function Matches({ data, reload, item }: { data: any; reload: () => void; item?: string }) {
  const id = data.id;
  const [state, setState] = useState(memory[id] ?? { f: { verdict: "candidate", view: "strong,unclear" } as Filters, start: 0 });
  memory[id] = state;
  const [version, bump] = useState(0);
  const list = useLoad(() => data.run ? get(`/cases/${id}/matches`, { ...state.f, start: state.start, count: 50 }) : Promise.resolve(null), [id, data.run?.id, state, version]);
  const set = (f: Filters) => setState({ f: { ...state.f, ...f }, start: 0 });
  const open = (m?: string) => go({ caseId: id, section: "matches", item: m });
  const order: string[] = list.data?.order ?? [];
  const at = item ? order.indexOf(item) : -1;
  const g = useGuide(data), toMap = () => go({ caseId: id, section: "map" });
  const changed = () => { reload(); bump(n => n + 1); }, decided = (records?: string[]) => { g.did(records); changed(); };
  const names = Object.fromEntries(data.sources.map((s: any) => [s.id, s.about.name]));

  return (
    <div class={"matches" + (item ? " has-item" : "")}>
      <div class="queue">
        <header class="pagehead"><div><h1>{t("run.title")}</h1><p class="sub">{t("run.lead")}</p></div></header>
        {g.on && !item && (g.decided ? !g.seen && <ToMap g={g} go={toMap} /> : <Step n={1} title={t("g.compare")} text={t("g.open_text", { button: t("g.open_go") })} onClose={g.close}><Button g="g.go" kind="main" disabled={!order.length} onClick={() => open(order[0])}>{t("g.open_go")} <Icon name="right" /></Button></Step>)}
        <RunBox data={data} reload={changed} />
        {data.run && <>
          <Together id={id} on={`${data.run.id}/${data.head.entries}`} onDone={() => decided()} />
          <FilterBar f={state.f} set={set} clear={() => setState({ f: {}, start: 0 })} sources={data.sources} counts={list.data?.facets} />
          {list.error ? <Problem error={list.error} /> : !list.data ? <Busy /> : <>
            <p class="count">{t("list.count", { n: list.data.total })}</p>
            {!list.data.items.length && <p class="empty">{t("list.empty")}</p>}
            <ol class="matchlist" data-a="matchlist">{list.data.items.map((m: any) => (
              <li key={m.id}><button type="button" data-g="list.open" class={(m.id === item ? "on " : "") + m.view} aria-current={m.id === item ? "true" : undefined} onClick={() => open(m.id)}>
                <span class="pair"><b>{m.records[0].name}</b><b>{m.records[1].name}</b></span>
                <span class="meta"><Icon name={m.kind === "person" ? "person" : "company"} label={t("kind." + m.kind)} /> {m.records[0].source} · {m.records[1].source}</span>
                <span class={"strength " + m.view}>{t("view." + m.view)}<small>{pct(m.p)}</small></span>
                {(m.verdict !== "candidate" || m.follows) && <Verdict value={m.verdict} follows={m.follows} clash={m.clash} />}
                {m.behind && <span class="verdict candidate">{t("verdict.behind_id", { id: m.behind })}</span>}
              </button></li>))}</ol>
            <Pager total={list.data.total} start={state.start} size={50} onGo={start => setState({ ...state, start })} />
          </>}
        </>}
      </div>
      {item && <Detail key={item} id={id} mid={item} names={names} g={g} toMap={toMap} onChange={decided} onClose={() => open()}
        prev={at > 0 ? () => open(order[at - 1]) : undefined} next={at >= 0 && at < order.length - 1 ? () => open(order[at + 1]) : undefined} />}
    </div>
  );
}

function RunBox({ data, reload }: { data: any; reload: () => void }) {
  const id = data.id, run = data.run;
  const [job, setJob] = useState<any>(null);
  const [s, setS] = useState<any>(run?.settings ?? { kinds: ["person", "entity"], threshold: null, different_ids_exclude: false });
  const [opened, setOpen] = useState(false), open = useDemo("settings") || opened;
  const act = useAct();
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const [clock, setClock] = useState(0);
  const running = job?.state === "running";
  useEffect(() => { if (!running) return; const t0 = Date.now(); setClock(0); const x = setInterval(() => setClock((Date.now() - t0) / 1000), 1000); return () => clearInterval(x); }, [running]);
  const watch = async (j: any) => {
    while (live.current && j.state === "running") {
      setJob(j);
      await new Promise(r => setTimeout(r, j.seconds < 5 ? 400 : 1500));
      j = await get(`/jobs/${j.id}`);
    }
    if (!live.current) return;
    setJob(j.state === "failed" ? j : null);
    if (j.state === "done") reload();
  };
  const start = () => act.run(async () => {
    setJob({ state: "running", seconds: 0, records: data.records.person + data.records.entity });
    await new Promise(r => setTimeout(r, 30));
    try { await watch(await api("POST", `/cases/${id}/runs`, { json: { settings: s } })); } catch (e) { setJob(null); throw e; }
  });
  const kinds = run ? Object.entries(run.summary.kinds) as [string, any][] : [];
  const few = kinds.some(([, k]) => k.records > 1 && k.records < 40);
  return (
    <section class="runbox" data-a="run">
      {run && !running && <p>{t("run.label", { id: run.id, when: when(run.at) })}<br /><small>{t("run.done", { pairs: kinds.reduce((a, [, k]) => a + k.pairs, 0), s: num(run.summary.seconds, 1) })}<br />{t("run.engine", { engine: engineIs(run.engine) })}</small></p>}
      {!run && !running && <p>{t("run.none")}</p>}
      {run?.engine_now && !running && <p class="hint">{t("run.engine_old", { old: engineIs(run.engine), now: engineIs(run.engine_now) })}</p>}
      {run && !run.current && !running && <p class="problem"><Icon name="warn" /> <span>{t("run.old")}</span></p>}
      {running && <Busy text={t("run.running", { n: job.records }) + (clock >= 3 ? " " + t("run.time", { s: Math.round(clock) }) : "")} />}
      {job?.state === "failed" && <p class="problem" role="alert"><Icon name="warn" /> <span>{t("run.failed")} {t("err." + job.error, job.params)}</span></p>}
      <Problem error={act.error} />
      <div class="actions"><Button g="run.start" kind={run?.current ? "plain" : "main"} disabled={running || !data.sources.some((x: any) => !x.set_aside)} onClick={start}>{t(run ? "run.again" : "run.start")}</Button>
        <Button g="run.settings" kind="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>{t("run.settings")}</Button></div>
      {open && <div class="settings">
        <fieldset class="checks" data-g="run.compare"><legend>{t("run.compare")}</legend>{(["person", "entity"] as const).map(k => <label key={k}><input type="checkbox" checked={s.kinds.includes(k)}
          onChange={e => setS({ ...s, kinds: e.currentTarget.checked ? [...s.kinds, k] : s.kinds.filter((x: string) => x !== k) })} /> {t(k === "person" ? "kind.people" : "kind.companies")}</label>)}</fieldset>
        <Choices g="run.threshold" label={t("run.threshold")} name="thr" value={s.threshold === null ? "auto" : "fixed"} onPick={v => setS({ ...s, threshold: v === "auto" ? null : 0.5 })}
          options={[{ value: "auto", label: t("run.threshold_auto") }, { value: "fixed", label: t("run.threshold_fixed") + (s.threshold !== null ? " " + num(s.threshold, 2) : "") }]} />
        {s.threshold !== null && <input type="range" data-g="run.slider" min={0.05} max={0.99} step={0.01} value={s.threshold} aria-label={t("run.threshold")} onInput={e => setS({ ...s, threshold: +e.currentTarget.value })} />}
        <label class="tick" data-g="run.ids_exclude"><input type="checkbox" checked={s.different_ids_exclude} onChange={e => setS({ ...s, different_ids_exclude: e.currentTarget.checked })} /> {t("run.ids_exclude")}</label>
      </div>}
      {few && !running && <p class="hint">{t("run.small")}</p>}
      {!running && kinds.filter(([, k]) => (k.missed?.likely ?? 0) >= 1).map(([k, x]) => <p class="hint" key={k}>{t("run.missed", { n: Math.round(x.missed.likely), kind: t(k === "person" ? "kind.people" : "kind.companies").toLowerCase() })}</p>)}
    </section>
  );
}

/** Matches that rest on the same number and name, or the same name and full date: listed, checked, decided in one go. */
function Together({ id, on, onDone }: { id: string; on: string; onDone: () => void }) {
  const { data } = useLoad(() => get(`/cases/${id}/together`), [id, on]);
  const [picked, open] = useState<any>(null), demo = useDemo("together");
  const [out, setOut] = useState<Set<string>>(new Set());
  const [reason, setReason] = useState("");
  const act = useAct();
  if (!data?.groups.length) return null;
  const g = picked ?? (demo ? data.groups[0] : null), why = picked ? reason : g ? t("tog.reason_" + g.rule) : "";
  const chosen = g ? g.items.filter((x: any) => !out.has(x.id)) : [];
  const show = (x: any) => { setOut(new Set()); setReason(t("tog.reason_" + x.rule)); act.clear(); open(x); };
  const flip = (mid: string) => { const n = new Set(out); if (!n.delete(mid)) n.add(mid); setOut(n); };
  return (
    <section class="together" data-a="together">
      <h2>{t("tog.title")}</h2>
      <ul>{data.groups.map((x: any) => <li key={x.rule + x.kind}><span>{t(`tog.${x.rule}_${x.kind}`, { n: x.items.length })}</span><Button g="tog.open" onClick={() => show(x)}>{t("tog.open")}</Button></li>)}</ul>
      {g && <Dialog wide a="group" title={t("tog.title")} onClose={() => open(null)}>
        <form class="form" onSubmit={e => { e.preventDefault(); act.run(async () => {
          await api("POST", `/cases/${id}/together`, { json: { rule: g.rule, kind: g.kind, reason, matches: chosen.map((x: any) => x.id) } }); open(null); onDone(); }); }}>
          <p><b>{t(`tog.${g.rule}_${g.kind}`, { n: g.items.length })}</b> {t("tog.why")}</p>
          <div class="scroll picks"><table><tbody>{g.items.map((x: any) => <tr key={x.id} class={out.has(x.id) ? "off" : ""}>
            <td><input type="checkbox" data-g="tog.pick" checked={!out.has(x.id)} onChange={() => flip(x.id)} aria-label={`${x.a.name} / ${x.b.name}`} /></td>
            <td>{x.a.name}<small>{x.a.id}</small></td><td>{x.b.name}<small>{x.b.id}</small></td><td><small>{pct(x.p)}</small></td></tr>)}</tbody></table></div>
          <Field g="tog.reason" label={t("d.reason")} hint={t("d.reason_hint")}>{(i, h) => <textarea id={i} aria-describedby={h} rows={2} value={why} maxLength={3000} onInput={e => setReason(e.currentTarget.value)} />}</Field>
          <Problem error={act.error} />
          <div class="dfoot"><Button g="cancel" onClick={() => open(null)}>{t("act.cancel")}</Button><Button g="tog.save" kind="main" type="submit" disabled={!chosen.length || why.trim().length < 3 || act.busy}>{t("tog.save", { n: chosen.length })}</Button></div>
        </form></Dialog>}
    </section>
  );
}

function FilterBar({ f, set, clear, sources, counts }: { f: Filters; set: (f: Filters) => void; clear: () => void; sources: any[]; counts?: any }) {
  const pick = (k: keyof Filters) => (e: any) => set({ [k]: e.currentTarget.value || undefined });
  const c = (x?: number) => x === undefined ? "" : ` (${num(x)})`;
  return (
    <div class="filters" data-a="filters" role="search">
      <label class="searchbox" data-g="list.search"><Icon name="search" /><span class="sr">{t("act.search")}</span><input type="search" value={f.text ?? ""} placeholder={t("src.search")} onInput={pick("text")} /></label>
      <div class="selects">
        <label data-g="list.standing"><span>{t("list.standing")}</span><select value={f.verdict ?? ""} onChange={pick("verdict")}><option value="">{t("list.all")}</option>
          {["candidate", "supported", "rejected", "inconclusive"].map(v => <option key={v} value={v}>{t("verdict." + v)}{c(counts?.verdict[v])}</option>)}</select></label>
        <label data-g="list.evidence"><span>{t("list.evidence")}</span><select value={f.view ?? ""} onChange={pick("view")}><option value="">{t("list.all")}</option>
          <option value="strong,unclear">{t("view.strong")} + {t("view.unclear").toLowerCase()}{c(counts && counts.view.strong + counts.view.unclear)}</option>
          {["strong", "unclear", "weak"].map(v => <option key={v} value={v}>{t("view." + v)}{c(counts?.view[v])}</option>)}</select></label>
        <label data-g="list.kind"><span>{t("list.kind")}</span><select value={f.kind ?? ""} onChange={pick("kind")}><option value="">{t("list.all")}</option><option value="person">{t("kind.people")}{c(counts?.kind.person)}</option><option value="entity">{t("kind.companies")}{c(counts?.kind.entity)}</option></select></label>
        <label data-g="list.source"><span>{t("list.source")}</span><select value={f.source ?? ""} onChange={pick("source")}><option value="">{t("list.all")}</option>{sources.map(s => <option key={s.id} value={s.id}>{s.id} {s.about.name}</option>)}</select></label>
      </div>
      {Object.values(f).some(Boolean) && <Button g="list.clear" kind="quiet" onClick={clear}>{t("list.clear")}</Button>}
    </div>
  );
}

/** How many times likelier, from log odds: "240 times likelier". */
function times(w: number): string {
  const x = Math.exp(Math.abs(w));
  const shown = x >= 1e6 ? num(Math.round(x / 1e6)) + (getLang() === "fr" ? " millions de" : " million") : x >= 100 ? num(+x.toPrecision(2)) : x >= 10 ? num(x) : num(x, 1);
  return t(w > 0 ? "m.times_for" : "m.times_against", { x: shown });
}
const FULL = 8;                      // log odds that fill half the bar
function Weight({ w }: { w: number }) {
  const len = Math.min(1, Math.abs(w) / FULL) * 50;
  return (
    <span class={"weight " + (Math.abs(w) < 0.05 ? "zero" : w > 0 ? "for" : "against")}>
      <svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true"><path class="base" d="M0 5H100" /><path class="mid" d="M50 0V10" />{Math.abs(w) >= 0.05 && <rect x={w > 0 ? 50 : 50 - len} y={2} width={len} height={6} />}</svg>
      <small>{Math.abs(w) < 0.05 ? t("m.nothing") : times(w)}</small>
    </span>
  );
}

/** The beam: every piece of evidence together, against the threshold. */
function Beam({ p, total, threshold }: { p: number; total: number; threshold: number }) {
  const x = (v: number) => 20 + (Math.max(-12, Math.min(12, v)) + 12) / 24 * 560;
  const thr = x(Math.log(threshold / (1 - threshold))), at = x(total);
  return (
    <div class="beam"><svg viewBox="0 0 600 48" role="img" aria-label={t("m.beam_label", { p: pct(p), t: pct(threshold) })}>
      <path class="rail" d="M20 12v24M20 24H580M580 12v24" />
      <path class={total >= Math.log(threshold / (1 - threshold)) ? "run for" : "run against"} d={`M${thr} 24H${at}`} />
      <path class="tick" d={`M${thr} 8v32`} />
      <path class="star" d={`M${at} 4Q${at + 3} 21 ${at + 20} 24Q${at + 3} 27 ${at} 44Q${at - 3} 27 ${at - 20} 24Q${at - 3} 21 ${at} 4Z`} />
    </svg><p style={{ marginLeft: `clamp(0px, calc(${thr / 6}% - 80px), calc(100% - 160px))` }}>{t("m.threshold", { p: num(threshold, 2) })}</p></div>
  );
}

const WORD: Record<string, string> = { exact: "exact", initial: "initial", "same given name in another form": "form", "sounds alike": "sound", "spelling close": "close" };

function Side({ f, r, kind, src }: { f: string; r: any; kind: string; src: any }) {
  const x = r.fields;
  if (f === "name") return <><b>{r.name}</b>{!!x.other_names?.length && <small>{t("m.other_names", { names: x.other_names.join(", ") })}</small>}</>;
  if (f === "source") return <>{src.about.name}</>;
  if (f === "links") { const l = [...new Set(x.links ?? [])] as string[]; return l.length ? <>{l.slice(0, 6).join(", ")}{l.length > 6 ? "…" : ""}</> : <Empty />; }
  if (f === "ids") return x.ids?.length ? <>{x.ids.map((i: any, n: number) => <span class="idline" key={n}><code>{i.value}</code> <small>{i.type}</small></span>)}</> : <Empty />;
  const v = f === "country" ? country(x.country) : x[f];
  return v ? <>{v}</> : <Empty />;
}
const Empty = () => <span class="none">{t("m.empty")}</span>;

function Detail({ id, mid, names, g, toMap, onChange, onClose, prev, next }: { id: string; mid: string; names: Record<string, string>; g: Way; toMap: () => void; onChange: (records?: string[]) => void; onClose: () => void; prev?: () => void; next?: () => void }) {
  const { data: m, error, put, reload } = useLoad(() => get(`/cases/${id}/matches/${mid}`), [id, mid]);
  const head = useRef<HTMLHeadingElement>(null);
  const [compared, compare] = useState<"" | "pressed" | "answered">(""), beside = useWide(1500);        // the decision then stands beside the evidence, and its step waits for the first
  const last = g.on && g.decided && !g.seen, first = g.on && !g.decided;
  useEffect(() => { if (m && !first && !last && !touring()) head.current?.focus(); }, [m?.id]);          // each match opened, the next one after a decision too; the guide takes it in the example
  if (error) return <article class="detail"><Problem error={error} /></article>;
  if (!m) return <article class="detail"><Busy /></article>;
  const [a, b] = m.records, steps = Object.fromEntries(m.detail.steps.map((s: any) => [s[0], s]));
  const field = (f: string) => ["dob", "country", "ids", "links"].includes(f) ? t(`f.${f}_${m.kind}`) : t("f." + f);
  const rows = ["name", "dob", "country", "ids", "address", ...(m.kind === "person" ? ["role"] : []), "links", "source"];
  const extra = ["name_rarity", "value_rarity", "one_only", "other"].filter(k => steps[k] && Math.abs(steps[k][2]) >= 0.05);
  const same = a.source === b.source;
  return (
    <article class="detail"><div class="evidence">
      <nav class="steps" data-a="m.head" aria-label={t("list.move")}><button type="button" class="back" data-g="m.back" onClick={onClose}><Icon name="left" /> {t("nav.matches")}</button><span class="grow" />
        <Button g="m.turn" disabled={!prev} onClick={prev} aria-label={t("act.previous")}><Icon name="left" /></Button><code>{m.id}</code><Button g="m.turn" disabled={!next} onClick={next} aria-label={t("act.next")}><Icon name="right" /></Button></nav>
      {last && <ToMap g={g} go={toMap} />}
      {first && <Step n={1} focus done={!!compared} brief={beside} title={t("g.compare")} text={t("g.compare_text", { button: t("g.compare_go") })} onClose={g.close}>
        <Button g="g.go" onClick={() => { compare("pressed"); document.querySelector(".decide")?.scrollIntoView?.({ block: "start" }); }}>{t("g.compare_go")} <Icon name="down" /></Button></Step>}
      <header data-a="m.head">
        <h2 ref={head} tabIndex={-1}>{t(`m.head_${m.view}_${m.kind}`)}</h2>
        <p>{t(pct(m.detail.range[0]) === pct(m.detail.range[1]) ? "m.estimate_plain" : "m.estimate", { p: pct(m.p), lo: pct(m.detail.range[0]), hi: pct(m.detail.range[1]) })}</p>
        <Beam p={m.p} total={m.detail.total} threshold={m.threshold} />
      </header>
      <div class="compare" data-a="m.compare" role="table" aria-label={t("m.head_" + m.view + "_" + m.kind)}>
        <div class="row headrow" role="row"><div role="columnheader"><span class="sid">{a.id}</span> {names[a.source]}</div><div role="columnheader" class="spine"><span class="scale"><span>{t("m.against")}</span><span>{t("m.for")}</span></span></div><div role="columnheader"><span class="sid">{b.id}</span> {names[b.source]}</div></div>
        {rows.map(f => (
          <div class={"row " + (steps[f][1] === "missing" ? "missing" : "")} role="row" key={f}>
            <div class="val" role="cell"><Side f={f} r={a} kind={m.kind} src={m.sources[a.source]} /></div>
            <div class="spine" role="cell"><span class="fname">{field(f)}</span><span class="level">{t(`l.${f}.${steps[f][1]}`)}</span><Weight w={steps[f][2]} /></div>
            <div class="val" role="cell"><Side f={f} r={b} kind={m.kind} src={m.sources[b.source]} /></div>
          </div>))}
        {extra.map(k => <div class="row extra" role="row" key={k}><div role="cell" /><div class="spine" role="cell"><span class="fname">{t("m." + k)}</span><Weight w={steps[k][2]} /></div><div role="cell" /></div>)}
        <div class="row start" role="row"><div role="cell" /><div class="spine" role="cell"><span class="fname">{t("m.start")}</span><small>{t("m.start_text", { x: Math.max(2, Math.round(1 + Math.exp(-steps.start[2]))) })}</small></div><div role="cell" /></div>
      </div>
      {m.detail.words.some((w: any) => WORD[w[2]] && w[2] !== "exact") && <section data-a="m.doubts"><h3>{t("m.words")}</h3><ul class="words">{m.detail.words.filter((w: any) => WORD[w[2]]).map((w: any, i: number) => <li key={i}><b>{w[0]}</b> <span aria-hidden="true">~</span> <b>{w[1]}</b> <small>{t("m.word_" + WORD[w[2]])}</small></li>)}</ul></section>}
      <section data-a="m.doubts"><h3>{t("m.objections")}</h3>
        {m.detail.objections.length ? <ul class="notes">{m.detail.objections.map((o: any, i: number) => <li key={i}><Icon name="warn" /> <span>{t("obj." + o.kind, {
          field: o.field && field(o.field).toLowerCase(), record: o.records?.[0], other: o.records?.[1], n: o.kind === "copied_support" ? num(o.effective_sources, 1) : o.expected < 1 ? num(o.expected, 2) : num(o.expected) })}</span></li>)}</ul> : <p>{t("m.no_objections")}</p>}</section></div>
      <Decide key={m.decisions[0]?.seq ?? 0} id={id} m={m} steps={steps} next={next} guide={first ? { pressed: compared === "pressed", beside, wait: beside && !compared, answered: () => { if (!compared) compare("answered"); }, close: g.close } : undefined} onDone={(x, forward) => { put(x); onChange([a.id, b.id]); if (forward) next?.(); }} onStale={reload} />
      <Trace id={id} m={m} same={same} />
    </article>
  );
}

function Decide({ id, m, steps, next, guide, onDone, onStale }: { id: string; m: any; steps: any; next?: () => void; guide?: { pressed: boolean; beside: boolean; wait: boolean; answered: () => void; close: () => void }; onDone: (m: any, forward: boolean) => void; onStale: () => void }) {
  const last = m.decisions[0], decided = last && last.verdict !== "candidate";
  const [opened, setOpen] = useState(!decided && !m.follows), open = useDemo("change") || opened;
  const [verdict, setVerdict] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const act = useAct();
  const why = useRef<HTMLDivElement>(null);
  useEffect(() => { if (guide && verdict) why.current?.scrollIntoView?.({ block: "nearest" }); }, [!!verdict]);
  const buttons = useRef<HTMLDivElement>(null), tell = useRef<HTMLDivElement>(null), said = reason.trim().length >= 3;
  useEffect(() => { if (guide && verdict && said) (guide.beside ? tell : buttons).current?.scrollIntoView?.({ block: "nearest" });          // beside the evidence the buttons are always in view, and the step above them may not be
  }, [!!verdict && said]);
  const lv = (f: string) => steps[f]?.[1];
  const quick = [lv("ids") === "agree" && "d.q_ids", lv("dob") === "exact" && ["exact", "strong", "fuzzy"].includes(lv("name")) && (m.kind === "person" ? "d.q_dob" : "d.q_founded"),
    lv("dob") === "exact" && m.kind === "person" && ["initials", "partial_most"].includes(lv("name")) && "d.q_dob_fits",
    lv("address") === "high" && "d.q_address", ["shared1", "shared2"].includes(lv("links")) && "d.q_links", lv("ids") === "conflict" && "d.q_ids_differ",
    lv("dob") === "conflict" && m.kind === "person" && "d.q_dob_differ", "d.q_name_common", "d.q_missing"].filter(Boolean) as string[];
  const save = (v: string, forward: boolean) => act.run(async () => {
    try { onDone(await api("POST", `/cases/${id}/matches/${m.id}/decision`, { json: { verdict: v, reason, seen: last?.seq ?? null } }), forward); }
    catch (e: any) { if (e.code === "decision_changed") onStale(); throw e; }
  });
  return (
    <section class={"decide " + (decided ? "done" : "")} data-a="decide">
      <h3>{t("d.title")}</h3>
      {decided && <p class="now"><Verdict value={m.verdict} clash={m.clash} /> <span>{last.reason}</span> <small>{t("d.by", { who: last.actor, when: when(last.at) })}{last.together && <> · {t("tog.was", { n: last.together.n })}</>}</small></p>}
      {m.follows && <div class="now"><Verdict value="candidate" follows={m.follows} /><ul class="because">{m.because.map((x: any) => <li key={x.seq}><button type="button" class="linklike" data-g="d.because" onClick={() => go({ caseId: id, section: "matches", item: x.match_id })}>{x.a} · {x.b}</button> <Verdict value={x.verdict} /> <span>{x.reason}</span> <small>{x.actor}</small></li>)}</ul></div>}
      {m.behind && !decided && <p class="behind">{t("m.behind", { id: m.behind })} <button type="button" class="linklike" data-g="d.behind" onClick={() => go({ caseId: id, section: "matches", item: m.behind })}>{t("m.behind_go", { id: m.behind })}</button></p>}
      {!open ? <Button g={decided ? "d.change" : "d.own"} onClick={() => setOpen(true)}>{t(decided ? "d.change" : "d.own")}</Button> :
        <form onSubmit={e => { e.preventDefault(); if (verdict) save(verdict, !!next && !decided); }}>
          {guide && (!guide.wait || verdict) && <Step n={2} focus={guide.pressed} done={!!verdict} title={t("g.decide")} text={t("g.decide_text", { yes: t("d.supported"), no: t("d.rejected") })} onClose={guide.close} />}
          <Choices row g={v => ("d." + v) as "d.supported"} label={t("d.title")} name="verdict" value={verdict} onPick={v => { setVerdict(v); guide?.answered(); }} hint={t("d.not_ownership")}
            options={(["supported", "rejected", "inconclusive"] as const).map(v => ({ value: v as string, label: t("d." + v), why: t(`d.${v}_why`) }))} />
          {guide && <div aria-live="polite" ref={why}>{verdict && <Step n={3} done={said} title={t("g.reason")} text={t("g.reason_text")} onClose={guide.close} />}</div>}
          <Field g="d.reason" label={t("d.reason")} hint={t("d.reason_hint")}>{(i, h) => <textarea id={i} aria-describedby={h} rows={2} value={reason} maxLength={3000} onInput={e => setReason(e.currentTarget.value)} />}</Field>
          <div class="quick">{quick.map(q => <button type="button" key={q} data-g="d.quick" onClick={() => { const s = t(q); setReason(reason ? (reason.includes(s) ? reason : reason.replace(/[.\s]*$/, "; ") + s.charAt(0).toLowerCase() + s.slice(1)) : s); }}>{t(q)}</button>)}</div>
          <Problem error={act.error} />
          {guide && <div aria-live="polite" ref={tell}>{verdict && said && <Step n={4} title={t("g.record")} text={t(getReviewer() ? "g.record_text" : "g.record_name", { button: t(next && !decided ? "d.save_next" : "d.save") })} onClose={guide.close} />}</div>}
          <div class="actions" ref={buttons}>
            <Button g="d.save" kind="main" type="submit" disabled={!verdict || reason.trim().length < 3 || act.busy}>{t(next && !decided ? "d.save_next" : "d.save")}</Button>
            {decided && <><Button g="d.reopen" kind="quiet" disabled={reason.trim().length < 3 || act.busy} onClick={() => save("candidate", false)}>{t("d.reopen")}</Button><Button g="cancel" kind="quiet" onClick={() => setOpen(false)}>{t("act.cancel")}</Button></>}
          </div>
        </form>}
      {m.decisions.length > 1 && <details><summary data-g="d.past">{t("d.history")}</summary><ol class="past">{m.decisions.map((d: any) => <li key={d.seq}><Verdict value={d.verdict} /> <span>{d.reason}</span> <small>{t("d.by", { who: d.actor, when: when(d.at) })}</small></li>)}</ol></details>}
    </section>
  );
}

function Trace({ id, m, same }: { id: string; m: any; same: boolean }) {
  const [check, setCheck] = useState<any>(null);
  const act = useAct();
  return (
    <section class="trace" data-a="m.trace"><h3>{t("m.trace")}</h3>
      <div class="cols">{m.records.map((r: any) => { const s = m.sources[r.source]; return (
        <div key={r.id} class="origin"><p><span class="sid">{r.id}</span> <b>{s.about.name}</b><br />{s.file_name}, {places(r.where)}</p>
          <p><small>{t("src.fingerprint")}</small><br /><Hash value={s.file_sha} label={s.file_name} /></p>
          <details><summary data-g="m.original">{t("m.original")}</summary><RawRow raw={r.raw} /></details></div>); })}</div>
      <details><summary data-g="m.settings">{t("m.settings")}</summary>
        <dl class="facts"><div><dt>{t("m.engine")}</dt><dd>{engineIs(m.run.engine)}</dd></div><div><dt>{t("m.run_by")}</dt><dd>{m.run.id}, {m.run.actor}, {when(m.run.at)}</dd></div>
          <div><dt>{t("m.code")}</dt><dd><Hash value={m.run.engine.code_sha256} /></dd></div><div><dt>{t("m.inputs")}</dt><dd><Hash value={m.run.input_hash} /></dd></div></dl>
        <details><summary data-g="m.show_all">{t("m.show_all")}</summary><pre class="raw">{JSON.stringify({ threshold: m.threshold, once: m.once, ...m.config }, null, 2)}</pre></details></details>
      <div class="actions"><Button g="m.check" disabled={act.busy} onClick={() => act.run(async () => setCheck(await get(`/cases/${id}/matches/${m.id}/check`)))}>{t(act.busy ? "m.checking" : "m.check")}</Button>
        <Button g="m.trace_file" kind="quiet" onClick={() => act.run(() => download(`/cases/${id}/matches/${m.id}/evidence`))}>{t("m.trace_file")}</Button></div>
      <Problem error={act.error} />
      {check && <div class={"checked " + (check.ok ? "good" : "bad")} role="status"><p><Icon name={check.ok ? "check" : "warn"} /> <b>{t(check.ok ? "m.check_ok" : "m.check_bad")}</b></p>
        <ul>{check.steps.map((s: any, i: number) => <li key={i} class={s.ok ? "" : "warn"}><Icon name={s.ok ? "check" : "x"} /> {t("m.check_" + s.what, { file: s.file, record: s.record, n: s.entries })}</li>)}</ul></div>}
    </section>
  );
}
