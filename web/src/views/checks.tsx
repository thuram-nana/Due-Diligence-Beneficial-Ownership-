/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { get } from "../api";
import { num, t, when } from "../i18n";
import { go } from "../router";
import { Button, Busy, Icon, Problem, place, useLoad } from "../ui";

/** One finding in words. The report says the same in Python: sigil_dd/report.py. */
function line(code: string, i: any, src: (s: string) => string): string {
  const n = (k: number) => i.nodes[k]?.name;
  if (code === "decisions_clash") return t("chk.decisions_clash_line", { a: i.names[0], b: i.names[1], n: i.because.length });
  if (code === "owns_self") return i.because.length ? t("chk.owns_self_line", { name: n(0), n: i.because.length }) : t("chk.owns_self_plain", { name: n(0) });
  if (code === "circle") return [...i.nodes, i.nodes[0]].map((x: any) => x.name).join(" ← ");
  if (code === "shares_over") return t("chk.shares_over_line", { name: n(0), total: num(i.total, 2), source: src(i.source) });
  if (code === "sources_disagree") return t("chk.sources_disagree_line", { owner: n(0), name: n(1), low: num(i.low, 2), high: num(i.high, 2) });
  if (code === "company_as_owner") return t("chk.company_as_owner_line", { owner: n(0), name: n(1) });
  if (code === "dates_reversed") return t("chk.dates_reversed_line", { owner: n(0), name: n(1), start: when(i.start), end: when(i.end) });
  if (code === "group_number" || code === "group_date") return t("chk.group_line", { name: n(0), values: i.values.map((v: any) => `${v.value} (${v.records.join(", ")})`).join("; ") });
  if (code === "owner_unknown") return t("chk.owner_unknown_line", { name: n(0), reason: t("why." + i.reason.reason) });
  if (code === "no_owner") return n(0);
  if (code === "once_unknown") return t("chk.once_unknown_line", { name: src(i.source), kind: t("kind." + i.kind) });
  if (i.source) return t("chk.n_line", { source: src(i.source), n: num(i.n) });
  return i.n === undefined ? "" : num(i.n);
}

export function Checks({ data }: { data: any }) {
  const id = data.id;
  const { data: c, error } = useLoad(() => get(`/cases/${id}/checks`), [id, data.head.entries]);
  const src = (s: string) => data.sources.find((x: any) => x.id === s)?.about.name ?? s;
  const act = (code: string, i: any) => {
    const to = (section: string, item?: string) => go({ caseId: id, section, item });
    if (code === "decisions_clash") return <Button g="chk.review" kind="quiet" onClick={() => to("matches", i.match)}>{t("map.review_it")}</Button>;
    if (code === "owns_self" && i.because.length) return <Button g="chk.review" kind="quiet" onClick={() => to("matches", i.because[0].match)}>{t("map.review_it")}</Button>;
    if (code.startsWith("run_") || code === "to_review") return <Button g="chk.go_review" kind="quiet" onClick={() => to("matches")}>{t("over.go_review")}</Button>;
    if (i.nodes) return <Button g="chk.see_map" kind="quiet" onClick={() => to("map", i.nodes.slice(0, 4).map((n: any) => n.id).filter((x: string) => x[0] !== "?").join("+"))}>{t("chk.see_map")}</Button>;
    if (i.source) return <Button g="chk.source" kind="quiet" onClick={() => to("sources", i.source)}>{t("src.title")}</Button>;
    return null;
  };
  const block = (g: any, k: number) => (
    <section key={g.code} data-a={k ? undefined : "chk.finding"} class={"finding" + (g.level === "note" ? " minor" : "")}><h2>{t("chk." + g.code)}{g.n > 1 && <span class="badge">{num(g.n)}</span>}</h2>
      <ul>{g.items.slice(0, 50).map((i: any, k: number) => { const s = line(g.code, i, src), w = (i.claims ?? []).slice(0, 6); return <li key={k}><div>{s && <p>{s}</p>}
        {w.length > 0 && <small>{w.map((x: any) => `${x.id}: ${src(x.source ?? i.source)}, ${place(x.where)}${x.party ? `, ${x.party.name} ${num(x.share, 2)}%` : ""}`).join("; ")}{i.claims.length > 6 ? "…" : ""}</small>}</div>{act(g.code, i)}</li>; })}</ul>
      {g.items.length > 50 && <p class="hint">{num(50)} / {num(g.items.length)}</p>}</section>);
  const problems = c?.groups.filter((g: any) => g.level === "problem") ?? [], notes = c?.groups.filter((g: any) => g.level === "note") ?? [];
  return (
    <div class="page">
      <header class="pagehead" data-a="chk.count"><div><h1>{t("chk.title")}</h1><p class="sub">{t("chk.lead")}</p></div></header>
      <Problem error={error} />
      {!c && !error && <Busy />}
      {c && <><p class="count" data-a="chk.count"><b>{t("chk.points", { n: c.problems })}</b> <Icon name={c.problems ? "warn" : "check"} /> {t("chk.looked", { people: t("src.n_people", { n: c.looked.people }), companies: t("src.n_companies", { n: c.looked.companies }), links: t("src.n_links", { n: c.looked.links }), day: when(c.day) })}</p>
        {!problems.length && <p class="empty">{t("chk.none")}</p>}{problems.map(block)}
        {notes.length > 0 && <><h2 class="noteshead">{t("chk.notes")}</h2>{notes.map(block)}</>}</>}
    </div>
  );
}
