/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useEffect, useRef, useState } from "preact/hooks";
import { api, download, get } from "../api";
import { useDemo } from "../guide/state";
import { getLang, t, when } from "../i18n";
import { go } from "../router";
import { NoFile, openFirst } from "./example";
import { Step, ToMap, useGuide } from "./guide";
import { Button, Busy, Choices, Dialog, Field, Hash, Icon, Notes, Problem, country, places, useAct, useLoad } from "../ui";

const KINDS = ["register", "ownership", "list", "gazette", "tender", "media", "leak", "other"];
const TARGETS: [string, string[]][] = [
  ["to.group_row", ["name", "first_name", "last_name", "other_name", "kind", "dob", "country", "address", "role", "id", "links"]],
  ["to.group_other", ["company", "company_id", "company_country"]],
  ["to.group_link", ["interest", "share", "start", "end"]]];

export function Sources({ data, reload, item }: { data: any; reload: () => void; item?: string }) {
  const [adding, add] = useState(item === "add");
  const id = data.id, g = useGuide(data);
  if (item && item !== "add" && !adding) {
    const s = data.sources.find((x: any) => x.id === item);
    if (s) return <OneSource key={s.id} id={id} s={s} reload={reload} />;
  }
  return (
    <div class="page" data-a={adding ? undefined : "sources"}>
      <header class="pagehead"><div><h1>{t("src.title")}</h1><p class="sub">{t("src.lead")}</p></div>
        {!adding && <Button g="src.add" kind={data.case.invented ? "plain" : "main"} onClick={() => add(true)}><Icon name="plus" /> {t("src.add")}</Button>}</header>
      {g.on && !adding && (g.decided ? !g.seen && <ToMap g={g} go={() => go({ caseId: id, section: "map" })} /> :
        <Step n={1} title={t("g.compare")} text={t("g.open_text", { button: t("g.open_go") })} onClose={g.close}><Button g="g.go" kind="main" onClick={() => openFirst(id).catch(() => go({ caseId: id, section: "matches" }))}>{t("g.open_go")} <Icon name="right" /></Button></Step>)}
      {adding ? <AddSource id={id} data={data} onDone={() => { add(false); reload(); }} onCancel={() => add(false)} /> :
        !data.sources.length ? <p class="empty">{t("src.none")}</p> :
        <ul class="sources">{data.sources.map((s: any) => (
          <li key={s.id} class={s.set_aside ? "aside" : ""}>
            <button type="button" data-g="src.open" onClick={() => go({ caseId: id, section: "sources", item: s.id })}>
              <span class="sid">{s.id}</span>
              <span class="grow"><b>{s.about.name}</b><small>{t("srckind." + s.about.kind)} · {counts(s.stats.kinds, s.stats.relations)}</small>
                {s.set_aside && <small>{t("src.is_aside", { reason: s.about.set_aside_reason })}</small>}
                {s.stats.check?.errors > 0 && <small class="warn">{t("src.standard_bad", { n: s.stats.check.errors, version: s.stats.check.version ?? "0.4" })}</small>}</span>
              <Icon name="right" />
            </button>
          </li>))}</ul>}
      {!data.sources.length && !adding && <NoFile />}
    </div>
  );
}

const counts = (k: any, links: number) => [k.person && t("src.n_people", { n: k.person }), k.entity && t("src.n_companies", { n: k.entity }), links && t("src.n_links", { n: links })].filter(Boolean).join(" · ");

function AboutForm({ about, set, kinds }: { about: any; set: (a: any) => void; kinds: any }) {
  const put = (k: string) => (e: any) => set({ ...about, [k]: e.currentTarget.value });
  return (
    <>
      <div class="cols">
        <Field g="src.name" label={t("src.name")} hint={t("src.name_hint")}>{(i, h) => <input id={i} aria-describedby={h} value={about.name ?? ""} onInput={put("name")} maxLength={120} required />}</Field>
        <Field g="src.kind" label={t("src.kind")}>{i => <select id={i} value={about.kind} onChange={put("kind")}>{KINDS.map(k => <option key={k} value={k}>{t("srckind." + k)}</option>)}</select>}</Field>
        <Field g="src.origin" label={t("src.origin")} hint={t("src.origin_hint")}>{(i, h) => <input id={i} aria-describedby={h} value={about.origin ?? ""} onInput={put("origin")} maxLength={500} />}</Field>
        <Field g="src.retrieved" label={t("src.retrieved")}>{i => <input id={i} type="date" value={about.retrieved ?? ""} onInput={put("retrieved")} />}</Field>
      </div>
      {(["person", "entity"] as const).filter(k => kinds[k] > 1).map((k, i) => (
        <Choices g="src.once" key={k} row label={t("src.once_" + k)} hint={i === 0 ? t("src.once_why", { yes: t("src.yes"), no: t("src.no") }) : undefined} name={"once_" + k} value={about["once_" + k]} onPick={v => set({ ...about, ["once_" + k]: v })}
          options={[{ value: "yes", label: t("src.yes") }, { value: "no", label: t("src.no") }, { value: "unknown", label: t("src.unknown"), why: t("src.unknown_why") }]} />))}
      <Field g="src.note" label={t("src.note")}>{i => <textarea id={i} rows={2} value={about.note ?? ""} onInput={put("note")} maxLength={2000} />}</Field>
    </>
  );
}

function AddSource({ id, data, onDone, onCancel }: { id: string; data: any; onDone: () => void; onCancel: () => void }) {
  const [file, setFile] = useState<any>(null);
  const [map, setMap] = useState<any>(null);
  const [seen, setSeen] = useState<any>(null);
  const [seenError, setSeenError] = useState<unknown>(null);
  const [about, setAbout] = useState<any>({ name: "", kind: "register", origin: "", retrieved: "", note: "" });
  const [over, setOver] = useState(false);
  const act = useAct(), save = useAct();
  const pick = useRef<HTMLInputElement>(null), sample = useDemo("columns");

  const took = (r: any, name: string) => {
    setFile(r); setMap(r.suggested ?? null); setSeen(r.format === "bods" ? r : null);
    if (r.format === "bods") setAbout((a: any) => ({ ...a, kind: "ownership" }));
    if (!about.name) setAbout((a: any) => ({ ...a, name: name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ") }));
  };
  const send = (f?: File | null) => f && act.run(async () => {
    setFile(null);
    took(await api("POST", `/cases/${id}/uploads`, { query: { name: f.name }, bytes: new Uint8Array(await f.arrayBuffer()) }), f.name);
  });
  useEffect(() => {                         // the guide shows this screen with an invented file in it
    if (!sample) return;
    let live = true;
    act.run(async () => { const r = await api("POST", "/guide/sample", { json: { lang: getLang() } }); if (live) took(r, r.name); });
    return () => { live = false; setFile(null); setMap(null); setSeen(null); };
  }, [sample]);
  const sheet = (name: string) => act.run(async () => took(await api("POST", `/cases/${id}/uploads/${file.upload}/look`, { json: { sheet: name } }), file.name));

  useEffect(() => {
    if (!file || !map || file.format === "bods") return;
    let live = true;
    const timer = setTimeout(async () => {
      try { const r = await api("POST", `/cases/${id}/uploads/${file.upload}/preview`, { json: { sheet: file.reading?.sheet, mapping: map } }); if (live) { setSeen(r); setSeenError(null); } }
      catch (e) { if (live) { setSeen(null); setSeenError(e); } }
    }, 200);
    return () => { live = false; clearTimeout(timer); };
  }, [file, map]);

  const types = [...new Set(data.sources.flatMap((s: any) => Object.values(s.mapping.columns ?? {}).map((m: any) => m.type).filter(Boolean)))] as string[];
  const { data: app } = useLoad<any>(() => get("/app"), []);
  const setCol = (c: string, to: string) => {
    const columns = { ...map.columns };
    if (!to) delete columns[c]; else columns[c] = { to, ...(to === "id" || to === "company_id" ? { type: columns[c]?.type ?? "company number" } : {}) };
    setMap({ ...map, columns });
  };
  const add = () => save.run(async () => {
    await api("POST", `/cases/${id}/sources`, { json: { upload: file.upload, sheet: file.reading?.sheet, mapping: map, about } });
    onDone();
  });
  const ready = seen && about.name.trim() && (seen.kinds.person < 2 || about.once_person) && (seen.kinds.entity < 2 || about.once_entity);

  return (
    <div class="addsource">
      <div class={"drop" + (over ? " over" : "") + (file ? " small" : "")} data-a="drop" onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={e => { e.preventDefault(); setOver(false); send(e.dataTransfer?.files?.[0]); }}>
        {file ? <p><Icon name="file" /> <b>{file.name}</b>{file.rows !== undefined && <> · {t("src.rows_n", { n: file.rows })}</>}{file.statements !== undefined && null}</p> : <p>{t("src.drop")}</p>}
        <Button g="src.choose" onClick={() => pick.current?.click()}>{t(file ? "src.choose_other" : "src.choose")}</Button>
        <input ref={pick} type="file" class="hidden" tabIndex={-1} aria-hidden="true" accept=".csv,.tsv,.txt,.xlsx,.json,.jsonl" onChange={e => { send(e.currentTarget.files?.[0]); e.currentTarget.value = ""; }} />
        {!file && <p class="hint">{t("src.types", { mb: app?.limits.file_mb ?? 50, rows: app?.limits.rows ?? 20000 })}{app?.limits.records < app?.limits.rows && <> {t("src.page_limit", { n: app.limits.records })}</>}</p>}
      </div>
      {act.busy && <Busy text={t("src.reading")} />}
      <Problem error={act.error} />
      {!file && <Button g="cancel" kind="quiet" onClick={onCancel}>{t("act.cancel")}</Button>}

      {file?.format === "bods" && <Standard check={file.check} />}

      {file && map && <section data-a="columns">
        <h2>{t("src.step_columns")}</h2>
        {file.reading?.sheets?.length > 1 && <Field g="src.sheet" label={t("src.sheet")}>{i => <select id={i} value={file.reading.sheet} onChange={e => sheet(e.currentTarget.value)}>{file.reading.sheets.map((s: string) => <option key={s}>{s}</option>)}</select>}</Field>}
        <Choices g="src.describes" row label={t("src.describes")} name="rows" value={map.rows} onPick={v => setMap({ ...map, rows: v })}
          options={[{ value: "people", label: t("src.describes_people") }, { value: "companies", label: t("src.describes_companies") }, { value: "column", label: t("src.describes_column") }]} />
        <div class="scroll"><table class="mapping">
          <thead><tr><th>{t("src.column")}</th><th>{t("src.means")}</th><th>{t("src.example")}</th></tr></thead>
          <tbody>{file.columns.map((c: string, i: number) => {
            const m = map.columns[c];
            return <tr key={c} class={m ? "" : "off"}><th scope="row">{c}</th>
              <td><select data-g="src.means" aria-label={`${t("src.means")}: ${c}`} value={m?.to ?? ""} onChange={e => setCol(c, e.currentTarget.value)}>
                <option value="">{t("to.skip")}</option>
                {TARGETS.map(([g, list]) => <optgroup key={g} label={t(g)}>{list.map(x => <option key={x} value={x}>{t("to." + x)}</option>)}</optgroup>)}</select>
                {m && (m.to === "id" || m.to === "company_id") && <input class="idtype" data-g="src.id_type" list="idtypes" aria-label={`${t("src.id_type")}: ${c}`} title={t("src.id_type_hint")} value={m.type} maxLength={60}
                  onInput={e => setMap({ ...map, columns: { ...map.columns, [c]: { ...m, type: e.currentTarget.value } } })} />}</td>
              <td class="ex">{file.sample.map((r: any) => r[i]).filter(Boolean).slice(0, 3).join(" · ")}</td></tr>;
          })}</tbody></table></div>
        <datalist id="idtypes">{[...new Set([...types, "company number", "national id", "passport", "tax number"])].map(x => <option key={x} value={x} />)}</datalist>
        {Object.values(map.columns).some((m: any) => m.to === "id" || m.to === "company_id") && <p class="hint">{t("src.id_type_hint")}</p>}
        <Problem error={seenError} />
      </section>}

      {file && seen && <section data-a="first">
        <h2>{t("src.first")}</h2>
        <p>{t("src.makes", { people: t("src.n_people", { n: seen.kinds.person }), companies: t("src.n_companies", { n: seen.kinds.entity }), links: t("src.n_links", { n: seen.relations }) })}</p>
        <Notes notes={seen.notes} />
        <RecordTable items={seen.first} />
      </section>}

      {file && seen && <section data-a="about">
        <h2>{t("src.step_about")}</h2>
        <AboutForm about={about} set={setAbout} kinds={seen.kinds} />
        <Problem error={save.error} />
        <div class="dfoot"><Button g="cancel" onClick={onCancel}>{t("act.cancel")}</Button><Button g="src.add_it" kind="main" disabled={!ready || save.busy} onClick={add}>{t(save.busy ? "src.adding" : "src.add_it")}</Button></div>
      </section>}
    </div>
  );
}

export function Standard({ check }: { check: any }) {
  const v = check.version ?? "0.4";
  return (
    <section class={"standard " + (check.errors ? "bad" : "good")}>
      <p><Icon name={check.errors ? "warn" : "check"} /> <b>{t(check.errors ? "src.standard_bad" : "src.standard_ok", { version: v, n: check.errors })}</b>{check.warnings > 0 && <> {t("src.standard_warn", { n: check.warnings })}</>}</p>
      {!!check.groups.length && <ul>{check.groups.map((g: any) => <li key={g.code} class={g.level}><b>{t("std." + g.code)}</b> <span>× {g.n}</span>
        <small>{g.first.map((f: any) => `${f.n ? t("src.statement_at", { n: f.n }) : ""}${f.at ? " " + f.at : ""}${f.detail != null ? ": " + (typeof f.detail === "string" ? f.detail : JSON.stringify(f.detail)) : ""}`).join("; ")}{g.n > g.first.length ? "…" : ""}</small></li>)}</ul>}
    </section>
  );
}

function RecordTable({ items, onOpen }: { items: any[]; onOpen?: (r: any) => void }) {
  return (
    <div class="scroll"><table class="records">
      <thead><tr><th>{t("f.name")}</th><th>{t("to.dob")}</th><th>{t("f.country_entity")}</th><th>{t("to.id")}</th><th>{t("f.links_entity")}</th></tr></thead>
      <tbody>{items.map(r => (
        <tr key={r.id}><th scope="row">{onOpen ? <button type="button" class="linklike" data-g="src.record" onClick={() => onOpen(r)}>{r.name || "–"}</button> : r.name || "–"}<small><Icon name={r.kind === "person" ? "person" : "company"} label={t("kind." + r.kind)} /> {r.id}</small></th>
          <td data-l={t("to.dob")}>{r.fields.dob ?? ""}</td><td data-l={t("f.country_entity")}>{country(r.fields.country)}</td><td data-l={t("to.id")}>{(r.fields.ids ?? []).map((i: any) => i.value).join(", ")}</td>
          <td class="clip" data-l={t("f.links_entity")}>{[...new Set(r.fields.links ?? [])].slice(0, 3).join(", ")}{(r.fields.links ?? []).length > 3 ? "…" : ""}</td></tr>))}</tbody></table></div>
  );
}

function OneSource({ id, s, reload }: { id: string; s: any; reload: () => void }) {
  const [about, setAbout] = useState<any>(s.about);
  const [editing, edit] = useState(false);
  const [aside, setAside] = useState(false);
  const [reason, setReason] = useState("");
  const [q, setQ] = useState(""), [start, setStart] = useState(0), [open, setOpen] = useState<any>(null);
  const act = useAct();
  const { data, error } = useLoad(() => get(`/cases/${id}/records`, { source: s.id, text: q, start }), [s.id, q, start]);
  const put = (json: any) => act.run(async () => { await api("PUT", `/cases/${id}/sources/${s.id}`, { json }); edit(false); setAside(false); reload(); });
  const once = (k: "person" | "entity") => s.stats.kinds[k] > 1 && <div><dt>{t("src.once_short")}: {t(k === "person" ? "kind.people" : "kind.companies")}</dt><dd>{t({ yes: "src.yes", no: "src.no", unknown: "src.unknown" }[s.about["once_" + k] as string] ?? "src.unknown")}</dd></div>;
  return (
    <div class="page">
      <button type="button" class="back" data-g="src.back" onClick={() => go({ caseId: id, section: "sources" })}><Icon name="left" /> {t("src.title")}</button>
      <header class="pagehead" data-a="onesource"><div><h1><span class="sid">{s.id}</span> {s.about.name}</h1><p class="sub">{t("srckind." + s.about.kind)} · {t("src.added", { when: when(s.at), who: s.actor })}</p></div>
        {!editing && <Button g="src.edit" onClick={() => { setAbout(s.about); edit(true); }}>{t("act.edit")}</Button>}</header>
      {s.set_aside && <p class="problem"><Icon name="warn" /> <span>{t("src.is_aside", { reason: s.about.set_aside_reason })}</span> <Button g="src.use_again" kind="quiet" onClick={() => put({ set_aside: false })}>{t("src.use_again")}</Button></p>}
      {editing ? <form class="form" onSubmit={e => { e.preventDefault(); put(about); }}><AboutForm about={about} set={setAbout} kinds={s.stats.kinds} /><Problem error={act.error} />
        <div class="dfoot"><Button g="cancel" onClick={() => edit(false)}>{t("act.cancel")}</Button><Button g="save" kind="main" type="submit" disabled={act.busy}>{t("act.save")}</Button></div></form> :
        <dl class="facts" data-a="onesource">
          {s.about.origin && <div><dt>{t("src.origin")}</dt><dd>{s.about.origin}</dd></div>}
          {s.about.retrieved && <div><dt>{t("src.retrieved")}</dt><dd>{when(s.about.retrieved)}</dd></div>}
          {once("person")}{once("entity")}
          <div><dt>{t("src.file")}</dt><dd>{s.file_name} <button type="button" class="linklike" data-g="src.original" onClick={() => act.run(() => download(`/cases/${id}/sources/${s.id}/file`))}>{t("src.original")}</button></dd></div>
          <div><dt>{t("src.fingerprint")}</dt><dd><Hash value={s.file_sha} /></dd></div>
          {s.about.note && <div class="wide"><dt>{t("src.note")}</dt><dd class="prose">{s.about.note}</dd></div>}
        </dl>}
      {!editing && !aside && <Problem error={act.error} />}
      <Notes notes={s.stats.notes} />
      {s.stats.check && <Standard check={s.stats.check} />}
      <section data-a="records"><h2>{t("src.records")}</h2>
        <label class="searchbox" data-g="src.search"><Icon name="search" /><span class="sr">{t("src.search")}</span><input type="search" value={q} placeholder={t("src.search")} onInput={e => { setQ(e.currentTarget.value); setStart(0); }} /></label>
        <Problem error={error} />
        {data && <><RecordTable items={data.items} onOpen={async r => setOpen((await get(`/cases/${id}/records/${r.id}`)).record)} />
          <Pager total={data.total} start={start} size={50} onGo={setStart} /></>}</section>
      {!s.set_aside && !editing && <section class="keep" data-a="aside"><Button g="src.set_aside" kind="danger" onClick={() => setAside(true)}>{t("src.set_aside")}</Button></section>}
      {aside && <Dialog title={t("src.set_aside")} onClose={() => setAside(false)}><form class="form" onSubmit={e => { e.preventDefault(); put({ set_aside: true, set_aside_reason: reason }); }}>
        <Field g="src.aside_reason" label={t("d.reason")} hint={t("src.set_aside_why")}>{(i, h) => <textarea id={i} aria-describedby={h} rows={2} value={reason} onInput={e => setReason(e.currentTarget.value)} />}</Field><Problem error={act.error} />
        <div class="dfoot"><Button g="cancel" onClick={() => setAside(false)}>{t("act.cancel")}</Button><Button g="src.set_aside" kind="danger" type="submit" disabled={!reason.trim() || act.busy}>{t("src.set_aside")}</Button></div></form></Dialog>}
      {open && <Dialog title={open.name || open.id} onClose={() => setOpen(null)} wide><p class="sub">{open.id} · {places(open.where)}</p><RawRow raw={open.raw} /></Dialog>}
    </div>
  );
}

export function RawRow({ raw }: { raw: any }) {
  const flat = Object.values(raw ?? {}).every(v => typeof v !== "object" || v === null);
  if (!flat) return <pre class="raw">{JSON.stringify(raw, null, 2)}</pre>;
  return <dl class="rawrow">{Object.entries(raw).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>)}</dl>;
}

export function Pager({ total, start, size, onGo }: { total: number; start: number; size: number; onGo: (n: number) => void }) {
  if (total <= size) return null;
  return <nav class="pager" aria-label={t("list.pages")}><Button g="page" disabled={start === 0} onClick={() => onGo(Math.max(0, start - size))}><Icon name="left" /> {t("act.previous")}</Button>
    <span>{start + 1}–{Math.min(total, start + size)} / {total.toLocaleString()}</span>
    <Button g="page" disabled={start + size >= total} onClick={() => onGo(start + size)}>{t("act.next")} <Icon name="right" /></Button></nav>;
}
