/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useState } from "preact/hooks";
import { api, get } from "../api";
import { t, when } from "../i18n";
import { Button, Busy, Hash, Icon, Problem, engineIs, useAct, useLoad } from "../ui";
import { Pager } from "./sources";
import { eventText } from "./start";

export function History({ data, reload }: { data: any; reload: () => void }) {
  const id = data.id;
  const [start, setStart] = useState(0);
  const { data: h, error } = useLoad(() => get(`/cases/${id}/history`, { start, count: 50 }), [id, start, data.head.entries]);
  const [v, setV] = useState<any>(null);
  const [rep, setRep] = useState<any>(null);
  const act = useAct();
  const repeat = () => act.run(async () => {
    setRep(null);
    await new Promise(r => setTimeout(r, 30));
    let j = await api("POST", `/cases/${id}/runs/${data.run.id}/repeat`);
    while (j.state === "running") { await new Promise(r => setTimeout(r, 800)); j = await get(`/jobs/${j.id}`); }
    if (j.state === "failed") throw Object.assign(new Error(), { code: j.error });
    setRep(j.repeat); reload();
  });
  return (
    <div class="page">
      <header class="pagehead"><div><h1>{t("h.title")}</h1><p class="sub">{t("h.lead")}</p></div></header>
      <section class="actions" data-a="h.actions"><Button g="h.verify" disabled={act.busy} onClick={() => act.run(async () => setV(await get(`/cases/${id}/verify`)))}>{t("h.verify")}</Button>
        {data.run && <Button g="h.repeat" disabled={act.busy} onClick={repeat}>{t("h.repeat", { run: data.run.id })}</Button>}{act.busy && <Busy text={t("m.checking")} />}</section>
      <Problem error={act.error} />
      {v && <div class={"checked " + (v.ok ? "good" : "bad")} role="status"><p><Icon name={v.ok ? "check" : "warn"} /> <b>{t(v.ok ? "h.ok" : "h.bad", { n: v.entries })}</b></p>
        {!v.ok && <ul>{v.problems.map((p: any, i: number) => <li key={i} class="warn">{t("h.problem_" + p.what, p)}</li>)}</ul>}</div>}
      {rep && <div class={"checked " + (rep.same ? "good" : "bad")} role="status"><p><Icon name={rep.same ? "check" : "warn"} /> <b>{t(rep.same ? "h.repeat_same" : "h.repeat_differs", rep)}</b> {!rep.same_engine && t("h.repeat_engine", { old: engineIs(data.run.engine), now: data.run.engine_now ? engineIs(data.run.engine_now) : "" })}</p></div>}
      <p class="headprint" data-a="headprint">{t("h.head")}: <Hash value={data.head.hash} /></p>
      <Problem error={error} />
      {h && <><ol class="log" data-a="log">{h.items.map((e: any) => <li key={e.seq}><span class="n">{e.seq}</span><div><b>{eventText(e)}</b>{e.type === "decision" && <p>{e.data.reason}</p>}<small>{e.actor}, {when(e.at)} · <code title={e.hash}>{e.hash.slice(0, 10)}</code></small></div></li>)}</ol>
        <Pager total={h.total} start={start} size={50} onGo={setStart} /></>}
    </div>
  );
}
