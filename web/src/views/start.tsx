/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useRef, useState } from "preact/hooks";
import { api, ApiError, get, mode, saveCase } from "../api";
import { useDemo, useTour } from "../guide/state";
import { getLang, t, when } from "../i18n";
import { near, size, used, useStore } from "../room";
import { go } from "../router";
import { Button, Dialog, Field, Icon, Mark, Problem, Busy, engineIs, useAct, useLoad, useWide } from "../ui";
import { ExampleButton, NoFile, openFirst } from "./example";

interface CaseInfo { title: string; question: string; basis: string; reference: string; opened: string; opened_by: string; invented?: boolean }

export function CaseForm({ info, onDone, onClose }: { info?: CaseInfo & { id?: string }; onDone: (v: any) => void; onClose: () => void }) {
  const [v, set] = useState({ title: info?.title ?? "", question: info?.question ?? "", basis: info?.basis ?? "", reference: info?.reference ?? "" });
  const act = useAct();
  const put = (k: keyof typeof v) => (e: any) => set({ ...v, [k]: e.currentTarget.value });
  const save = (e: Event) => {
    e.preventDefault();
    act.run(async () => onDone(info?.id ? await api("PUT", `/cases/${info.id}`, { json: v }) : await api("POST", "/cases", { json: v })));
  };
  return (
    <Dialog a="caseform" title={t(info ? "case.edit_title" : "case.new_title")} onClose={onClose}>
      <form onSubmit={save} class="form">
        <Field g="case.title" label={t("case.title")} hint={t("case.title_hint")}>{(id, h) => <input id={id} aria-describedby={h} value={v.title} onInput={put("title")} maxLength={200} required />}</Field>
        <Field g="case.question" label={t("case.question")}>{id => <textarea id={id} rows={3} value={v.question} onInput={put("question")} maxLength={2000} />}</Field>
        <Field g="case.basis" label={t("case.basis")} hint={t("case.basis_hint")}>{(id, h) => <textarea id={id} aria-describedby={h} rows={2} value={v.basis} onInput={put("basis")} maxLength={2000} />}</Field>
        <Field g="case.reference" label={t("case.reference")}>{id => <input id={id} value={v.reference} onInput={put("reference")} maxLength={100} />}</Field>
        <Problem error={act.error} />
        <div class="dfoot"><Button g="cancel" onClick={onClose}>{t("act.cancel")}</Button><Button g={info ? "save" : "case.create"} kind="main" type="submit" disabled={act.busy || !v.title.trim()}>{t(info ? "act.save" : "case.create")}</Button></div>
      </form>
    </Dialog>
  );
}

export function Start() {
  const { data, error, loading, reload } = useLoad(() => get<{ cases: any[]; unread?: boolean }>("/cases"), []);
  const [asking, ask] = useState(false);
  const form = useDemo("newcase"), list = useDemo("cases"), { example: shown } = useTour();
  const act = useAct();
  const store = useStore(), full = near(store) > 0 || store.full;
  const wide = useWide(1000);               // on a computer both ways in stand side by side under the title, before the list
  const file = useRef<HTMLInputElement>(null);
  const bring = async (f?: File) => {
    if (!f) return;
    await act.run(async () => {
      const r = await api("POST", "/cases/bring-in", { bytes: new Uint8Array(await f.arrayBuffer()) });
      go({ caseId: r.id, section: "overview" });
    });
    if (file.current) file.current.value = "";
  };
  const cases: any[] = data?.cases.length || !list || !shown ? data?.cases ?? [] : [shown.row];          // the guide explains the list, also to a person who has none yet
  const some = !!cases.length, opened = !!data?.cases.some(c => c.invented);      // the example is the bright button until it has been opened
  const own = (
    <section class="own" data-a="doors" aria-label={t("start.own_title")}>
      <div class="door"><h2>{t("start.own_title")}</h2><p>{t("start.own_why")}</p>
        <div class="actions"><Button g="start.new" kind={opened ? "main" : "plain"} disabled={act.busy} onClick={() => ask(true)}><Icon name="plus" /> {t("start.new")}</Button>
          <Button g="start.bring" kind="quiet" disabled={act.busy} onClick={() => file.current?.click()}>{t("start.bring_in")}</Button></div>
        <input ref={file} type="file" accept=".sdd,.zip" class="hidden" tabIndex={-1} aria-hidden="true" onChange={e => bring(e.currentTarget.files?.[0])} /></div>
      <Problem error={act.error} />
    </section>
  );
  const example = <section class="door first" data-a="doors" aria-label={t("start.demo_title")}><h2>{t("start.demo_title")}</h2><p>{t("start.demo_why")}</p><div class="actions"><ExampleButton main={!opened} /></div></section>;
  return (
    <div class="start">
      {!wide && example}
      <section class="hero">
        <Mark size={260} />
        <div><h1>{t("start.title")}</h1>
          <p class="lead">{t("start.lead")}</p></div>
      </section>
      {wide && <div class="doors">{example}{own}</div>}
      {loading && !data ? <section class="cases"><Busy text={t("app.loading_list")} /></section> : error ? <section class="cases"><Problem error={error}><Button g="retry" kind="quiet" onClick={reload}>{t("act.retry")}</Button></Problem></section> :
        (some || data?.unread) && <section class="cases" data-a="cases" aria-label={t("start.list")}>
        <h2>{t("start.list")}</h2>
          {data?.unread && <Problem error={new ApiError("kept_unread")}><Button g="retry" kind="quiet" disabled={loading} onClick={reload}>{t("act.retry")}</Button></Problem>}
          <ul class="caselist">{cases.map(c => (
            <li key={c.id}>{c.problem ? <div class="caserow broken"><b>{c.title || t("start.unread_title")}</b><span>{t(c.problem === "kept_unread" ? "err.kept_unread" : "start.problem")}</span></div> :
              <button type="button" class="caserow" data-g="start.open" onClick={() => go({ caseId: c.id, section: "overview" })}>
                <b>{c.title}{c.invented && <span class="tag">{t("start.invented")}</span>}</b>
                <span>{t("start.sources_n", { n: c.sources })} · {t("start.records_n", { n: c.records })} · {t("start.to_review_n", { n: c.to_review })}{full && store.sizes[c.id] > 0 && <> · {size(store.sizes[c.id])}</>}</span>
                <small>{t("start.changed", { when: when(c.changed) })}</small>
              </button>}</li>))}</ul>
      </section>}
      {!wide && own}
      {mode() !== "server" && <p class="private">{t(mode() === "file" ? "app.file_note" : "app.page_note")}{used(store) > 0 && <> {t("room.used", { size: size(used(store)) })}</>}</p>}
      {(asking || form) && <CaseForm onClose={() => ask(false)} onDone={r => { ask(false); go({ caseId: r.id, section: "sources" }); }} />}
    </div>
  );
}

export function Overview({ data, reload }: { data: any; reload: () => void }) {
  const [editing, edit] = useState(false);
  const [removing, remove] = useState(false), deleting = useDemo("remove");
  const act = useAct();
  const id = data.id, c: CaseInfo = data.case, n = data.counts;
  const review = n.to_review ?? 0;
  const v = n.verdict ?? { supported: 0, rejected: 0, inconclusive: 0 };
  const done = v.supported + v.rejected + v.inconclusive;
  const live = data.sources.filter((s: any) => !s.set_aside).length;
  const opening = useAct(), example = c.invented && !done && !!review && !!data.run?.current;
  const next = !live ? ["over.next_sources", "over.go_sources", "sources"] : !data.run || !data.run.current ? ["over.next_run", "over.go_run", "matches"] :
    review ? [c.invented && !done ? "over.next_example" : "over.next_review", "over.go_review", "matches"] : ["over.next_done", "over.go_report", "report"];
  return (
    <div class="page">
      <header class="pagehead" data-a="next">
        <div>
          <h1>{c.title}</h1>
          <p class="sub">{c.reference && <>{c.reference} · </>}{t("case.opened", { when: when(c.opened), who: c.opened_by })}{c.invented && <span class="tag">{t("start.invented")}</span>}</p>
        </div>
        <Button g="over.edit" onClick={() => edit(true)}>{t("act.edit")}</Button>
      </header>
      <section class="nextstep" data-a="next">
        <h2>{t("over.next")}</h2>
        <p>{t(next[0], { n: review })}</p>
        {example ? <Button g="over.next" kind="main" disabled={opening.busy} onClick={() => opening.run(() => openFirst(id))}>{t("g.open_go")} <Icon name="right" /></Button> : <Button g="over.next" kind="main" onClick={() => go({ caseId: id, section: next[2] })}>{t(next[1])} <Icon name="right" /></Button>}
        <Problem error={opening.error} />
      </section>
      {!data.sources.length && <NoFile />}
      {!!data.alerts.length && <section data-a="numbers"><h2>{t("over.attention")}</h2>
        <ul class="alerts">{data.alerts.map((a: any, i: number) => (
          <li key={i}><button type="button" data-g="over.alert" onClick={() => go({ caseId: id, section: a.go })}><Icon name="warn" /><span>{t(a.code, { ...a, kind: a.kind && t("kind." + a.kind) })}</span><Icon name="right" /></button></li>))}</ul></section>}
      <section data-a="numbers">
        <h2>{t("over.numbers")}</h2>
        {done + review > 0 && <div class="progress"><div class="track" role="img" aria-label={t("over.progress", { done, n: review })}>
          {(["supported", "rejected", "inconclusive"] as const).map(k => v[k] > 0 && <i key={k} class={k} style={{ flexGrow: v[k] }} />)}{review > 0 && <i class="candidate" style={{ flexGrow: review }} />}</div>
          <p>{t("over.progress", { done, n: review })}</p></div>}
        <dl class="figures">
          {([["over.people", data.records.person], ["over.companies", data.records.entity], ["over.links", data.relations], ["over.supported", v.supported],
            ["over.rejected", v.rejected], ["over.inconclusive", v.inconclusive]] as [string, number][]).map(([k, x]) => <div key={k}><dt>{t(k)}</dt><dd>{x.toLocaleString(getLang())}</dd></div>)}
        </dl>
      </section>
      <section class="twocol">
        <div><h2>{t("case.question")}</h2><p class="prose">{c.question || "–"}</p></div>
        <div><h2>{t("case.basis")}</h2><p class="prose">{c.basis || t("case.no_basis")}</p></div>
      </section>
      <section>
        <h2>{t("over.recent")}</h2>
        <ol class="events">{data.recent.map((e: any) => <li key={e.seq}><span>{eventText(e)}</span><small>{e.actor}, {when(e.at)}</small></li>)}</ol>
      </section>
      <section class="keep" data-a="keep">
        <div><Button g="over.save_file" onClick={() => act.run(() => saveCase(id))}><Icon name="file" /> {t("case.save_file")}</Button><p class="hint">{t("case.save_file_why")}</p><Problem error={act.error} /></div>
        <Button g="over.delete" kind="danger" onClick={() => remove(true)}>{t("case.delete")}</Button>
      </section>
      {editing && <CaseForm info={{ ...c, id }} onClose={() => edit(false)} onDone={() => { edit(false); reload(); }} />}
      {(removing || deleting) && <Remove id={id} onClose={() => remove(false)} />}
    </div>
  );
}

function Remove({ id, onClose }: { id: string; onClose: () => void }) {
  const [title, set] = useState("");
  const act = useAct();
  return (
    <Dialog a="remove" title={t("case.delete")} onClose={onClose}>
      <form class="form" onSubmit={e => { e.preventDefault(); act.run(async () => { await api("DELETE", `/cases/${id}`, { query: { title } }); go({ section: "start" }); }); }}>
        <p>{t("case.delete_why")}</p>
        <Field g="over.delete_title" label={t("case.title")}>{i => <input id={i} value={title} onInput={e => set(e.currentTarget.value)} autocomplete="off" />}</Field>
        <Problem error={act.error} />
        <div class="dfoot"><Button g="cancel" onClick={onClose}>{t("act.cancel")}</Button><Button g="over.delete_yes" kind="danger" type="submit" disabled={act.busy || !title}>{t("act.yes_delete")}</Button></div>
      </form>
    </Dialog>
  );
}

export function eventText(e: any): string {
  const d = e.data;
  if (e.type === "decision") return t("h.decision", { a: d.a, b: d.b, verdict: t("verdict." + d.verdict) });
  if (e.type === "run_repeated") return t(d.same ? "h.run_repeated_same" : "h.run_repeated_differs", { ...d, engine: engineIs(d.engine) });
  if (e.type === "run") return t("h.run", { ...d, engine: engineIs(d.engine) });
  if (e.type === "exported") return t("h.exported", { what: t("exp." + d.what) });
  return t("h." + e.type, d);
}
